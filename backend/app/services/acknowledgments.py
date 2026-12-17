"""
Acuses impresos del registro semanal de jornada.

El PDF se genera SIEMPRE desde la versión cerrada (snapshot) del periodo: lo que el trabajador firma
es exactamente lo que se envió al sistema de nómina. Cada acuse lleva un folio único y la huella
SHA-256 de su contenido, de modo que una hoja firmada puede ligarse sin ambigüedad a la versión
electrónica (LFT art. 132 fr. XXXIV: el registro hace prueba plena si se acredita que fue acordado
entre la persona trabajadora y la empleadora).
"""
from __future__ import annotations

import io
import json
import uuid
from datetime import date
from typing import Dict, List, Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.prenomina import PayrollAcknowledgment, PayrollPeriodSnapshot
from app.services.prenomina import canonical_json, sha256_hex

DIAS = {1: "Lun", 2: "Mar", 3: "Mié", 4: "Jue", 5: "Vie", 6: "Sáb", 7: "Dom"}
ESTATUS = {
    "normal": "Asistencia", "retardo": "Retardo", "falta": "Falta", "incidencia": "Incidencia",
    "dia_libre": "Descanso", "justificado": "Justificado", "festivo": "Festivo",
    "festivo_laborado": "Festivo laborado", "pendiente_revision": "Pendiente",
}
TIPOS = {"percepcion": "Percepción", "deduccion": "Deducción", "informativo": "Informativo"}
UNIDADES = {"dias": ("día", "días"), "eventos": ("evento", "eventos")}
ACK_STATUSES = ("pendiente", "firmado_conforme", "firmado_con_observaciones", "se_nego_a_firmar")


def employee_document(payload: dict, payload_hash: str, emp: dict) -> dict:
    return {"periodo": payload["periodo"], "documento_sha256": payload_hash, "empleado": emp}


def folio_for(period_start: date, version: int, pin: str) -> str:
    return f"A{period_start.strftime('%y%m%d')}-V{version}-{pin}"[:40]


async def create_acknowledgments(db: AsyncSession, period, snapshot: PayrollPeriodSnapshot, payload: dict) -> int:
    n = 0
    for emp in payload["empleados"]:
        doc = employee_document(payload, snapshot.payload_hash, emp)
        db.add(PayrollAcknowledgment(
            id=uuid.uuid4(), period_id=period.id, snapshot_id=snapshot.id, version=snapshot.version,
            pin=emp["pin"], folio=folio_for(period.fecha_inicio, snapshot.version, emp["pin"]),
            documento_hash=sha256_hex(canonical_json(doc)), status="pendiente",
        ))
        n += 1
    await db.flush()
    return n


def _hm(minutes: int) -> str:
    if not minutes:
        return "—"
    h, m = divmod(int(minutes), 60)
    return f"{h}:{m:02d}"


def _time(iso: Optional[str]) -> str:
    return iso[11:16] if iso else "—"


def _empresa_dict(empresa) -> dict:
    """Acepta el nombre (versiones anteriores) o el diccionario completo de datos del patrón."""
    if isinstance(empresa, dict):
        return empresa
    return {"empresa_nombre": empresa or ""}


