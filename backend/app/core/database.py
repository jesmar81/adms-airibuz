from typing import AsyncGenerator
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy import event, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool
from app.core.config import settings


@event.listens_for(Session, "after_begin")
def _set_ledger_actor(session, transaction, connection):
    """Propaga el usuario autenticado a la bitácora de integridad (variable local de la transacción)."""
    actor = session.info.get("actor")
    if actor:
        connection.execute(text("SELECT set_config('adms.actor', :a, true)"), {"a": str(actor)[:150]})


async def bind_actor(session, actor: str) -> None:
    """Asocia el actor a la sesión: transacción en curso y siguientes."""
    session.info["actor"] = actor
    if session.in_transaction():
        await session.execute(text("SELECT set_config('adms.actor', :a, true)"), {"a": str(actor)[:150]})

# Motor asíncrono para PostgreSQL usando asyncpg
engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG,
    pool_size=20,
    max_overflow=10,
    pool_pre_ping=True,
)

# Fábrica de sesiones asíncronas para FastAPI
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)

# Motor asíncrono con NullPool para Celery Workers (evita reusar conexiones entre event loops distintos)
worker_engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG,
    poolclass=NullPool,
)

AsyncWorkerSessionLocal = async_sessionmaker(
    bind=worker_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)



async def get_async_session() -> AsyncGenerator[AsyncSession, None]:
    """Generador de sesiones asíncronas para inyección de dependencias en FastAPI."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
