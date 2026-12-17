import asyncio
import json
import logging
from typing import Optional
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from app.core.redis import get_redis_client
from app.core.security import decode_access_token

logger = logging.getLogger(__name__)

router = APIRouter(tags=["WebSockets"])


async def _sesion_valida(payload: dict) -> bool:
    """Mismas reglas que get_current_user: cuenta activa y doble verificación cumplida."""
    from sqlalchemy import select

    from app.core.database import AsyncSessionLocal
    from app.models.user_profile import UserProfileModel
    from app.services import mfa

    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(UserProfileModel).where(UserProfileModel.username == payload["sub"]))).scalar_one_or_none()
    if not user or not user.is_active:
        return False
    if user.mfa_activo and not payload.get("mfa"):
        return False
    return not mfa.pendiente_configurar(user)


@router.websocket("/ws/attendances")
@router.websocket("/api/v1/ws/attendances")
async def websocket_attendance_endpoint(
    websocket: WebSocket,
    token: Optional[str] = Query(None),
):
    """
    Canal WebSocket para difusión en tiempo real de checadas de asistencia.
    Se suscribe al canal Redis 'adms:events:attendance' y retransmite a la UI de React 19.
    """
    await websocket.accept()

    # Las checadas en vivo (nombres, PIN y horas) solo se envían a una sesión válida y vigente.
    payload = decode_access_token(token) if token else None
    if not payload or not payload.get("sub") or not await _sesion_valida(payload):
        logger.warning("Conexión WebSocket rechazada: sin sesión válida.")
        await websocket.close(code=1008)
        return

    redis_client = None
    pubsub = None
    try:
        redis_client = await get_redis_client()
        pubsub = redis_client.pubsub()
        await pubsub.subscribe("adms:events:attendance")
        logger.info("Cliente WebSocket conectado y suscrito a adms:events:attendance.")

        # Bucle de escucha de mensajes Redis
        while True:
            # Comprobar mensajes de Redis sin bloquear indefinidamente
            message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if message and message.get("type") == "message":
                data_raw = message.get("data")
                if isinstance(data_raw, str):
                    await websocket.send_text(data_raw)
                elif isinstance(data_raw, bytes):
                    await websocket.send_text(data_raw.decode("utf-8"))

            await asyncio.sleep(0.05)

    except WebSocketDisconnect:
        logger.info("Cliente WebSocket desconectado normalmente.")
    except Exception as e:
        logger.error(f"Error en transmisión WebSocket: {e}")
    finally:
        if pubsub is not None:
            try:
                await pubsub.unsubscribe("adms:events:attendance")
                await pubsub.close()
            except Exception:
                pass
