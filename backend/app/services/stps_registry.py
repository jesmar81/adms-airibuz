"""
Registro electrónico de jornada para la autoridad laboral (Disposiciones STPS, DOF 16-12-2026).

Un solo documento de datos (`build_registry`) del que salen el JSON, el CSV y el PDF, así que los tres
coinciden. `datos_sha256` es el SHA-256 del contenido canónico: el mismo en los tres formatos y en la
bitácora (`registry_exports`), de modo que un PDF impreso se concilia con su JSON y con la cadena.

Contiene: patrón (nombre o razón social, RFC, registro patronal, centro de trabajo), trabajador (nombre,
CURP, puesto), jornada diaria (entrada, salida, horas ordinarias y extra, comida y descansos,
incidencias), cada checada ORIGINAL con su evento en la bitácora y su sello de tiempo, y los ajustes
autorizados (la checada original nunca se modifica).
"""
from __future__ import annotations

import csv
import io
import json
import zoneinfo
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.integrity import fmt_ts
from app.services.prenomina import canonical_json, sha256_hex

MX = zoneinfo.ZoneInfo("America/Mexico_City")
TITULO = "REGISTRO ELECTRÓNICO DE LA JORNADA LABORAL"
FUNDAMENTO = "LFT art. 132 fr. XXXIV; Disposiciones de carácter general de la STPS (DOF 16-12-2026)"
EMPRESA_CAMPOS = ("empresa_nombre", "empresa_rfc", "empresa_registro_patronal", "centro_trabajo", "centro_domicilio")


def _hm(dt: Optional[datetime]) -> Optional[str]:
    return dt.astimezone(MX).strftime("%H:%M") if dt else None


async def _settings(db: AsyncSession) -> Dict[str, str]:
    rows = (await db.execute(text("SELECT key, value FROM app_settings WHERE key = ANY(:k)"),
                             {"k": list(EMPRESA_CAMPOS)})).all()
    vals = {k: v for k, v in rows}
    return {k: (vals.get(k) or "") for k in EMPRESA_CAMPOS}


