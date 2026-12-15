"""
Registro electrónico de jornada (LFT art. 132 fr. XXXIV): estado y verificación de la bitácora de
integridad, sellos de tiempo RFC 3161 y exportación del registro para la autoridad laboral.
"""
import csv
import io
import json
import uuid
from datetime import date, datetime, time, timedelta, timezone
from typing import Optional
import zoneinfo

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_permission
from app.schemas.auth import UserProfile
from app.services.integrity import fmt_ts, verify_ledger, verify_seals

router = APIRouter(prefix="/integridad", tags=["Registro electrónico de jornada — Integridad"])
MX = zoneinfo.ZoneInfo("America/Mexico_City")


@router.get("/estado")
async def integrity_status(db: AsyncSession = Depends(get_db),
                           _: UserProfile = Depends(require_permission("attendance", "read"))):
    head = (await db.execute(text("SELECT last_seq, last_hash FROM integrity_ledger_head WHERE id = 1"))).mappings().first()
    last_seal = (await db.execute(text(
        "SELECT id::text AS id, sealed_date, to_seq, status, tsa_url, tsa_gen_time, last_error, attempts "
        "FROM integrity_seals ORDER BY to_seq DESC, created_at DESC LIMIT 1"))).mappings().first()
    counts = (await db.execute(text(
        "SELECT count(*) FILTER (WHERE status = 'sellado') AS sellados, count(*) FILTER (WHERE status <> 'sellado') AS pendientes "
        "FROM integrity_seals"))).mappings().first()
    sealed_seq = (await db.execute(text("SELECT coalesce(max(to_seq), 0) FROM integrity_seals WHERE status = 'sellado'"))).scalar()
    return {
        "ultimo_evento": head["last_seq"] if head else 0,
        "ultimo_hash": head["last_hash"] if head else None,
        "eventos_sin_sellar": (head["last_seq"] if head else 0) - (sealed_seq or 0),
        "sellos_emitidos": counts["sellados"],
        "sellos_pendientes": counts["pendientes"],
        "ultimo_sello": {
            **{k: last_seal[k] for k in ("id", "to_seq", "status", "tsa_url", "last_error", "attempts")},
            "fecha": last_seal["sealed_date"].isoformat(),
            "tsa_fecha": fmt_ts(last_seal["tsa_gen_time"]),
        } if last_seal else None,
    }


@router.get("/verificar")
async def integrity_verify(db: AsyncSession = Depends(get_db),
                           _: UserProfile = Depends(require_permission("attendance", "read"))):
    """Verificación completa e independiente (recalcula todos los hashes en el servidor de aplicación)."""
    return await verify_ledger(db)


@router.get("/sellos")
async def list_seals(db: AsyncSession = Depends(get_db),
                     _: UserProfile = Depends(require_permission("attendance", "read"))):
    return await verify_seals(db)


@router.post("/sellar")
async def seal_now(_: UserProfile = Depends(require_permission("security", "update"))):
    """Emite un sello inmediato de la cabeza de la bitácora (además del sello diario automático)."""
    from app.workers.tasks.integrity_tasks import create_seal_async, stamp_seal_async  # noqa: F401
    seal_id = await create_seal_async("manual")
    if seal_id is None:
        return {"sello": None, "mensaje": "No hay eventos nuevos desde el último sello."}
    return {"sello": seal_id}


@router.get("/sellos/{seal_id}/token.tsr")
async def seal_token(seal_id: uuid.UUID, db: AsyncSession = Depends(get_db),
                     _: UserProfile = Depends(require_permission("attendance", "export"))):
    row = (await db.execute(text("SELECT tsa_token, digest, sealed_date FROM integrity_seals WHERE id = :i AND status = 'sellado'"),
                            {"i": seal_id})).mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="Sello no encontrado o aún no emitido.")
    return Response(content=bytes(row["tsa_token"]), media_type="application/timestamp-reply",
                    headers={"Content-Disposition": f'attachment; filename="sello_{row["sealed_date"]}_{row["digest"][:12]}.tsr"'})


@router.get("/historial")
async def entity_history(entity_type: str, entity_id: uuid.UUID, db: AsyncSession = Depends(get_db),
                         _: UserProfile = Depends(require_permission("attendance", "read"))):
    """Todos los eventos de la bitácora de un registro (checada, ajuste, turno, periodo, etc.)."""
    rows = (await db.execute(text(
        "SELECT seq, action, actor, recorded_at, entry_hash, canonical FROM integrity_ledger "
        "WHERE entity_type = :t AND entity_id = :i ORDER BY seq"), {"t": entity_type, "i": entity_id})).mappings().all()
    return [{"seq": r["seq"], "accion": r["action"], "actor": r["actor"], "registrado_en": fmt_ts(r["recorded_at"]),
             "hash": r["entry_hash"], "contenido": json.loads(r["canonical"])} for r in rows]


