"""
Registro electrónico de jornada (LFT art. 132 fr. XXXIV): estado y verificación de la bitácora de
integridad, sellos de tiempo RFC 3161 y exportación del registro para la autoridad laboral.
"""
import hashlib
import json
import uuid
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_permission
from app.schemas.auth import UserProfile
from app.services import stps_registry
from app.services.integrity import fmt_ts, verify_ledger, verify_seals

router = APIRouter(prefix="/integridad", tags=["Registro electrónico de jornada — Integridad"])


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
    formato: str = Query("pdf", pattern="^(csv|json|pdf)$"),
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(require_permission("attendance", "export")),
):
    """
    Registro de jornada para entregar a la autoridad (PDF, CSV o JSON, con los mismos datos): patrón,
    trabajador (CURP y puesto), jornada diaria, cada checada ORIGINAL con su evento en la bitácora y su
    sello de tiempo, y los ajustes autorizados. Cada exportación queda en la bitácora con el SHA-256 del
    documento entregado, para poder verificarlo después.
    """
    if hasta < desde or (hasta - desde).days > 400:
        raise HTTPException(status_code=400, detail="Rango inválido (máximo 400 días).")
    quien = current_user.full_name or current_user.username
    datos = await stps_registry.build_registry(db, desde, hasta, pin)
    dh = stps_registry.datos_hash(datos)
    if formato == "json":
        body, media = stps_registry.to_json(datos, dh, quien).encode("utf-8"), "application/json"
    elif formato == "csv":
        body, media = stps_registry.to_csv(datos, dh, quien).encode("utf-8"), "text/csv; charset=utf-8"
    else:
        body, media = stps_registry.to_pdf(datos, dh, quien), "application/pdf"
    doc_hash = hashlib.sha256(body).hexdigest()
    await db.execute(text(
        "INSERT INTO registry_exports (desde, hasta, pin, formato, documento_sha256, datos_sha256, generado_por) "
        "VALUES (:d, :h, :p, :f, :doc, :dat, :q)"),
        {"d": desde, "h": hasta, "p": pin, "f": formato, "doc": doc_hash, "dat": dh, "q": quien})
    await db.commit()
    nombre = f"registro_jornada_{desde}_{hasta}{'_' + pin if pin else ''}.{formato}"
    return Response(content=body, media_type=media, headers={
        "Content-Disposition": f'attachment; filename="{nombre}"',
        "X-Documento-SHA256": doc_hash, "X-Datos-SHA256": dh,
        "Access-Control-Expose-Headers": "X-Documento-SHA256, X-Datos-SHA256, Content-Disposition",
    })


@router.get("/registro/verificar")
async def verify_export(sha256: str = Query(..., min_length=64, max_length=64, pattern="^[0-9a-fA-F]{64}$"),
                        db: AsyncSession = Depends(get_db),
                        _: UserProfile = Depends(require_permission("attendance", "read"))):
    """¿Este documento (o estos datos) salió del sistema? Busca el SHA-256 en las exportaciones registradas."""
    h = sha256.lower()
    rows = (await db.execute(text(
        "SELECT e.id::text AS id, e.desde, e.hasta, e.pin, e.formato, e.documento_sha256, e.datos_sha256, e.generado_por, "
        "e.created_at, l.seq, l.entry_hash FROM registry_exports e "
        "LEFT JOIN LATERAL (SELECT seq, entry_hash FROM integrity_ledger il WHERE il.entity_type = 'registry_exports' "
        "                   AND il.entity_id = e.id ORDER BY seq LIMIT 1) l ON true "
        "WHERE e.documento_sha256 = :h OR e.datos_sha256 = :h ORDER BY e.created_at"), {"h": h})).mappings().all()
    return {"encontrado": bool(rows), "exportaciones": [{
        "id": r["id"], "desde": r["desde"].isoformat(), "hasta": r["hasta"].isoformat(), "pin": r["pin"],
        "formato": r["formato"], "coincide": "documento" if r["documento_sha256"] == h else "datos",
        "generado_por": r["generado_por"], "generado_en": fmt_ts(r["created_at"]),
        "bitacora_seq": r["seq"], "bitacora_hash": r["entry_hash"]} for r in rows]}