def _employee_story(payload: dict, payload_hash: str, emp: dict, ack: Optional[PayrollAcknowledgment],
                    empresa, styles, extra: Optional[dict] = None) -> List:
    p = payload["periodo"]
    small = ParagraphStyle("small", parent=styles["Normal"], fontSize=7.5, leading=9)
    normal = ParagraphStyle("n", parent=styles["Normal"], fontSize=8.5, leading=10.5)
    title = ParagraphStyle("t", parent=styles["Heading2"], fontSize=12, spaceAfter=2)
    story: List = []
    story.append(Paragraph("Registro electrónico de jornada — acuse semanal", title))
    e = _empresa_dict(empresa)
    x = extra or {}
    linea = "________________"
    story.append(Paragraph(
        f"<b>Empresa:</b> {e.get('empresa_nombre') or linea * 2} &nbsp;&nbsp; <b>RFC:</b> {e.get('empresa_rfc') or linea} "
        f"&nbsp;&nbsp; <b>Registro patronal IMSS:</b> {e.get('empresa_registro_patronal') or linea}", normal))
    centro = e.get("centro_trabajo") or ""
    if e.get("centro_domicilio"):
        centro = f"{centro} — {e['centro_domicilio']}" if centro else e["centro_domicilio"]
    story.append(Paragraph(
        f"<b>Centro de trabajo:</b> {centro or linea * 2} &nbsp;&nbsp; "
        f"<b>Semana:</b> {p['fecha_inicio']} al {p['fecha_fin']} &nbsp;&nbsp; <b>Versión:</b> {p['version']}", normal))
    story.append(Spacer(1, 3))
    datos = Table([
        [Paragraph(f"<b>Trabajador:</b> {emp.get('nombre') or '—'}", normal),
         Paragraph(f"<b>No. de trabajador:</b> {emp.get('numero_trabajador') or '—'} &nbsp; <b>PIN:</b> {emp['pin']}", normal)],
        [Paragraph(f"<b>CURP:</b> {emp.get('curp') or x.get('curp') or '—'}", normal),
         Paragraph(f"<b>Puesto:</b> {emp.get('puesto') or x.get('puesto') or '—'}", normal)],
        [Paragraph(f"<b>RFC:</b> {emp.get('rfc') or '—'}", normal),
         Paragraph(f"<b>NSS:</b> {emp.get('nss') or '—'}", normal)],
    ], colWidths=[104 * mm, 100 * mm])
    datos.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#9aa4b2")),
                               ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f7f8fa")),
                               ("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5)]))
    story.append(datos)
    story.append(Spacer(1, 4))

    head = ["Fecha", "Día", "Horario", "Entrada", "Salida", "Checadas", "Laborado", "Retardo",
            "No lab.", "Extra D", "Extra T", "Estatus"]
    rows = [head]
    for d in emp["dias"]:
        hp = d.get("horario_programado")
        horario = f"{hp['entrada']}-{hp['salida']}" if hp else "Descanso"
        checadas = " ".join(_time(c["hora"]) + ("*" if c["origen"] == "manual" else "") for c in d.get("checadas", []))
        estatus = ESTATUS.get(d["estatus"], d["estatus"])
        if d.get("tipo_incidencia") and d["estatus"] in ("justificado",):
            estatus = d["tipo_incidencia"].replace("_", " ").capitalize()
        rows.append([
            d["fecha"][5:], DIAS.get(d["dia_semana"], ""), horario, _time(d.get("entrada")), _time(d.get("salida")),
            Paragraph(checadas or "—", small), _hm(d["minutos_laborados"]), _hm(d["minutos_retardo"]),
            _hm(d["minutos_no_laborados"] if d["estatus"] in ("normal", "retardo", "incidencia") else 0),
            _hm(d["minutos_extra_dobles"]), _hm(d["minutos_extra_triples"]), Paragraph(estatus, small),
        ])
    t = emp["totales"]
    rows.append(["Totales", "", _hm(t["minutos_programados"]), "", "", "", _hm(t["minutos_laborados"]), "",
                 _hm(t["minutos_no_laborados"]), _hm(t["minutos_extra_dobles"]), _hm(t["minutos_extra_triples"]),
                 f"Faltas: {t['faltas']}"])
    widths = [13 * mm, 9 * mm, 21 * mm, 13 * mm, 13 * mm, 33 * mm, 15 * mm, 13 * mm, 13 * mm, 13 * mm, 13 * mm, 22 * mm]
    tbl = Table(rows, colWidths=widths, repeatRows=1)
    tbl.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8ecf2")),
        ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#f4f6f9")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#9aa4b2")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (6, 1), (10, -1), "RIGHT"),
    ]))
    story.append(tbl)
    story.append(Paragraph("Tiempos en horas:minutos. * = checada manual autorizada.", small))
    story.append(Spacer(1, 4))

    if emp.get("resumen_incidencias"):
        inc_rows = [["Concepto", "Tipo", "Cantidad"]]
        for i in emp["resumen_incidencias"]:
            if i["unidad"] == "minutos":
                cant = _hm(i["cantidad"])
            else:
                sing, plur = UNIDADES.get(i["unidad"], (i["unidad"], i["unidad"]))
                cant = f"{i['cantidad']} {sing if i['cantidad'] == 1 else plur}"
            inc_rows.append([i["nombre"], TIPOS.get(i["tipo"], i["tipo"]), cant])
        it = Table(inc_rows, colWidths=[110 * mm, 30 * mm, 30 * mm])
        it.setStyle(TableStyle([
            ("FONTSIZE", (0, 0), (-1, -1), 7.5),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8ecf2")),
            ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#9aa4b2")),
            ("ALIGN", (2, 1), (2, -1), "RIGHT"),
        ]))
        story.append(Paragraph("<b>Incidencias que se envían a nómina</b>", normal))
        story.append(it)
        story.append(Spacer(1, 4))

    alertas = [a for d in emp["dias"] for a in d.get("alertas_legales", [])]
    if alertas:
        story.append(Paragraph("<b>Observaciones legales:</b> " + " · ".join(alertas), small))

    doc_hash = ack.documento_hash if ack else sha256_hex(canonical_json(employee_document(payload, payload_hash, emp)))
    folio = ack.folio if ack else "—"
    firma = Table([
        ["", "", "", ""],
        [Paragraph(f"Firma de la persona trabajadora<br/><b>{emp.get('nombre') or ''}</b>", ParagraphStyle("c", parent=small, alignment=1)), "", "Huella dactilar\n(índice derecho)", "Nombre y firma de quien entrega"],
    ], colWidths=[68 * mm, 6 * mm, 32 * mm, 68 * mm], rowHeights=[30 * mm, 10 * mm])
    firma.setStyle(TableStyle([
        ("LINEABOVE", (0, 1), (0, 1), 0.6, colors.black),
        ("LINEABOVE", (3, 1), (3, 1), 0.6, colors.black),
        ("BOX", (2, 0), (2, 0), 0.8, colors.black),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 1), (-1, 1), "TOP"),
    ]))
    story.append(KeepTogether([
        Spacer(1, 4),
        Paragraph(
            "Reconozco que el presente registro de mi jornada de trabajo (entradas, salidas, tiempo laborado e "
            "incidencias) corresponde a la semana indicada y fue generado por el sistema de registro electrónico "
            "acordado con la empresa. Marque una opción:", normal),
        Paragraph("[&nbsp;&nbsp;] Conforme &nbsp;&nbsp;&nbsp; [&nbsp;&nbsp;] Con observaciones:"
                  " ____________________________________________________________", normal),
        Spacer(1, 2),
        firma,
        Spacer(1, 3),
        Paragraph(
            f"<b>Folio:</b> {folio} &nbsp; <b>Huella del acuse (SHA-256):</b> {doc_hash}<br/>"
            f"<b>Huella de la versión enviada a nómina:</b> {payload_hash}", small),
    ]))
    return story


