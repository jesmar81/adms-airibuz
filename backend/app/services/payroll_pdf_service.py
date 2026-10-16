import io
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    PageBreak,
)

from app.models.attendance import AttendanceLog
from app.models.summary import AttendanceSummary
from app.models.user import BiometricUser
from app.schemas.payroll_period import PayrollPeriodResponse

WEEKDAY_NAMES_ES = [
    "Lunes",
    "Martes",
    "Miércoles",
    "Jueves",
    "Viernes",
    "Sábado",
    "Domingo",
]


def _format_time_or_dash(dt: Optional[datetime]) -> str:
    if not dt:
        return "—"
    return dt.strftime("%H:%M")


def _build_employee_story(
    period: PayrollPeriodResponse,
    user: BiometricUser,
    emp_summaries: List[AttendanceSummary],
    emp_logs: List[AttendanceLog],
    styles,
) -> list:
    """Construye los flowables de ReportLab para la tarjeta checadora de un colaborador."""
    story = []

    # Mapas por fecha
    summaries_by_date = {s.fecha: s for s in emp_summaries}
    from app.workers.tasks.summary_calculator import sanitize_consecutive_punches
    from app.core.config import settings
    debounce_sec = getattr(settings, "ATTENDANCE_DEBOUNCE_SECONDS", 60)
    sanitized_logs = sanitize_consecutive_punches(emp_logs, debounce_seconds=debounce_sec)

    logs_by_date: Dict[date, List[AttendanceLog]] = {}
    for log in sanitized_logs:
        log_date = log.punch_time.date()
        logs_by_date.setdefault(log_date, []).append(log)

    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=11,
        leading=13,
        textColor=colors.HexColor('#0f172a'),
    )
    subtitle_style = ParagraphStyle(
        'DocSubtitle',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=7.5,
        leading=9.5,
        textColor=colors.HexColor('#475569'),
    )
    cell_style = ParagraphStyle(
        'CellText',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=6.5,
        leading=8,
        alignment=0,
    )
    cell_center = ParagraphStyle(
        'CellCenter',
        parent=cell_style,
        alignment=1,
    )
    cell_bold_center = ParagraphStyle(
        'CellBoldCenter',
        parent=cell_style,
        fontName='Helvetica-Bold',
        alignment=1,
    )
    header_style = ParagraphStyle(
        'HeaderStyle',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=6.5,
        leading=8,
        textColor=colors.white,
        alignment=1,
    )

    # 1. ENCABEZADO EMPRESA Y PERIODO
    estado_str = f"ESTADO: {period.status.upper()}"
    if period.cerrado_por:
        estado_str += f" (Cerrado por: {period.cerrado_por})"

    header_data = [
        [
            Paragraph(
                "<b>ADMS AIRIBUZ SISTEMA DE CONTROL DE ASISTENCIA</b><br/>"
                "<font size=7 color='#64748b'>Tarjeta Checadora Oficial y Constancia de Asistencia</font>",
                title_style,
            ),
            Paragraph(
                f"<b>PERIODO: {period.nombre.upper()} ({period.tipo.upper()})</b><br/>"
                f"Fechas: {period.fecha_inicio.strftime('%d/%m/%Y')} al {period.fecha_fin.strftime('%d/%m/%Y')}<br/>"
                f"<b>{estado_str}</b>",
                subtitle_style,
            ),
        ]
    ]
    t_header = Table(header_data, colWidths=[480, 254])
    t_header.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
    ]))
    story.append(t_header)
    story.append(Spacer(1, 3))

    # 2. CAJA DE DATOS DEL TRABAJADOR
    full_name = ""
    if user.nombres:
        full_name = f"{user.nombres} {user.apellido_paterno or ''} {user.apellido_materno or ''}".strip()
    else:
        full_name = user.nombre_reloj or user.name or f"Colaborador {user.pin}"

    # Buscar turno referenciado en algún resumen
    shift_name = "Turno Matutino Industrial"
    shift_hours = "08:00 - 17:00"
    for s in emp_summaries:
        if s.shift:
            shift_name = s.shift.nombre
            shift_hours = f"{s.shift.hora_entrada.strftime('%H:%M')} - {s.shift.hora_salida.strftime('%H:%M')}"
            break

    emp_info_data = [
        [
            Paragraph(f"<b>Colaborador:</b> {full_name}", cell_style),
            Paragraph(f"<b>PIN:</b> {user.pin}", cell_style),
            Paragraph(f"<b>No. Trabajador:</b> {user.numero_trabajador or 'N/A'}", cell_style),
            Paragraph(f"<b>RFC:</b> {user.rfc or 'N/A'}", cell_style),
        ],
        [
            Paragraph(f"<b>CURP:</b> {user.curp or 'N/A'}", cell_style),
            Paragraph(f"<b>NSS (IMSS):</b> {user.nss_imss or 'N/A'}", cell_style),
            Paragraph(f"<b>Horario:</b> {shift_name} ({shift_hours})", cell_style),
            Paragraph(f"<b>Fecha Impresión:</b> {datetime.now().strftime('%d/%m/%Y %H:%M')}", cell_style),
        ],
    ]
    t_emp = Table(emp_info_data, colWidths=[240, 110, 220, 164])
    t_emp.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f8fafc')),
        ('BOX', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 2.5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2.5),
        ('LEFTPADDING', (0, 0), (-1, -1), 5),
        ('RIGHTPADDING', (0, 0), (-1, -1), 5),
    ]))
    story.append(t_emp)
    story.append(Spacer(1, 4))

    # 3. TABLA DE REGISTRO DÍA POR DÍA
    headers = [
        Paragraph("Fecha", header_style),
        Paragraph("Día", header_style),
        Paragraph("Horario Turno", header_style),
        Paragraph("Entrada", header_style),
        Paragraph("Sal. Com.", header_style),
        Paragraph("Reg. Com.", header_style),
        Paragraph("Salida", header_style),
        Paragraph("Hrs Trab.", header_style),
        Paragraph("Retardo", header_style),
        Paragraph("HE2", header_style),
        Paragraph("HE3", header_style),
        Paragraph("Estatus / Incidencia LFT", header_style),
        Paragraph("Firma Diaria", header_style),
    ]

    col_widths = [48, 52, 68, 44, 44, 44, 44, 44, 44, 38, 38, 154, 70]  # Total = 734 pt
    table_data = [headers]

    # Acumuladores del periodo
    total_d_trab = 0
    total_d_desc = 0
    total_d_fest = 0
    total_faltas = 0
    total_retardos = 0
    total_ret_mins = 0
    total_h_trab = 0.0
    total_h_dobles = 0.0
    total_h_triples = 0.0

    curr_date = period.fecha_inicio
    while curr_date <= period.fecha_fin:
        summary = summaries_by_date.get(curr_date)
        day_logs = logs_by_date.get(curr_date, [])
        d_name = WEEKDAY_NAMES_ES[curr_date.weekday()]

        # Determinar horas de entrada, salida y comida
        entrada_str = "—"
        salida_str = "—"
        sal_comida_str = "—"
        reg_comida_str = "—"

        if summary and summary.entrada:
            entrada_str = summary.entrada.strftime("%H:%M")
        elif day_logs:
            ent_p = next((l for l in day_logs if l.status == 0), day_logs[0])
            entrada_str = ent_p.punch_time.strftime("%H:%M")

        if summary and summary.salida:
            salida_str = summary.salida.strftime("%H:%M")
        elif len(day_logs) > 1:
            sal_p = next((l for l in reversed(day_logs) if l.status == 1), day_logs[-1])
            salida_str = sal_p.punch_time.strftime("%H:%M")

        # Comidas
        p_sal_c = next((l for l in day_logs if l.status == 2), None)
        p_reg_c = next((l for l in day_logs if l.status == 3), None)
        if p_sal_c:
            sal_comida_str = p_sal_c.punch_time.strftime("%H:%M")
        if p_reg_c:
            reg_comida_str = p_reg_c.punch_time.strftime("%H:%M")

        # Métricas del día
        h_trab = float(summary.horas_trabajadas) if summary else 0.0
        ret_m = summary.retardo_minutos if summary else 0
        h_dobles = float(summary.horas_extra_dobles or 0.0) if summary else 0.0
        h_triples = float(summary.horas_extra_triples or 0.0) if summary else 0.0

        # Estatus LFT e Incidencias Oficiales
        if summary:
            status_raw = summary.status.value if hasattr(summary.status, "value") else str(summary.status)
        else:
            status_raw = "dia_libre"

        if summary and summary.tipo_incidencia:
            t_inc = summary.tipo_incidencia
            if t_inc.startswith("incapacidad"):
                folio = summary.numero_incapacidad_imss or "S/F"
                ramo = "RT" if "riesgo" in t_inc else ("EG" if "enfermedad" in t_inc else "MAT")
                status_desc = f"<font color='#d97706'><b>Incapacidad IMSS [{ramo}] (Folio: {folio})</b></font>"
            elif t_inc == "vacaciones":
                total_d_trab += 1
                status_desc = "<font color='#0284c7'><b>Vacaciones</b></font>"
            elif t_inc == "falta_injustificada":
                total_faltas += 1
                status_desc = "<font color='#dc2626'><b>Falta Injustificada</b></font>"
            elif t_inc == "falta_justificada_con_sueldo":
                status_desc = "<font color='#059669'><b>Falta Justificada (C/Goce)</b></font>"
            elif t_inc == "falta_justificada_sin_sueldo":
                status_desc = "<font color='#ea580c'><b>Falta Justificada (S/Goce)</b></font>"
            elif t_inc == "permiso_con_sueldo":
                status_desc = "<font color='#059669'><b>Permiso Con Goce</b></font>"
            elif t_inc == "permiso_sin_sueldo":
                status_desc = "<font color='#ea580c'><b>Permiso Sin Goce</b></font>"
            elif t_inc == "suspension":
                status_desc = "<font color='#b91c1c'><b>Suspensión Disciplinaria</b></font>"
            else:
                status_desc = f"<font color='#475569'><b>{t_inc.replace('_', ' ').title()}</b></font>"
        elif status_raw in ("normal", "retardo"):
            total_d_trab += 1
            if status_raw == "normal":
                status_desc = "<font color='#16a34a'><b>Normal (Puntual)</b></font>"
            else:
                total_retardos += 1
                total_ret_mins += ret_m
                status_desc = f"<font color='#d97706'><b>Retardo (+{ret_m} min)</b></font>"
        elif status_raw == "festivo":
            total_d_fest += 1
            status_desc = "<font color='#2563eb'><b>Día Festivo Oficial</b></font>"
        elif status_raw == "festivo_laborado":
            total_d_fest += 1
            total_d_trab += 1
            status_desc = "<font color='#7c3aed'><b>Festivo Laborado</b></font>"
        elif status_raw == "falta":
            total_faltas += 1
            status_desc = "<font color='#dc2626'><b>Falta Injustificada</b></font>"
        elif status_raw == "dia_libre":
            total_d_desc += 1
            status_desc = "<font color='#64748b'>Descanso Semanal</font>"
        else:
            status_desc = f"<font color='#475569'>{status_raw.capitalize()}</font>"

        total_h_trab += h_trab
        total_h_dobles += h_dobles
        total_h_triples += h_triples

        # Turno programado para el día
        is_weekend = curr_date.weekday() in (5, 6)
        horario_turno = "Descanso" if is_weekend else shift_hours

        row = [
            Paragraph(curr_date.strftime("%d/%m/%y"), cell_center),
            Paragraph(d_name, cell_center),
            Paragraph(horario_turno, cell_center),
            Paragraph(entrada_str, cell_center),
            Paragraph(sal_comida_str, cell_center),
            Paragraph(reg_comida_str, cell_center),
            Paragraph(salida_str, cell_center),
            Paragraph(f"{h_trab:.2f}" if h_trab > 0 else "0.00", cell_bold_center if h_trab > 0 else cell_center),
            Paragraph(f"{ret_m}m" if ret_m > 0 else "0m", cell_center),
            Paragraph(f"{h_dobles:.2f}h" if h_dobles > 0 else "—", cell_center),
            Paragraph(f"{h_triples:.2f}h" if h_triples > 0 else "—", cell_center),
            Paragraph(status_desc, cell_style),
            Paragraph("", cell_center),  # Casilla de rúbrica
        ]
        table_data.append(row)
        curr_date += timedelta(days=1)

    t_days = Table(table_data, colWidths=col_widths, repeatRows=1)
    t_style = [
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e293b')),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
        ('TOPPADDING', (0, 0), (-1, -1), 1.8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 1.8),
    ]
    for r in range(1, len(table_data)):
        if r % 2 == 0:
            t_style.append(('BACKGROUND', (0, r), (-1, r), colors.HexColor('#f8fafc')))
    t_days.setStyle(TableStyle(t_style))
    story.append(t_days)
    story.append(Spacer(1, 4))

    # 4. CUADRO RESUMEN ACUMULADO
    dias_pagaderos = float(total_d_trab + total_d_desc + total_d_fest)
    summary_data = [
        [
            Paragraph(f"<b>Días Trab:</b> {total_d_trab}", cell_center),
            Paragraph(f"<b>Descansos:</b> {total_d_desc}", cell_center),
            Paragraph(f"<b>Festivos:</b> {total_d_fest}", cell_center),
            Paragraph(f"<b>Faltas:</b> {total_faltas}", cell_center),
            Paragraph(f"<b>Retardos:</b> {total_retardos} ({total_ret_mins}m)", cell_center),
            Paragraph(f"<b>Hrs Ordinarias:</b> {total_h_trab:.2f}", cell_center),
            Paragraph(f"<b>HE Dobles:</b> {total_h_dobles:.2f}", cell_center),
            Paragraph(f"<b>HE Triples:</b> {total_h_triples:.2f}", cell_center),
            Paragraph(f"<b>TOTAL DÍAS PAGADEROS: {dias_pagaderos:.1f}</b>", cell_bold_center),
        ]
    ]
    t_sum = Table(summary_data, colWidths=[70, 70, 65, 60, 95, 105, 80, 80, 109])
    t_sum.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#e2e8f0')),
        ('BOX', (0, 0), (-1, -1), 0.5, colors.HexColor('#94a3b8')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 2.5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2.5),
    ]))
    story.append(t_sum)
    story.append(Spacer(1, 4))

    # 5. CLÁUSULA DE CONFORMIDAD Y FIRMAS
    legal_text = (
        "<b>MANIFESTACIÓN Y CONFORMIDAD LEGAL DEL TRABAJADOR (Arts. 784, 804 y 805 de la Ley Federal del Trabajo):</b><br/>"
        "El trabajador suscrito hace constar de manera libre y voluntaria que las fechas, horas de entrada, descansos intermedios y salidas asentadas "
        "en esta tarjeta checadora reflejan con total veracidad la jornada desempeñada durante el periodo indicado, habiendo gozado de sus descansos "
        "legales y facilidades reglamentarias, sin que exista reclamación alguna sobre tiempo extraordinario no registrado ni devengado."
    )
    p_legal = Paragraph(legal_text, ParagraphStyle('Legal', parent=styles['Normal'], fontSize=6, leading=7.5, textColor=colors.HexColor('#334155')))
    story.append(p_legal)
    story.append(Spacer(1, 10))

    sig_data = [
        [
            Paragraph(
                "____________________________________________________<br/>"
                "<b>FIRMA DE CONFORMIDAD DEL TRABAJADOR</b><br/>"
                f"{full_name}<br/>"
                f"RFC: {user.rfc or 'N/A'} | CURP: {user.curp or 'N/A'}",
                cell_center,
            ),
            Paragraph(
                "____________________________________________________<br/>"
                "<b>POR LA EMPRESA / SUPERVISIÓN DE RECURSOS HUMANOS</b><br/>"
                "ADMS Airibuz Sistema Biométrico SilkFP-100TA<br/>"
                "Validación Oficial de Nómina y Control de Asistencia",
                cell_center,
            ),
        ]
    ]
    t_sig = Table(sig_data, colWidths=[367, 367])
    t_sig.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
    ]))
    story.append(t_sig)

    return story


