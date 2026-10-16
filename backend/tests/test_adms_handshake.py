from app.api.adms.handshake import (
    build_handshake_response,
    generate_handshake_body,
    format_rfc1123_date,
)

SAMPLE_SN = "OMX6090086080100049"


def test_handshake_body_directives():
    """Valida que el cuerpo del handshake contenga las directivas requeridas por el SilkFP-100TA."""
    body = generate_handshake_body(SAMPLE_SN, timezone_offset="-06:00")
    assert f"GET OPTION FROM: {SAMPLE_SN}" in body
    assert "Stamp=9999" in body
    assert "OpStamp=9999" in body
    assert "ErrorDelay=30" in body
    assert "Delay=10" in body
    assert "TransTimes=00:00;14:05" in body
    assert "TransInterval=1" in body
    assert "TransFlag=TransData AttLog OpLog AttPhoto EnrollUser EnrollFP ChgUser ChgFP" in body
    assert "TimeZone=-06:00" in body
    assert "SyncTime=1" in body
    assert "Realtime=1" in body
    assert "Encrypt=0" in body


def test_handshake_response_headers():
    """Valida encabezados HTTP obligatorios (Date RFC 1123, Content-Type, Connection close)."""
    response = build_handshake_response(SAMPLE_SN)
    assert response.status_code == 200
    assert "text/plain" in response.headers["Content-Type"]
    assert "Date" in response.headers
    assert response.headers["Connection"] == "close"

    # Validar formato RFC 1123 en el header Date (e.g., 'GMT')
    date_val = response.headers["Date"]
    assert "GMT" in date_val or "UTC" in date_val