def build_acuses_pdf(snapshot: PayrollPeriodSnapshot, pins: Optional[List[str]],
                     acks: Dict[str, PayrollAcknowledgment], empresa, extras: Optional[Dict[str, dict]] = None) -> bytes:
    payload = json.loads(snapshot.payload)
    styles = getSampleStyleSheet()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=10 * mm, rightMargin=10 * mm,
                            topMargin=10 * mm, bottomMargin=10 * mm,
                            title=f"Acuses {payload['periodo']['fecha_inicio']} v{payload['periodo']['version']}")
    story: List = []
    emps = [e for e in payload["empleados"] if not pins or e["pin"] in pins]
    for i, emp in enumerate(emps):
        if i:
            story.append(PageBreak())
        story.extend(_employee_story(payload, snapshot.payload_hash, emp, acks.get(emp["pin"]), empresa, styles,
                                     (extras or {}).get(emp["pin"])))
    if not story:
        story.append(Paragraph("Sin trabajadores en esta versión.", styles["Normal"]))
    doc.build(story)
    return buf.getvalue()


async def acks_for(db: AsyncSession, period_id, version: int) -> Dict[str, PayrollAcknowledgment]:
    rows = (await db.execute(select(PayrollAcknowledgment).where(
        PayrollAcknowledgment.period_id == period_id, PayrollAcknowledgment.version == version))).scalars().all()
    return {a.pin: a for a in rows}
