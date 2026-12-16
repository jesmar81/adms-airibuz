"""Hora de los relojes: formato empaquetado de ZKTeco y escritura al despachar."""
import uuid
from datetime import datetime
from unittest.mock import patch

from app.models.command import CommandState, DeviceCommand
from app.services import clock_sync as cs


def test_packed_time_matches_published_example_and_verified_device():
    assert cs.zk_packed_time(datetime(2018, 2, 22, 14, 54, 54)) == 583080894
    # Valor que el SilkFP-100TA aceptó el 2026-12-15 y con el que sus checadas salieron bien.
    assert cs.zk_packed_time(datetime(2026, 12, 15, 17, 7, 53)) == 866394473


def test_packed_time_round_trip_on_tricky_dates():
    for t in (datetime(2026, 12, 31, 23, 59, 59), datetime(2027, 1, 1, 0, 0, 0), datetime(2028, 2, 29, 12, 0, 1),
              datetime(2030, 3, 1, 6, 30, 0), datetime(2099, 12, 31, 23, 59, 59)):
        assert cs.zk_unpack_time(cs.zk_packed_time(t)) == t


def test_unix_epoch_would_set_a_wrong_year():
    # El botón anterior mandaba segundos Unix: el reloj lo leería como el año 2055 aprox.
    assert cs.zk_unpack_time(int(datetime(2026, 12, 15).timestamp())).year >= 2050


def test_time_is_written_when_dispatched_not_when_queued():
    cmd = DeviceCommand(id=uuid.uuid4(), device_id=uuid.uuid4(), cmd_text=cs.TIME_SYNC_PREFIX, state=CommandState.PENDING)
    fixed = datetime(2027, 1, 4, 8, 0, 5)
    with patch.object(cs, "device_local_now", return_value=fixed):
        cs.fill_time_sync(cmd, "America/Mexico_City")
    assert cmd.cmd_text == f"SET OPTIONS DateTime={cs.zk_packed_time(fixed)}"
    assert cs.is_time_sync(cmd.cmd_text) and not cs.is_time_sync("ENROLL_FP PIN=1")