@router.get("/registro")
async def export_registry(
    desde: date,
    hasta: date,
    pin: Optional[str] = None,
    formato: str = Query("csv", pattern="^(csv|json)$"),
    db: AsyncSession = Depends(get_db),
    _: UserProfile = Depends(require_permission("attendance", "export")),
):
    """
    Registro de jornada para entregar a la autoridad: cada checada ORIGINAL con su origen, su evento
    en la bitácora (seq y hash) y los ajustes autorizados que la corrigen, más los sellos de tiempo
    que amparan el rango.
    """
    if hasta < desde or (hasta - desde).days > 400:
        raise HTTPException(status_code=400, detail="Rango inválido (máximo 400 días).")
    ini = datetime.combine(desde, time.min, tzinfo=MX)
    fin = datetime.combine(hasta + timedelta(days=1), time.min, tzinfo=MX)
    params = {"ini": ini, "fin": fin, "pin": pin}
    rows = (await db.execute(text(
        "SELECT a.id::text AS id, a.pin, a.punch_time, a.status, a.verify_mode, a.is_manual, a.manual_reason, a.operator, "
        "a.created_at, d.sn AS dispositivo, u.numero_trabajador, "
        "coalesce(nullif(concat_ws(' ', u.nombres, u.apellido_paterno, u.apellido_materno), ''), u.name) AS nombre, "
        "l.seq, l.entry_hash "
        "FROM attendance_logs a "
        "LEFT JOIN devices d ON d.id = a.device_id "
        "LEFT JOIN LATERAL (SELECT * FROM biometric_users bu WHERE bu.pin = a.pin ORDER BY bu.is_active DESC LIMIT 1) u ON true "
        "LEFT JOIN LATERAL (SELECT seq, entry_hash FROM integrity_ledger il WHERE il.entity_type = 'attendance_log' "
        "                   AND il.entity_id = a.id ORDER BY seq LIMIT 1) l ON true "
        "WHERE a.punch_time >= :ini AND a.punch_time < :fin AND (CAST(:pin AS text) IS NULL OR a.pin = :pin) "
        "ORDER BY a.pin, a.punch_time"), params)).mappings().all()
    adjs = (await db.execute(text(
        "SELECT x.id::text AS id, x.attendance_log_id::text AS log_id, x.pin, x.tipo_ajuste, x.fecha_hora_ajuste, x.sentido, "
        "x.motivo, x.status, x.fecha_aprobacion "
        "FROM attendance_adjustments x WHERE x.status = 'aprobado' AND x.fecha_hora_ajuste >= :ini AND x.fecha_hora_ajuste < :fin "
        "AND (CAST(:pin AS text) IS NULL OR x.pin = :pin) ORDER BY x.pin, x.fecha_hora_ajuste"), params)).mappings().all()
    seals = (await db.execute(text(
        "SELECT sealed_date, from_seq, to_seq, head_hash, tsa_url, tsa_gen_time, tsa_serial FROM integrity_seals "
        "WHERE status = 'sellado' ORDER BY to_seq"))).mappings().all()

    def seal_for(seq):
        if seq is None:
            return None
        return next((s for s in seals if s["to_seq"] >= seq), None)

    registros = []
    for r in rows:
        s = seal_for(r["seq"])
        local = r["punch_time"].astimezone(MX)
        registros.append({
            "pin": r["pin"], "numero_trabajador": r["numero_trabajador"], "nombre": r["nombre"],
            "fecha": local.date().isoformat(), "hora": local.strftime("%H:%M:%S"),
            "sentido": r["status"], "origen": "manual" if r["is_manual"] else "dispositivo",
            "dispositivo": r["dispositivo"], "motivo_manual": r["manual_reason"], "operador": r["operator"],
            "recibido_en": fmt_ts(r["created_at"]), "checada_id": r["id"],
            "bitacora_seq": r["seq"], "bitacora_hash": r["entry_hash"],
            "sello_fecha_tsa": fmt_ts(s["tsa_gen_time"]) if s else None, "sello_tsa": s["tsa_url"] if s else None,
        })
    ajustes = [{
        "pin": a["pin"], "tipo": a["tipo_ajuste"], "checada_original_id": a["log_id"],
        "fecha_hora": a["fecha_hora_ajuste"].astimezone(MX).isoformat(), "sentido": a["sentido"],
        "motivo": a["motivo"], "aprobado_en": fmt_ts(a["fecha_aprobacion"]), "ajuste_id": a["id"],
    } for a in adjs]

    if formato == "json":
        return {"desde": desde.isoformat(), "hasta": hasta.isoformat(), "checadas": registros, "ajustes_autorizados": ajustes,
                "sellos": [{"fecha": s["sealed_date"].isoformat(), "desde_seq": s["from_seq"], "hasta_seq": s["to_seq"],
                            "hash": s["head_hash"], "tsa": s["tsa_url"], "tsa_fecha": fmt_ts(s["tsa_gen_time"]),
                            "tsa_serie": s["tsa_serial"]} for s in seals],
                "generado_en": fmt_ts(datetime.now(timezone.utc))}

    buf = io.StringIO()
    buf.write("﻿")
    w = csv.writer(buf)
    cols = list(registros[0].keys()) if registros else ["pin", "fecha", "hora"]
    w.writerow(["REGISTRO ELECTRÓNICO DE JORNADA (LFT art. 132 fr. XXXIV)", f"{desde} a {hasta}"])
    w.writerow(cols)
    for r in registros:
        w.writerow([r.get(c) for c in cols])
    if ajustes:
        w.writerow([])
        w.writerow(["AJUSTES AUTORIZADOS (la checada original se conserva)"])
        w.writerow(list(ajustes[0].keys()))
        for a in ajustes:
            w.writerow(list(a.values()))
    return Response(content=buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="registro_jornada_{desde}_{hasta}.csv"'})