async def build_registry(db: AsyncSession, desde: date, hasta: date, pin: Optional[str] = None) -> Dict[str, Any]:
    """Datos del registro (sin fecha de generación: el mismo rango da el mismo `datos_sha256`)."""
    ini = datetime.combine(desde, time.min, tzinfo=MX)
    fin = datetime.combine(hasta + timedelta(days=1), time.min, tzinfo=MX)
    p = {"ini": ini, "fin": fin, "pin": pin, "desde": desde, "hasta": hasta}
    emp = await _settings(db)

    workers = (await db.execute(text(
        "SELECT DISTINCT ON (u.pin) u.pin, u.numero_trabajador, u.curp, u.puesto, u.fecha_alta, u.fecha_baja, "
        "coalesce(nullif(concat_ws(' ', u.nombres, u.apellido_paterno, u.apellido_materno), ''), u.name) AS nombre "
        "FROM biometric_users u "
        "WHERE (CAST(:pin AS text) IS NULL OR u.pin = :pin) AND ("
        "  EXISTS (SELECT 1 FROM attendance_logs a WHERE a.pin = u.pin AND a.punch_time >= :ini AND a.punch_time < :fin) OR "
        "  EXISTS (SELECT 1 FROM attendance_summaries s WHERE s.employee_pin = u.pin AND s.fecha BETWEEN :desde AND :hasta)) "
        "ORDER BY u.pin, u.is_active DESC"), p)).mappings().all()

    summaries = (await db.execute(text(
        "SELECT employee_pin AS pin, fecha, entrada, salida, status, tipo_incidencia, con_goce_sueldo, "
        "minutos_programados, minutos_laborados, minutos_comida, minutos_no_laborados, retardo_minutos, "
        "minutos_salida_anticipada, minutos_extra_dobles, minutos_extra_triples, minutos_permiso_con_goce, pausas, notes "
        "FROM attendance_summaries WHERE fecha BETWEEN :desde AND :hasta AND (CAST(:pin AS text) IS NULL OR employee_pin = :pin) "
        "ORDER BY employee_pin, fecha"), p)).mappings().all()

    punches = (await db.execute(text(
        "SELECT a.id::text AS id, a.pin, a.punch_time, a.status, a.verify_mode, a.is_manual, a.manual_reason, a.operator, "
        "a.created_at, d.sn AS dispositivo, l.seq, l.entry_hash "
        "FROM attendance_logs a "
        "LEFT JOIN devices d ON d.id = a.device_id "
        "LEFT JOIN LATERAL (SELECT seq, entry_hash FROM integrity_ledger il WHERE il.entity_type = 'attendance_log' "
        "                   AND il.entity_id = a.id ORDER BY seq LIMIT 1) l ON true "
        "WHERE a.punch_time >= :ini AND a.punch_time < :fin AND (CAST(:pin AS text) IS NULL OR a.pin = :pin) "
        "ORDER BY a.pin, a.punch_time, a.id"), p)).mappings().all()

    adjs = (await db.execute(text(
        "SELECT x.id::text AS id, x.attendance_log_id::text AS log_id, x.pin, x.tipo_ajuste, x.fecha_hora_ajuste, x.sentido, "
        "x.motivo, coalesce(sp.full_name, sp.username) AS solicitado_por, coalesce(ap.full_name, ap.username) AS aprobado_por, "
        "x.fecha_aprobacion, x.con_goce_sueldo "
        "FROM attendance_adjustments x "
        "LEFT JOIN user_profiles sp ON sp.id = x.solicitado_por_user_id "
        "LEFT JOIN user_profiles ap ON ap.id = x.aprobado_por_user_id WHERE x.status = 'aprobado' AND x.fecha_hora_ajuste >= :ini AND x.fecha_hora_ajuste < :fin "
        "AND (CAST(:pin AS text) IS NULL OR x.pin = :pin) ORDER BY x.pin, x.fecha_hora_ajuste, x.id"), p)).mappings().all()

    seals = (await db.execute(text(
        "SELECT sealed_date, from_seq, to_seq, head_hash, tsa_url, tsa_gen_time, tsa_serial FROM integrity_seals "
        "WHERE status = 'sellado' ORDER BY to_seq"))).mappings().all()

    def seal_for(seq):
        if seq is None:
            return None
        return next((s for s in seals if s["to_seq"] >= seq), None)

    por_pin: Dict[str, Dict[str, Any]] = {}
    for w in workers:
        por_pin[w["pin"]] = {
            "pin": w["pin"], "numero_trabajador": w["numero_trabajador"], "nombre": w["nombre"],
            "curp": w["curp"], "puesto": w["puesto"],
            "fecha_alta": w["fecha_alta"].isoformat() if w["fecha_alta"] else None,
            "fecha_baja": w["fecha_baja"].isoformat() if w["fecha_baja"] else None,
            "jornadas": [], "checadas": [], "ajustes_autorizados": [],
        }

    def worker(pin_: str) -> Dict[str, Any]:
        return por_pin.setdefault(pin_, {"pin": pin_, "numero_trabajador": None, "nombre": None, "curp": None,
                                         "puesto": None, "fecha_alta": None, "fecha_baja": None,
                                         "jornadas": [], "checadas": [], "ajustes_autorizados": []})

    for s in summaries:
        dobles, triples = int(s["minutos_extra_dobles"] or 0), int(s["minutos_extra_triples"] or 0)
        laborados = int(s["minutos_laborados"] or 0)
        worker(s["pin"])["jornadas"].append({
            "fecha": s["fecha"].isoformat(),
            "entrada": _hm(s["entrada"]), "salida": _hm(s["salida"]),
            "estado": s["status"], "incidencia": s["tipo_incidencia"],
            "con_goce_sueldo": s["con_goce_sueldo"],
            "minutos_programados": int(s["minutos_programados"] or 0),
            "minutos_laborados": laborados,
            "minutos_ordinarios": max(0, laborados - dobles - triples),
            "minutos_extra_dobles": dobles, "minutos_extra_triples": triples,
            "minutos_comida": int(s["minutos_comida"] or 0),
            "descansos": s["pausas"] or [],
            "minutos_retardo": int(s["retardo_minutos"] or 0),
            "minutos_salida_anticipada": int(s["minutos_salida_anticipada"] or 0),
            "minutos_no_laborados": int(s["minutos_no_laborados"] or 0),
            "minutos_permiso_con_goce": int(s["minutos_permiso_con_goce"] or 0),
            "notas": s["notes"],
        })

    for r in punches:
        s = seal_for(r["seq"])
        local = r["punch_time"].astimezone(MX)
        worker(r["pin"])["checadas"].append({
            "checada_id": r["id"], "fecha": local.date().isoformat(), "hora": local.strftime("%H:%M:%S"),
            "sentido": r["status"], "origen": "manual" if r["is_manual"] else "reloj",
            "dispositivo": r["dispositivo"], "motivo_manual": r["manual_reason"], "operador": r["operator"],
            "recibido_en": fmt_ts(r["created_at"]),
            "bitacora_seq": r["seq"], "bitacora_hash": r["entry_hash"],
            "sello_tsa_fecha": fmt_ts(s["tsa_gen_time"]) if s else None,
        })

    for a in adjs:
        worker(a["pin"])["ajustes_autorizados"].append({
            "ajuste_id": a["id"], "tipo": a["tipo_ajuste"], "checada_original_id": a["log_id"],
            "fecha_hora": a["fecha_hora_ajuste"].astimezone(MX).strftime("%Y-%m-%d %H:%M"), "sentido": a["sentido"],
            "motivo": a["motivo"], "solicitado_por": a["solicitado_por"], "aprobado_por": a["aprobado_por"],
            "aprobado_en": fmt_ts(a["fecha_aprobacion"]), "con_goce_sueldo": bool(a["con_goce_sueldo"]),
        })

    rango_seq = [c["bitacora_seq"] for w in por_pin.values() for c in w["checadas"] if c["bitacora_seq"]]
    sellos = [s for s in seals if rango_seq and s["to_seq"] >= min(rango_seq) and s["from_seq"] <= max(rango_seq)]
    return {
        "titulo": TITULO, "fundamento": FUNDAMENTO,
        "patron": {"nombre_o_razon_social": emp["empresa_nombre"], "rfc": emp["empresa_rfc"],
                   "registro_patronal": emp["empresa_registro_patronal"]},
        "centro_trabajo": {"nombre": emp["centro_trabajo"], "domicilio": emp["centro_domicilio"]},
        "zona_horaria": "America/Mexico_City",
        "desde": desde.isoformat(), "hasta": hasta.isoformat(), "pin": pin,
        "trabajadores": [por_pin[k] for k in sorted(por_pin, key=lambda x: (len(x), x))],
        "sellos_tiempo": [{"fecha": s["sealed_date"].isoformat(), "desde_seq": s["from_seq"], "hasta_seq": s["to_seq"],
                           "hash_cadena": s["head_hash"], "tsa": s["tsa_url"], "tsa_fecha": fmt_ts(s["tsa_gen_time"]),
                           "tsa_serie": s["tsa_serial"]} for s in sellos],
    }


