"""Enrolamiento: alta en otro reloj copiando la ficha, órdenes colgadas y etapas en vivo."""
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest

from app.models.command import CommandState, DeviceCommand
from app.models.device import Device, DeviceStatus
from app.models.user import BiometricUser
from app.services import enrollment as en

NOW = datetime.now(timezone.utc)
RELOJ_A, RELOJ_B = uuid.uuid4(), uuid.uuid4()


class Session:
    """Responde por tabla consultada; registra lo agregado."""

    def __init__(self, users=(), commands=(), device=None, fingerprint=None, log=None):
        self.users, self.commands, self.device = list(users), list(commands), device
        self.fingerprint, self.log, self.added = fingerprint, log, []

    async def execute(self, stmt):
        s, m = str(stmt), MagicMock()
        m.scalars.return_value.all.return_value = []
        m.scalar_one_or_none.return_value = None
        if "FROM biometric_users" in s and "fingerprints" not in s.split("FROM")[1][:30]:
            m.scalars.return_value.all.return_value = self.users
        if "FROM device_commands" in s:
            m.scalars.return_value.all.return_value = self.commands
        if "FROM fingerprints" in s:
            m.scalar_one_or_none.return_value = self.fingerprint
        if "FROM attendance_logs" in s:
            m.scalar_one_or_none.return_value = self.log
        return m

    async def get(self, model, _id):
        return self.device

    def add(self, obj):
        self.added.append(obj)

    async def flush(self):
        pass


def persona(device_id, **kw):
    base = dict(id=uuid.uuid4(), device_id=device_id, pin="10", is_active=True, priv=0, group_no=1,
                tz_mask="0001000000000000")
    base.update(kw)
    return BiometricUser(**base)


@pytest.mark.asyncio
async def test_enrolling_on_another_clock_copies_the_person():
    origen = persona(RELOJ_A, nombres="IRIDIANA", apellido_paterno="VELAZQUEZ", nombre_reloj="IRIDIANA VELAZQUEZ",
                     numero_trabajador="HR-10", rfc="VEFI800101XXX")
    db = Session(users=[origen])
    nuevo, creado = await en.ensure_user_on_device(db, "10", RELOJ_B)
    assert creado and nuevo.device_id == RELOJ_B and nuevo.id != origen.id
    assert (nuevo.nombres, nuevo.nombre_reloj, nuevo.numero_trabajador, nuevo.rfc) == ("IRIDIANA", "IRIDIANA VELAZQUEZ", "HR-10", "VEFI800101XXX")
    assert "Name=IRIDIANA VELAZQUEZ" in en.userinfo_command(nuevo)


@pytest.mark.asyncio
async def test_blank_record_left_by_clock_upload_is_completed():
    origen = persona(RELOJ_A, nombres="IRIDIANA", nombre_reloj="IRIDIANA VELAZQUEZ", name="IRIDIANA VELAZQUEZ",
                     numero_trabajador="HR-10")
    vacio = persona(RELOJ_B, name="Usuario 10")
    _, creado = await en.ensure_user_on_device(Session(users=[origen, vacio]), "10", RELOJ_B)
    assert not creado
    assert (vacio.nombres, vacio.nombre_reloj, vacio.name, vacio.numero_trabajador) == (
        "IRIDIANA", "IRIDIANA VELAZQUEZ", "IRIDIANA VELAZQUEZ", "HR-10")
    assert vacio.device_id == RELOJ_B


def cmd(state, created_ago, sent_ago=None, code=None, fid=6):
    return DeviceCommand(id=uuid.uuid4(), device_id=RELOJ_B, cmd_text=f"ENROLL_FP PIN=10\tFID={fid}\tRETRY=3\tOVERWRITE=1",
                         state=state, return_code=code, created_at=NOW - created_ago,
                         sent_at=(NOW - sent_ago) if sent_ago is not None else None)


@pytest.mark.asyncio
async def test_only_live_orders_block_and_stale_ones_are_cancelled():
    viva = cmd(CommandState.SENT, timedelta(seconds=40), sent_ago=timedelta(seconds=30))
    colgada = cmd(CommandState.SENT, timedelta(minutes=10), sent_ago=timedelta(minutes=9))
    assert await en.active_enroll_on_device(Session(commands=[viva, colgada]), RELOJ_B) is viva
    assert colgada.state == CommandState.FAILED

    sola_colgada = cmd(CommandState.PENDING, timedelta(minutes=5))
    assert await en.active_enroll_on_device(Session(commands=[sola_colgada]), RELOJ_B) is None
    assert sola_colgada.state == CommandState.FAILED


def reloj():
    return Device(id=RELOJ_B, sn="X", alias="Reloj B", status=DeviceStatus.ONLINE)


@pytest.mark.asyncio
async def test_live_stages():
    from app.models.fingerprint import Fingerprint
    from app.models.attendance import AttendanceLog

    st = await en.enroll_status(Session(device=reloj()), cmd(CommandState.PENDING, timedelta(seconds=5)))
    assert st["etapa"] == "en_cola" and st["fid"] == 6 and st["reloj_en_linea"]

    st = await en.enroll_status(Session(device=reloj()), cmd(CommandState.SENT, timedelta(seconds=30), sent_ago=timedelta(seconds=10)))
    assert st["etapa"] == "en_reloj"

    st = await en.enroll_status(Session(device=reloj()), cmd(CommandState.SENT, timedelta(minutes=4), sent_ago=timedelta(minutes=3)))
    assert st["etapa"] == "sin_respuesta"

    rech = await en.enroll_status(Session(device=reloj(), fingerprint=MagicMock()), cmd(CommandState.FAILED, timedelta(minutes=1), code=6))
    assert rech["etapa"] == "rechazada" and "código 6" in rech["mensaje"] and rech["plantilla"] is None

    fp = Fingerprint(fid=6, size=2156, valid=0, template_encrypted="x", updated_at=NOW)
    ok = await en.enroll_status(Session(device=reloj(), fingerprint=fp), cmd(CommandState.CONFIRMED, timedelta(minutes=1), code=0))
    assert ok["etapa"] == "aceptada" and ok["plantilla"]["tamano_bytes"] == 2156

    log = AttendanceLog(pin="10", punch_time=NOW, verify_mode=1, raw_line="", created_at=NOW)
    ver = await en.enroll_status(Session(device=reloj(), fingerprint=fp, log=log), cmd(CommandState.CONFIRMED, timedelta(minutes=1), code=0))
    assert ver["etapa"] == "verificada"
