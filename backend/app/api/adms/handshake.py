from datetime import datetime, timezone
from email.utils import format_datetime
from fastapi import Response


def format_rfc1123_date(dt: datetime = None) -> str:
    """Genera una cadena de fecha conforme a RFC 1123 en horario GMT/UTC."""
    if dt is None:
        dt = datetime.now(timezone.utc)
    return format_datetime(dt, usegmt=True)


def generate_handshake_body(sn: str, timezone_offset: str = "-06:00") -> str:
    """
    Construye las directivas de configuración ADMS requeridas para el terminal ZKTeco SilkFP-100TA.
    Fuerza la zona horaria (ej. -06:00) para corregir el desfase nativo de fábrica (+8 Beijing).
    """
    lines = [
        f"GET OPTION FROM: {sn}",
        "Stamp=9999",
        "OpStamp=9999",
        "ErrorDelay=30",
        "Delay=10",
        "TransTimes=00:00;14:05",
        "TransInterval=1",
        "TransFlag=TransData AttLog OpLog AttPhoto EnrollUser EnrollFP ChgUser ChgFP",
        f"TimeZone={timezone_offset}",
        "SyncTime=1",
        "Realtime=1",
        "Encrypt=0",
        "",  # Línea final en blanco
    ]
    return "\n".join(lines)


def build_handshake_response(sn: str, timezone_offset: str = "-06:00") -> Response:
    """
    Genera la respuesta HTTP completa para GET /iclock/cdata?options=all.
    Incluye encabezado HTTP 'Date' en formato RFC 1123 (GMT) y Content-Type 'text/plain'.
    """
    body = generate_handshake_body(sn, timezone_offset)
    date_header = format_rfc1123_date()

    headers = {
        "Content-Type": "text/plain; charset=utf-8",
        "Date": date_header,
        "Connection": "close",
        "Pragma": "no-cache",
        "Cache-Control": "no-cache",
    }

    return Response(
        content=body,
        status_code=200,
        headers=headers,
        media_type="text/plain",
    )
