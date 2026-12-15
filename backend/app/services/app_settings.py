"""Lectura/escritura de parámetros de empresa guardados en `app_settings`."""
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.app_setting import AppSetting

DEFAULTS = {
    # Día en que inicia la semana de nómina y de cómputo de tiempo extra (1=lunes .. 7=domingo)
    "payroll_week_start": 1,
}


async def get_setting(db: AsyncSession, key: str, default: Optional[Any] = None) -> Any:
    res = await db.execute(select(AppSetting).where(AppSetting.key == key))
    row = res.scalar_one_or_none()
    if row is None:
        return DEFAULTS.get(key, default) if default is None else default
    return row.value


async def set_setting(db: AsyncSession, key: str, value: Any, updated_by: Optional[str]) -> None:
    stmt = insert(AppSetting).values(key=key, value=value, updated_by=updated_by)
    stmt = stmt.on_conflict_do_update(index_elements=["key"], set_={"value": value, "updated_by": updated_by})
    await db.execute(stmt)


async def get_week_start(db: AsyncSession) -> int:
    try:
        v = int(await get_setting(db, "payroll_week_start"))
    except (TypeError, ValueError):
        v = 1
    return v if 1 <= v <= 7 else 1
