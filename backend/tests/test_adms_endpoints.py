from unittest.mock import AsyncMock, MagicMock
import pytest
from fastapi.testclient import TestClient
from app.core.database import get_async_session
from app.main import app
from app.models.device import Device, DeviceStatus

TEST_SN = "OMX6090086080100049"


@pytest.fixture
def mock_db_session():
    """Mock de sesión AsyncSession para pruebas de endpoints ADMS sin base de datos real."""
    session = AsyncMock()

    # Configurar mock device
    mock_device = Device(
        sn=TEST_SN,
        status=DeviceStatus.ONLINE,
        authorization_status="authorized",
        timezone="America/Mexico_City",
    )

    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_device
    mock_result.scalars.return_value.all.return_value = []
    session.execute.return_value = mock_result
    session.commit = AsyncMock()

    return session


def test_health_check(client: TestClient):
    """Valida el endpoint de salud del sistema."""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_cdata_handshake_endpoint(client: TestClient, mock_db_session):
    """Valida GET /iclock/cdata?SN=...&options=all (Handshake)."""
    app.dependency_overrides[get_async_session] = lambda: mock_db_session

    try:
        url = f"/iclock/cdata?SN={TEST_SN}&options=all&pushver=2.2.14&language=97"
        response = client.get(url)

        assert response.status_code == 200
        assert "text/plain" in response.headers["content-type"]
        assert f"GET OPTION FROM: {TEST_SN}" in response.text
        assert "TimeZone=-06:00" in response.text
        assert "Stamp=9999" in response.text
    finally:
        app.dependency_overrides.clear()


def test_cdata_attlog_post_endpoint(client: TestClient, mock_db_session):
    """Valida POST /iclock/cdata con table=ATTLOG."""
    app.dependency_overrides[get_async_session] = lambda: mock_db_session

    try:
        body = "27\t2026-09-15 13:45:02\t0\t1\t0\t0\t0\n"
        url = f"/iclock/cdata?SN={TEST_SN}&table=ATTLOG&Stamp=9999"
        response = client.post(url, content=body.encode("utf-8"))

        assert response.status_code == 200
        assert response.text.strip() == "OK"
    finally:
        app.dependency_overrides.clear()


def test_cdata_operlog_post_endpoint(client: TestClient, mock_db_session):
    """Valida POST /iclock/cdata con table=OPERLOG."""
    app.dependency_overrides[get_async_session] = lambda: mock_db_session

    try:
        body = (
            "USER PIN=27\tName=JESUS MARCOS RAMIREZ VE\tPri=14\tPasswd=972175\tCard=\tGrp=1\tTZ=0001000000000000\tVerify=-1\n"
        )
        url = f"/iclock/cdata?SN={TEST_SN}&table=OPERLOG&OpStamp=9999"
        response = client.post(url, content=body.encode("utf-8"))

        assert response.status_code == 200
        assert response.text.strip() == "OK"
    finally:
        app.dependency_overrides.clear()


def test_getrequest_idle_endpoint(client: TestClient, mock_db_session):
    """Valida GET /iclock/getrequest?SN=... cuando no hay comandos pendientes (devuelve OK)."""
    # En el mock, mock_result.scalar_one_or_none devolverá None para la consulta de comando
    mock_res_device = MagicMock()
    mock_res_device.scalar_one_or_none.return_value = Device(sn=TEST_SN, status=DeviceStatus.ONLINE, authorization_status="authorized")

    mock_res_empty = MagicMock()
    mock_res_empty.scalar_one_or_none.return_value = None

    mock_res_synced = MagicMock()  # ya hubo sincronización de hora en las últimas 24 h
    mock_res_synced.first.return_value = ("id",)

    mock_db_session.execute.side_effect = [mock_res_device, mock_res_synced, mock_res_empty]
    app.dependency_overrides[get_async_session] = lambda: mock_db_session

    try:
        url = f"/iclock/getrequest?SN={TEST_SN}"
        response = client.get(url)

        assert response.status_code == 200
        assert response.text.strip() == "OK"
    finally:
        app.dependency_overrides.clear()


def test_devicecmd_post_endpoint(client: TestClient, mock_db_session):
    """Valida POST /iclock/devicecmd?SN=... confirmando un comando ejecutado."""
    app.dependency_overrides[get_async_session] = lambda: mock_db_session

    try:
        body = "ID=108&Return=0&CMD=DATA"
        url = f"/iclock/devicecmd?SN={TEST_SN}"
        response = client.post(url, content=body.encode("utf-8"))

        assert response.status_code == 200
        assert response.text.strip() == "OK"
    finally:
        app.dependency_overrides.clear()


def test_quarantine_device_handshake_rejected(client: TestClient, mock_db_session):
    """Valida que un reloj checador en cuarentena (pending) sea rechazado con 403."""
    mock_pending_dev = Device(sn="NEW-CLOCK-001", status=DeviceStatus.OFFLINE, authorization_status="pending")
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_pending_dev
    mock_db_session.execute.return_value = mock_result
    app.dependency_overrides[get_async_session] = lambda: mock_db_session

    try:
        url = "/iclock/cdata?SN=NEW-CLOCK-001&options=all"
        response = client.get(url)
        assert response.status_code == 403
        assert "CUARENTENA" in response.text
    finally:
        app.dependency_overrides.clear()


def test_blacklisted_device_connection_aborted(client: TestClient, mock_db_session):
    """Valida que un reloj en lista negra (blocked) sea rechazado de inmediato con 403."""
    mock_blocked_dev = Device(
        sn="HACKER-CLOCK-666",
        status=DeviceStatus.OFFLINE,
        authorization_status="blocked",
        blocked_reason="Dispositivo falsificado detectado",
    )
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_blocked_dev
    mock_db_session.execute.return_value = mock_result
    app.dependency_overrides[get_async_session] = lambda: mock_db_session

    try:
        url = "/iclock/cdata?SN=HACKER-CLOCK-666&options=all"
        response = client.get(url)
        assert response.status_code == 403
        assert "LISTA NEGRA" in response.json()["detail"]
    finally:
        app.dependency_overrides.clear()