def generate_employee_attendance_pdf(
    period: PayrollPeriodResponse,
    user: BiometricUser,
    summaries: List[AttendanceSummary],
    logs: List[AttendanceLog],
) -> bytes:
    """Genera el PDF individual de asistencia de un colaborador para el periodo."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(letter),
        leftMargin=28,
        rightMargin=28,
        topMargin=20,
        bottomMargin=20,
    )
    styles = getSampleStyleSheet()
    story = _build_employee_story(period, user, summaries, logs, styles)
    doc.build(story)
    return buffer.getvalue()


def generate_payroll_period_batch_pdf(
    period: PayrollPeriodResponse,
    users: List[BiometricUser],
    all_summaries: List[AttendanceSummary],
    all_logs: List[AttendanceLog],
) -> bytes:
    """
    Genera el expediente en PDF con todas las tarjetas checadoras de los colaboradores del periodo.
    Cada colaborador inicia en una página nueva para impresión directa en lote.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(letter),
        leftMargin=28,
        rightMargin=28,
        topMargin=20,
        bottomMargin=20,
    )
    styles = getSampleStyleSheet()

    # Indexar resúmenes y logs por PIN
    summaries_by_pin: Dict[str, List[AttendanceSummary]] = {}
    for s in all_summaries:
        summaries_by_pin.setdefault(s.employee_pin, []).append(s)

    logs_by_pin: Dict[str, List[AttendanceLog]] = {}
    for l in all_logs:
        logs_by_pin.setdefault(l.pin, []).append(l)

    story = []
    # Filtrar solo usuarios activos o con checadas
    valid_users = [u for u in users if u.is_active or u.pin in summaries_by_pin]

    for index, user in enumerate(valid_users):
        emp_summaries = summaries_by_pin.get(user.pin, [])
        emp_logs = logs_by_pin.get(user.pin, [])

        user_story = _build_employee_story(period, user, emp_summaries, emp_logs, styles)
        story.extend(user_story)

        if index < len(valid_users) - 1:
            story.append(PageBreak())

    if not story:
        story.append(Paragraph("No hay colaboradores para generar el reporte de asistencia.", styles['Normal']))

    doc.build(story)
    return buffer.getvalue()
