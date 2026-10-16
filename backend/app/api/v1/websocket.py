import asyncio
import json
import logging
from typing import Optional
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from app.core.redis import get_redis_client
from app.core.security import decode_access_token

logger = logging.getLogger(__name__)

router = APIRouter(tags=["WebSockets"])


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

    # Opcional: validación de token si se proporciona (permite firmas válidas aun si expiró)
    if token:
        payload = decode_access_token(token, verify_exp=False)
        if not payload:
            logger.warning("Conexión WebSocket rechazada por token con firma inválida.")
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
