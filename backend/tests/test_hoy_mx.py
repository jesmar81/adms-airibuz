"""El servidor corre en UTC: "hoy" debe ser el día de México, no el de UTC."""
from datetime import date, datetime, timedelta, timezone

import pytest

from app.core import hoy


def test_at_night_in_mexico_utc_is_already_tomorrow(monkeypatch):
    # 15-dic 22:30 en México = 16-dic 04:30 UTC
    utc = datetime(2026, 12, 16, 4, 30, tzinfo=timezone.utc)
    monkeypatch.setattr(hoy, "ahora_mx", lambda: utc.astimezone(hoy.MX))
    assert hoy.hoy_mx() == date(2026, 12, 15)


@pytest.mark.asyncio
async def test_future_day_is_never_calculated(monkeypatch):
    from app.workers.tasks import summary_calculator as sc

    def no_db():
        raise AssertionError("no debe abrir la base para un día que no ha llegado")
    monkeypatch.setattr(sc, "AsyncWorkerSessionLocal", no_db)
    await sc.calculate_daily_summary_async(sc.hoy_mx() + timedelta(days=1))
