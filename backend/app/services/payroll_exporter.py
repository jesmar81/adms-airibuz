import csv
import io
from datetime import date
from typing import List
from app.schemas.payroll_period import PayrollEmployeeConsolidated, PayrollPeriodResponse
from app.models.summary import AttendanceSummary

CONTPAQI_INCIDENT_CODES = {
    "falta_injustificada": "FAL",
    "falta_justificada_sin_sueldo": "FJS",
    "falta_justificada_con_sueldo": "FJC",
    "permiso_sin_sueldo": "PSS",
    "permiso_con_sueldo": "PCS",
    "vacaciones": "VAC",
    "incapacidad_riesgo_trabajo": "IRT",
    "incapacidad_enfermedad_general": "IEG",
    "incapacidad_maternidad": "IMA",
    "suspension": "SUS",
}

NOI_INCIDENT_CODES = {
    "falta_injustificada": ("FAL", "FALTA_INJUSTIFICADA"),
    "falta_justificada_sin_sueldo": ("FJS", "FALTA_JUST_S_SUELDO"),
    "falta_justificada_con_sueldo": ("FJC", "FALTA_JUST_C_SUELDO"),
    "permiso_sin_sueldo": ("PSS", "PERMISO_S_SUELDO"),
    "permiso_con_sueldo": ("PCS", "PERMISO_C_SUELDO"),
    "vacaciones": ("VAC", "VACACIONES_LFT"),
    "incapacidad_riesgo_trabajo": ("IRT", "INCAP_RIESGO_TRABAJO"),
    "incapacidad_enfermedad_general": ("IEG", "INCAP_ENF_GENERAL"),
    "incapacidad_maternidad": ("IMA", "INCAP_MATERNIDAD"),
    "suspension": ("SUS", "SUSPENSION_DISCIPLINA"),
}


def generate_contpaqi_incidencias_layout(
    period: PayrollPeriodResponse,
    summaries: List[AttendanceSummary],
    employees_map: dict,
) -> str:
    """
    Genera el archivo de importación de incidencias por día para CONTPAQi Nóminas.
    Estructura estándar: CodigoEmpleado,Fecha(DD/MM/AAAA),TipoIncidencia,Valor
    """
    output = io.StringIO()
    writer = csv.writer(output, delimiter=",", lineterminator="\r\n")

    # Encabezado estándar para importador CONTPAQi
    writer.writerow(["CodigoEmpleado", "Fecha", "TipoIncidencia", "Valor"])

    for s in summaries:
        user = employees_map.get(s.employee_pin)
        emp_code = (user.numero_trabajador if user and user.numero_trabajador else s.employee_pin)
        fecha_str = s.fecha.strftime("%d/%m/%Y")

        # 1. Incidencias y Faltas
        if s.tipo_incidencia and s.tipo_incidencia in CONTPAQI_INCIDENT_CODES:
            writer.writerow([emp_code, fecha_str, CONTPAQI_INCIDENT_CODES[s.tipo_incidencia], "1"])
        elif s.status == "falta":
            writer.writerow([emp_code, fecha_str, "FAL", "1"])

        # 2. Retardos (minutos)
        if s.retardo_minutos and s.retardo_minutos > 0:
            writer.writerow([emp_code, fecha_str, "RET", str(s.retardo_minutos)])

        # 3. Horas extras dobles
        if s.horas_extra_dobles and float(s.horas_extra_dobles) > 0:
            writer.writerow([emp_code, fecha_str, "HE2", f"{float(s.horas_extra_dobles):.2f}"])

        # 4. Horas extras triples
        if s.horas_extra_triples and float(s.horas_extra_triples) > 0:
            writer.writerow([emp_code, fecha_str, "HE3", f"{float(s.horas_extra_triples):.2f}"])

        # 5. Festivo laborado (Art. 75 LFT)
        if s.status == "festivo_laborado":
            writer.writerow([emp_code, fecha_str, "DFL", "1"])

    return output.getvalue()