def datos_hash(datos: Dict[str, Any]) -> str:
    return sha256_hex(canonical_json(datos))


def faltantes(datos: Dict[str, Any]) -> List[str]:
    """Datos obligatorios que faltan (se avisan en el documento; no impiden exportar)."""
    out = []
    if not datos["patron"]["nombre_o_razon_social"]:
        out.append("Nombre o razón social del patrón")
    if not (datos["patron"]["rfc"] or datos["patron"]["registro_patronal"]):
        out.append("RFC o registro patronal del patrón")
    for w in datos["trabajadores"]:
        falta = [n for n, k in (("nombre", "nombre"), ("CURP", "curp"), ("puesto", "puesto")) if not w.get(k)]
        if falta:
            out.append(f"PIN {w['pin']}: falta {', '.join(falta)}")
    return out


def to_json(datos: Dict[str, Any], dh: str, generado_por: str) -> str:
    doc = dict(datos, datos_sha256=dh, datos_faltantes=faltantes(datos),
               generado_en=fmt_ts(datetime.now(timezone.utc)), generado_por=generado_por)
    return json.dumps(doc, ensure_ascii=False, indent=2, default=str)


def to_csv(datos: Dict[str, Any], dh: str, generado_por: str) -> str:
    buf = io.StringIO()
    buf.write("﻿")
    w = csv.writer(buf)
    pat, ct = datos["patron"], datos["centro_trabajo"]
    w.writerow([TITULO, f"{datos['desde']} a {datos['hasta']}", FUNDAMENTO])
    w.writerow(["Patrón", pat["nombre_o_razon_social"], "RFC", pat["rfc"], "Registro patronal", pat["registro_patronal"]])
    w.writerow(["Centro de trabajo", ct["nombre"], "Domicilio", ct["domicilio"]])
    w.writerow(["datos_sha256", dh, "Generado por", generado_por, "Generado en", fmt_ts(datetime.now(timezone.utc))])
    w.writerow([])
    w.writerow(["JORNADAS"])
    jcols = ["fecha", "entrada", "salida", "estado", "incidencia", "minutos_programados", "minutos_laborados",
             "minutos_ordinarios", "minutos_extra_dobles", "minutos_extra_triples", "minutos_comida",
             "minutos_retardo", "minutos_salida_anticipada", "minutos_no_laborados", "minutos_permiso_con_goce", "notas"]
    wcols = ["pin", "numero_trabajador", "nombre", "curp", "puesto"]
    w.writerow(wcols + jcols)
    for t in datos["trabajadores"]:
        for j in t["jornadas"]:
            w.writerow([t[c] for c in wcols] + [j[c] for c in jcols])
    w.writerow([])
    w.writerow(["CHECADAS ORIGINALES (no se modifican; las correcciones son ajustes aparte)"])
    ccols = ["fecha", "hora", "sentido", "origen", "dispositivo", "motivo_manual", "operador", "recibido_en",
             "checada_id", "bitacora_seq", "bitacora_hash", "sello_tsa_fecha"]
    w.writerow(["pin", "nombre"] + ccols)
    for t in datos["trabajadores"]:
        for c in t["checadas"]:
            w.writerow([t["pin"], t["nombre"]] + [c[k] for k in ccols])
    w.writerow([])
    w.writerow(["AJUSTES AUTORIZADOS"])
    acols = ["fecha_hora", "tipo", "sentido", "motivo", "solicitado_por", "aprobado_por", "aprobado_en",
             "con_goce_sueldo", "checada_original_id", "ajuste_id"]
    w.writerow(["pin", "nombre"] + acols)
    for t in datos["trabajadores"]:
        for a in t["ajustes_autorizados"]:
            w.writerow([t["pin"], t["nombre"]] + [a[k] for k in acols])
    if datos["sellos_tiempo"]:
        w.writerow([])
        w.writerow(["SELLOS DE TIEMPO RFC 3161"])
        w.writerow(list(datos["sellos_tiempo"][0].keys()))
        for s in datos["sellos_tiempo"]:
            w.writerow(list(s.values()))
    return buf.getvalue()


