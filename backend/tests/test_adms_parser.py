from datetime import datetime
import pytest
from app.api.adms.parser import (
    parse_attlog_line,
    parse_attlog,
    parse_operlog,
    parse_info_string,
    AttendanceRecord,
)

# Constantes literales tomadas directamente de PROTOCOLO_ADMS_CRUDO.md
LITERAL_ATTLOG_LINE_1 = "27\t2026-09-15 13:45:02\t0\t1\t0\t0\t0"
LITERAL_ATTLOG_LINE_2 = "27\t2026-09-15 13:42:10\t0\t1\t0\t0\t0"
LITERAL_ATTLOG_LINE_3 = "27\t2026-09-15 13:43:20\t0\t1\t0\t0\t0"

LITERAL_OPERLOG_USER = (
    "USER PIN=27\tName=JESUS MARCOS RAMIREZ VE\tPri=14\tPasswd=972175\tCard=\tGrp=1\tTZ=0001000000000000\tVerify=-1"
)

LITERAL_OPERLOG_FP = (
    "FP PIN=9\tFID=5\tSize=1928\tValid=1\tTMP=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"
)

LITERAL_INFO_STRING = "Ver 2.0.18-20151224,64,283,2976,192.168.1.211,10,-1,0,0,101"


def test_parse_attlog_single_line():
    """Valida el parseo exacto de la línea ATTLOG de checada en vivo."""
    record = parse_attlog_line(LITERAL_ATTLOG_LINE_1)
    assert record is not None
    assert record.pin == "27"
    assert record.punch_time_raw == "2026-09-15 13:45:02"
    assert record.punch_time == datetime(2026, 9, 15, 13, 45, 2)
    assert record.status == 0  # Check-in
    assert record.verify_mode == 1  # Huella
    assert record.workcode == "0"


def test_parse_attlog_batch():
    """Valida el parseo de un lote con múltiples checadas reales."""
    batch_text = f"{LITERAL_ATTLOG_LINE_1}\n{LITERAL_ATTLOG_LINE_2}\n{LITERAL_ATTLOG_LINE_3}\n"
    records = parse_attlog(batch_text)
    assert len(records) == 3
    assert records[0].punch_time == datetime(2026, 9, 15, 13, 45, 2)
    assert records[1].punch_time == datetime(2026, 9, 15, 13, 42, 10)
    assert records[2].punch_time == datetime(2026, 9, 15, 13, 43, 20)


def test_parse_attlog_empty_and_corrupt():
    """Valida robustez ante líneas vacías o corruptas."""
    assert parse_attlog_line("") is None
    assert parse_attlog_line("   \n") is None
    assert parse_attlog_line("27\tFECHA_INVALIDA\t0\t1") is None


def test_parse_operlog_user():
    """Valida el parseo de usuarios en OPERLOG respetando campos opcionales y tipos."""
    body = LITERAL_OPERLOG_USER
    users, fps = parse_operlog(body)
    assert len(users) == 1
    assert len(fps) == 0

    user = users[0]
    assert user.pin == "27"
    assert user.name == "JESUS MARCOS RAMIREZ VE"
    assert user.priv == 14  # SuperAdmin
    assert user.passwd == "972175"
    assert user.card is None
    assert user.group_no == 1
    assert user.tz_mask == "0001000000000000"
    assert user.verify == -1


def test_parse_operlog_fingerprint():
    """Valida el parseo de plantillas biométricas largas sin truncamiento."""
    body = LITERAL_OPERLOG_FP
    users, fps = parse_operlog(body)
    assert len(users) == 0
    assert len(fps) == 1

    fp = fps[0]
    assert fp.pin == "9"
    assert fp.fid == 5
    assert fp.size == 1928
    assert fp.valid == 1
    assert len(fp.tmp) > 1000
    assert fp.tmp.startswith("TOVTUzIx")


def test_parse_operlog_mixed_batch():
    """Valida el procesamiento conjunto de usuarios y huellas en una sola llamada."""
    body = f"{LITERAL_OPERLOG_USER}\n{LITERAL_OPERLOG_FP}\n"
    users, fps = parse_operlog(body)
    assert len(users) == 1
    assert len(fps) == 1
    assert users[0].pin == "27"
    assert fps[0].pin == "9"


def test_parse_info_string():
    """Valida el parseo de telemetría de hardware enviada en getrequest?INFO=..."""
    info = parse_info_string(LITERAL_INFO_STRING)
    assert info is not None
    assert info.pushver == "Ver 2.0.18-20151224"
    assert info.user_count == 64
    assert info.fp_count == 283
    assert info.txn_count == 2976
    assert info.ip_address == "192.168.1.211"


def test_parse_info_string_invalid():
    """Valida manejo de error con cadena INFO incompleta."""
    assert parse_info_string("") is None
    assert parse_info_string("Ver 2.0.18,64") is None