def generate_aspel_noi_layout(
    period: PayrollPeriodResponse,
    summaries: List[AttendanceSummary],
    employees_map: dict,
) -> str:
    """
    Genera el archivo delimitado de importación de movimientos para Aspel NOI.
    Estructura: ClaveTrabajador,ClaveConcepto,Fecha(DD/MM/AAAA),MontoOHoras,Referencia
    """
    output = io.StringIO()
    writer = csv.writer(output, delimiter=",", lineterminator="\r\n")

    writer.writerow(["ClaveTrabajador", "ClaveConcepto", "Fecha", "MontoOHoras", "Referencia"])

    for s in summaries:
        user = employees_map.get(s.employee_pin)
        emp_code = (user.numero_trabajador if user and user.numero_trabajador else s.employee_pin)
        fecha_str = s.fecha.strftime("%d/%m/%Y")

        # 1. Incidencias y Faltas
        if s.tipo_incidencia and s.tipo_incidencia in NOI_INCIDENT_CODES:
            code, default_ref = NOI_INCIDENT_CODES[s.tipo_incidencia]
            ref = f"IMSS:{s.numero_incapacidad_imss}" if s.numero_incapacidad_imss else default_ref
            writer.writerow([emp_code, code, fecha_str, "1", ref])
        elif s.status == "falta":
            writer.writerow([emp_code, "FAL", fecha_str, "1", "FALTA_INJUSTIFICADA"])

        # 2. Horas extras dobles
        if s.horas_extra_dobles and float(s.horas_extra_dobles) > 0:
            writer.writerow([emp_code, "P002", fecha_str, f"{float(s.horas_extra_dobles):.2f}", "HRS_EXTRA_DOBLES"])

        # 3. Horas extras triples
        if s.horas_extra_triples and float(s.horas_extra_triples) > 0:
            writer.writerow([emp_code, "P003", fecha_str, f"{float(s.horas_extra_triples):.2f}", "HRS_EXTRA_TRIPLES"])

        # 4. Festivo laborado
        if s.status == "festivo_laborado":
            writer.writerow([emp_code, "P004", fecha_str, "1", "FESTIVO_LABORADO"])

    return output.getvalue()


def generate_prenomina_excel_csv(
    period: PayrollPeriodResponse,
    consolidated_employees: List[PayrollEmployeeConsolidated],
) -> str:
    """
    Genera el reporte consolidado de Pre-Nómina en CSV con codificación UTF-8 BOM para apertura nativa en Microsoft Excel.
    """
    output = io.StringIO()
    output.write("\ufeff")  # BOM UTF-8 para Excel
    writer = csv.writer(output, delimiter=",", lineterminator="\r\n")

    # Metadata de periodo
    writer.writerow(["EMPRESA:", "ADMS AIRIBUZ SISTEMA DE CONTROL DE ASISTENCIA"])
    writer.writerow(["PERIODO DE NOMINA:", period.nombre, f"({period.tipo.upper()})"])
    writer.writerow(["RANGO DE FECHAS:", f"{period.fecha_inicio} al {period.fecha_fin}"])
    writer.writerow(["ESTADO DEL PERIODO:", period.status.upper()])
    if period.cerrado_por:
        writer.writerow(["CERRADO POR:", period.cerrado_por, f"Fecha: {period.cerrado_at}"])
    writer.writerow([])

    # Encabezados de columnas
    writer.writerow([
        "PIN",
        "No. Trabajador",
        "Nombre del Colaborador",
        "RFC",
        "CURP",
        "NSS (IMSS)",
        "Salario Diario",
        "SDI Cotización",
        "Días Trabajados",
        "Días Descanso",
        "Festivos Ley",
        "Festivos Laborados",
        "Faltas Injustificadas",
        "Faltas Justificadas",
        "Incapacidades IMSS",
        "Vacaciones",
        "Permisos",
        "Retardos (conteo)",
        "Min. Retardo Total",
        "Incidencias",
        "Horas Trabajadas",
        "Horas Comida",
        "Horas Extras Dobles",
        "Horas Extras Triples",
        "Total Días Pagaderos",
    ])

    for emp in consolidated_employees:
        writer.writerow([
            emp.pin,
            emp.numero_trabajador or "",
            emp.employee_name,
            emp.rfc or "",
            emp.curp or "",
            emp.nss_imss or "",
            f"{emp.salario_diario:.2f}" if emp.salario_diario else "0.00",
            f"{emp.salario_diario_cotizacion:.2f}" if emp.salario_diario_cotizacion else "0.00",
            emp.dias_trabajados,
            emp.dias_descanso,
            emp.dias_festivos,
            emp.dias_festivos_laborados,
            emp.faltas_injustificadas,
            emp.faltas_justificadas,
            emp.incapacidades,
            emp.vacaciones,
            emp.permisos,
            emp.retardos,
            emp.retardo_minutos_total,
            emp.incidencias,
            f"{emp.horas_trabajadas_total:.2f}",
            f"{emp.horas_comida_total:.2f}",
            f"{emp.horas_extra_dobles_total:.2f}",
            f"{emp.horas_extra_triples_total:.2f}",
            f"{emp.dias_pagaderos:.1f}",
        ])

    return output.getvalue()
