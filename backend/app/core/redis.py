import json
import logging
from typing import Optional
import redis.asyncio as aioredis
from app.core.config import settings

logger = logging.getLogger(__name__)

# Pool de conexiones asíncronas para Redis
redis_pool: Optional[aioredis.ConnectionPool] = None


def get_redis_pool() -> aioredis.ConnectionPool:
    """Inicializa o retorna el pool global de conexiones a Redis."""
    global redis_pool
    if redis_pool is None:
        redis_pool = aioredis.ConnectionPool.from_url(
            settings.REDIS_URL,
            max_connections=20,
            decode_responses=True,
        )
    return redis_pool


async def get_redis_client() -> aioredis.Redis:
    """Obtiene un cliente Redis vinculado al pool global."""
    pool = get_redis_pool()
    return aioredis.Redis(connection_pool=pool)


async def publish_attendance_event(data: dict) -> None:
    """
    Publica un evento de checada en tiempo real al canal de Redis 'adms:events:attendance'
    para ser consumido por los WebSockets del frontend.
    """
    channel = "adms:events:attendance"
    payload = json.dumps({"event": "ATTENDANCE_PUNCH", "data": data})
    try:
        client = await get_redis_client()
        await client.publish(channel, payload)
        logger.debug(f"Evento publicado en Redis '{channel}': {data.get('pin')}")
    except Exception as e:
        logger.warning(f"No se pudo publicar evento en Redis canal '{channel}': {e}")


async def publish_biometric_event(event_type: str, data: dict) -> None:
    """
    Publica un evento biométrico en tiempo real al canal de Redis 'adms:events:attendance'
    (ej: FINGERPRINT_ENROLLED, USERS_SYNCED, ENROLL_COMMAND_CONFIRMED).
    """
    channel = "adms:events:attendance"
    payload = json.dumps({"event": event_type, "data": data})
    try:
        client = await get_redis_client()
        await client.publish(channel, payload)
        logger.info(f"Evento biométrico '{event_type}' publicado en Redis: {data}")
    except Exception as e:
        logger.warning(f"No se pudo publicar evento biométrico en Redis: {e}")


async def close_redis_pool() -> None:
    """Cierra el pool de conexiones a Redis al apagar la aplicación."""
    global redis_pool
    if redis_pool is not None:
        await redis_pool.disconnect()
        redis_pool = None
