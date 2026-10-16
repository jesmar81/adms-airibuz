import logging
from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional, Tuple

logger = logging.getLogger(__name__)


@dataclass
class AttendanceRecord:
    pin: str
    punch_time_raw: str
    punch_time: datetime
    status: int
    verify_mode: int
    workcode: Optional[str]
    raw_line: str


@dataclass
class UserRecord:
    pin: str
    name: Optional[str]
    priv: int
    passwd: Optional[str]
    card: Optional[str]
    group_no: int
    tz_mask: str
    verify: int
    raw_line: str


@dataclass
class FingerprintRecord:
    pin: str
    fid: int
    size: int
    valid: int
    tmp: str
    raw_line: str


@dataclass
class DeviceInfoRecord:
    pushver: str
    user_count: int
    fp_count: int
    txn_count: int
    ip_address: str
    raw_info: str


def parse_attlog_line(line: str) -> Optional[AttendanceRecord]:
    """
    Parsea una línea individual de ATTLOG delimitada por tabuladores (\t).
    Formato estándar ZKTeco SilkFP-100TA:
    PIN\tYYYY-MM-DD HH:MM:SS\tstatus\tverify_mode\tworkcode\treserved1\treserved2
    Ejemplo literal de PROTOCOLO_ADMS_CRUDO.md:
    27\t2026-09-15 13:45:02\t0\t1\t0\t0\t0
    """
    clean_line = line.strip("\r\n")
    if not clean_line or clean_line.isspace():
        return None

    parts = clean_line.split("\t")
    if len(parts) < 2:
        logger.warning(f"Línea de ATTLOG descartada por campos insuficientes ({len(parts)}): {clean_line}")
        return None

    pin = parts[0].strip()
    punch_time_str = parts[1].strip()

    try:
        punch_dt = datetime.strptime(punch_time_str, "%Y-%m-%d %H:%M:%S")
    except ValueError as e:
        logger.warning(f"Formato de fecha inválido en ATTLOG '{punch_time_str}': {e}")
        return None

    status = 0
    if len(parts) > 2 and parts[2].strip().isdigit():
        status = int(parts[2].strip())

    verify_mode = 1
    if len(parts) > 3 and parts[3].strip().isdigit():
        verify_mode = int(parts[3].strip())

    workcode = None
    if len(parts) > 4:
        wc = parts[4].strip()
        if wc:
            workcode = wc

    return AttendanceRecord(
        pin=pin,
        punch_time_raw=punch_time_str,
        punch_time=punch_dt,
        status=status,
        verify_mode=verify_mode,
        workcode=workcode,
        raw_line=clean_line,
    )


def parse_attlog(body: str) -> List[AttendanceRecord]:
    """
    Parsea un lote de checadas ATTLOG transmitido en el body del request HTTP POST.
    Soporta registros individuales y descargas masivas de backlog de cientos de registros.
    """
    records: List[AttendanceRecord] = []
    if not body:
        return records

    for line in body.splitlines():
        record = parse_attlog_line(line)
        if record is not None:
            records.append(record)

    return records


def parse_operlog(body: str) -> Tuple[List[UserRecord], List[FingerprintRecord]]:
    """
    Parsea el contenido de OPERLOG que contiene líneas USER y FP mezcladas.
    Ejemplos literales de PROTOCOLO_ADMS_CRUDO.md:
    USER PIN=27\tName=JESUS MARCOS RAMIREZ VE\tPri=14\tPasswd=972175\tCard=\tGrp=1\tTZ=0001000000000000\tVerify=-1
    FP PIN=9\tFID=5\tSize=1928\tValid=1\tTMP=TOVTUzIxAAAFpqkECAUHCc7QAAApp5E...
    """
    users: List[UserRecord] = []
    fingerprints: List[FingerprintRecord] = []

    if not body:
        return users, fingerprints

    for raw_line in body.splitlines():
        line = raw_line.strip("\r\n")
        if not line:
            continue

        if line.startswith("USER "):
            payload = line[5:].strip()
            kv_pairs = {}
            for item in payload.split("\t"):
                if "=" in item:
                    k, v = item.split("=", 1)
                    kv_pairs[k.strip()] = v.strip()

            pin = kv_pairs.get("PIN", "")
            if not pin:
                continue

            name = kv_pairs.get("Name")
            if name == "":
                name = None

            try:
                priv = int(kv_pairs.get("Pri", 0))
            except ValueError:
                priv = 0

            passwd = kv_pairs.get("Passwd") or None
            card = kv_pairs.get("Card") or None

            try:
                grp = int(kv_pairs.get("Grp", 1))
            except ValueError:
                grp = 1

            tz_mask = kv_pairs.get("TZ", "0001000000000000")

            try:
                verify = int(kv_pairs.get("Verify", -1))
            except ValueError:
                verify = -1

            users.append(
                UserRecord(
                    pin=pin,
                    name=name,
                    priv=priv,
                    passwd=passwd,
                    card=card,
                    group_no=grp,
                    tz_mask=tz_mask,
                    verify=verify,
                    raw_line=line,
                )
            )

        elif line.startswith("FP "):
            payload = line[3:].strip()
            kv_pairs = {}
            for item in payload.split("\t"):
                if "=" in item:
                    k, v = item.split("=", 1)
                    kv_pairs[k.strip()] = v.strip()

            pin = kv_pairs.get("PIN", "")
            if not pin:
                continue

            try:
                fid = int(kv_pairs.get("FID", 0))
            except ValueError:
                fid = 0

            try:
                size = int(kv_pairs.get("Size", 0))
            except ValueError:
                size = 0

            try:
                valid = int(kv_pairs.get("Valid", 1))
            except ValueError:
                valid = 1

            tmp = kv_pairs.get("TMP", "")

            fingerprints.append(
                FingerprintRecord(
                    pin=pin,
                    fid=fid,
                    size=size,
                    valid=valid,
                    tmp=tmp,
                    raw_line=line,
                )
            )

    return users, fingerprints


def parse_info_string(info_str: str) -> Optional[DeviceInfoRecord]:
    """
    Parsea la cadena de telemetría de hardware enviada en GET /iclock/getrequest?INFO=...
    Ejemplo literal de PROTOCOLO_ADMS_CRUDO.md:
    Ver 2.0.18-20151224,64,283,2976,192.168.1.211,10,-1,0,0,101
    Campos: [pushver, user_count, fp_count, txn_count, ip_address, ...]
    """
    if not info_str:
        return None

    parts = [p.strip() for p in info_str.split(",")]
    if len(parts) < 5:
        logger.warning(f"Cadena INFO con menos de 5 campos: '{info_str}'")
        return None

    pushver = parts[0]

    try:
        user_count = int(parts[1])
    except ValueError:
        user_count = 0

    try:
        fp_count = int(parts[2])
    except ValueError:
        fp_count = 0

    try:
        txn_count = int(parts[3])
    except ValueError:
        txn_count = 0

    ip_address = parts[4]

    return DeviceInfoRecord(
        pushver=pushver,
        user_count=user_count,
        fp_count=fp_count,
        txn_count=txn_count,
        ip_address=ip_address,
        raw_info=info_str,
    )
