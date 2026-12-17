"""Avisos operativos visibles en todas las pantallas."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.models.system_alert import SystemAlert
from app.schemas.auth import UserProfile
from app.services import alerts

router = APIRouter(prefix="/alertas", tags=["Avisos"])


@router.get("")
async def list_alerts(db: AsyncSession = Depends(get_db), current_user: UserProfile = Depends(get_current_user)):
    """Abiertas y las cerradas en las últimas 24 horas."""
    desde = datetime.now(timezone.utc) - timedelta(hours=24)
    rows = (await db.execute(select(SystemAlert).where(
        SystemAlert.cerrada_at.is_(None) | (SystemAlert.cerrada_at >= desde)
    ).order_by(SystemAlert.cerrada_at.is_not(None), SystemAlert.abierta_at.desc()).limit(50))).scalars().all()
    return {"correo_configurado": alerts.correo_configurado(), "alertas": [alerts.out(a) for a in rows]}


@router.post("/probar-correo")
async def test_email(current_user: UserProfile = Depends(get_current_user)):
    if current_user.role not in ("admin", "superadmin") and not getattr(current_user, "is_superadmin", False):
        raise HTTPException(status_code=403, detail="Solo un administrador.")
    if not alerts.correo_configurado():
        raise HTTPException(status_code=409, detail="Falta configurar SMTP_HOST, SMTP_FROM y ALERTAS_EMAIL en el .env.")
    try:
        alerts.enviar_correo("[ADMS] Correo de prueba", "Los avisos del reloj checador llegarán a este correo.")
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"No se pudo enviar: {e}")
    return {"ok": True}