def _h(m: int) -> str:
    return f"{m // 60}:{m % 60:02d}"


def to_pdf(datos: Dict[str, Any], dh: str, generado_por: str) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import landscape, letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    st = getSampleStyleSheet()
    small = ParagraphStyle("small", parent=st["Normal"], fontSize=7, leading=8.5)
    norm = ParagraphStyle("norm", parent=st["Normal"], fontSize=8.5, leading=10.5)
    generado = datetime.now(MX).strftime("%Y-%m-%d %H:%M")
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(letter), leftMargin=8 * mm, rightMargin=8 * mm,
                            topMargin=8 * mm, bottomMargin=12 * mm,
                            title=f"Registro de jornada {datos['desde']} a {datos['hasta']}")

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 6.5)
        canvas.drawString(8 * mm, 6 * mm, f"datos_sha256: {dh}  ·  Generado {generado} por {generado_por}  ·  "
                                          f"El mismo hash aparece en el JSON/CSV y en la bitácora de integridad.")
        canvas.drawRightString(d.pagesize[0] - 8 * mm, 6 * mm, f"Página {d.page}")
        canvas.restoreState()

    pat, ct = datos["patron"], datos["centro_trabajo"]
    grid = TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.grey), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8e8e8")),
                       ("FONTSIZE", (0, 0), (-1, -1), 7), ("VALIGN", (0, 0), (-1, -1), "TOP")])

    def header():
        return [
            Paragraph(f"<b>{TITULO}</b> — {datos['desde']} a {datos['hasta']}", st["Heading3"]),
            Paragraph(f"<b>Patrón:</b> {pat['nombre_o_razon_social'] or '—'} · <b>RFC:</b> {pat['rfc'] or '—'} · "
                      f"<b>Registro patronal:</b> {pat['registro_patronal'] or '—'} · <b>Centro de trabajo:</b> "
                      f"{ct['nombre'] or '—'} {('· ' + ct['domicilio']) if ct['domicilio'] else ''}", norm),
            Paragraph(FUNDAMENTO + ". Horas en h:mm, hora del centro de México.", small),
            Spacer(1, 2 * mm),
        ]

    story: List = []
    falt = faltantes(datos)
    if falt:
        story += header() + [Paragraph("<b>Datos obligatorios por completar:</b> " + "; ".join(falt), norm)]
    for i, t in enumerate(datos["trabajadores"]):
        if story:
            story.append(PageBreak())
        story += header()
        story.append(Paragraph(f"<b>Trabajador:</b> {t['nombre'] or '—'} · <b>No.:</b> {t['numero_trabajador'] or '—'} · "
                               f"<b>PIN:</b> {t['pin']} · <b>CURP:</b> {t['curp'] or '—'} · <b>Puesto:</b> {t['puesto'] or '—'}", norm))
        story.append(Spacer(1, 2 * mm))
        rows = [["Fecha", "Entrada", "Salida", "Estado / incidencia", "Prog.", "Laboradas", "Ordinarias", "Extra 2x",
                 "Extra 3x", "Comida", "Descansos", "Retardo", "No lab.", "Perm. goce", "Notas"]]
        tot = dict(p=0, l=0, o=0, d=0, t=0, c=0, r=0, n=0, g=0)
        for j in t["jornadas"]:
            desc = ", ".join(f"{p.get('tipo')} {p.get('salida') or '?'}-{p.get('regreso') or '?'}" for p in j["descansos"]
                             if isinstance(p, dict) and p.get("tipo") != "comida")
            est = j["estado"] + (f" / {j['incidencia']}" if j["incidencia"] else "")
            rows.append([j["fecha"], j["entrada"] or "", j["salida"] or "", Paragraph(est, small), _h(j["minutos_programados"]),
                         _h(j["minutos_laborados"]), _h(j["minutos_ordinarios"]), _h(j["minutos_extra_dobles"]),
                         _h(j["minutos_extra_triples"]), _h(j["minutos_comida"]), Paragraph(desc, small), _h(j["minutos_retardo"]),
                         _h(j["minutos_no_laborados"]), _h(j["minutos_permiso_con_goce"]), Paragraph(j["notas"] or "", small)])
            for k, f in (("p", "minutos_programados"), ("l", "minutos_laborados"), ("o", "minutos_ordinarios"),
                         ("d", "minutos_extra_dobles"), ("t", "minutos_extra_triples"), ("c", "minutos_comida"),
                         ("r", "minutos_retardo"), ("n", "minutos_no_laborados"), ("g", "minutos_permiso_con_goce")):
                tot[k] += j[f]
        rows.append(["Total", "", "", "", _h(tot["p"]), _h(tot["l"]), _h(tot["o"]), _h(tot["d"]), _h(tot["t"]), _h(tot["c"]),
                     "", _h(tot["r"]), _h(tot["n"]), _h(tot["g"]), ""])
        tb = Table(rows, repeatRows=1, colWidths=[17 * mm, 12 * mm, 12 * mm, 30 * mm, 11 * mm, 14 * mm, 14 * mm, 12 * mm,
                                                  12 * mm, 12 * mm, 30 * mm, 12 * mm, 15 * mm, 15 * mm, 34 * mm])
        tb.setStyle(grid)
        story.append(tb)
        story.append(Spacer(1, 3 * mm))
        story.append(Paragraph("<b>Checadas originales</b> (no se modifican; cada una con su evento en la bitácora encadenada)", norm))
        crow = [["Fecha", "Hora", "Sentido", "Origen", "Dispositivo / motivo", "Seq", "Hash del evento", "Sello TSA"]]
        for c in t["checadas"]:
            crow.append([c["fecha"], c["hora"], c["sentido"], c["origen"],
                         Paragraph(c["dispositivo"] or f"{c['motivo_manual'] or ''} ({c['operador'] or ''})", small),
                         c["bitacora_seq"] or "", Paragraph(c["bitacora_hash"] or "", small), c["sello_tsa_fecha"] or "pendiente"])
        ct_ = Table(crow, repeatRows=1, colWidths=[18 * mm, 15 * mm, 13 * mm, 13 * mm, 45 * mm, 12 * mm, 105 * mm, 38 * mm])
        ct_.setStyle(grid)
        story.append(ct_)
        if t["ajustes_autorizados"]:
            story.append(Spacer(1, 3 * mm))
            story.append(Paragraph("<b>Ajustes autorizados</b> (corrigen el cálculo sin borrar la checada original)", norm))
            arow = [["Fecha y hora", "Tipo", "Motivo", "Solicitó", "Aprobó", "Aprobado en"]]
            for a in t["ajustes_autorizados"]:
                arow.append([a["fecha_hora"], a["tipo"] + (" (con goce)" if a["con_goce_sueldo"] else ""),
                             Paragraph(a["motivo"] or "", small), a["solicitado_por"] or "", a["aprobado_por"] or "",
                             a["aprobado_en"] or ""])
            at = Table(arow, repeatRows=1, colWidths=[28 * mm, 25 * mm, 95 * mm, 35 * mm, 35 * mm, 41 * mm])
            at.setStyle(grid)
            story.append(at)
    if not datos["trabajadores"]:
        story += header() + [Paragraph("Sin registros en el periodo.", norm)]
    if datos["sellos_tiempo"]:
        story.append(PageBreak())
        story += header()
        story.append(Paragraph("<b>Sellos de tiempo RFC 3161 que amparan estas checadas</b>", norm))
        srow = [["Fecha", "Eventos", "Hash de la cadena", "TSA", "Fecha TSA", "Serie"]]
        for s in datos["sellos_tiempo"]:
            srow.append([s["fecha"], f"{s['desde_seq']}–{s['hasta_seq']}", Paragraph(s["hash_cadena"], small),
                         Paragraph(s["tsa"] or "", small), s["tsa_fecha"] or "", Paragraph(str(s["tsa_serie"] or ""), small)])
        stt = Table(srow, repeatRows=1, colWidths=[18 * mm, 20 * mm, 100 * mm, 50 * mm, 38 * mm, 33 * mm])
        stt.setStyle(grid)
        story.append(stt)
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
