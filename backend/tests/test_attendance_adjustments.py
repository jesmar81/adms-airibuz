import uuid
from datetime import datetime, timezone
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient

from app.api.deps import get_db, get_current_user
from app.models.adjustment import AttendanceAdjustment, AdjustmentStatus
from app.models.user import BiometricUser
from app.schemas.auth import UserProfile


@pytest.fixture
def supervisor_user():
    return UserProfile(
        id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
        username="supervisor@empresa.com",
        full_name="Supervisor de Planta",
        role="supervisor",
    )


@pytest.fixture
def admin_user():
    return UserProfile(
        id=uuid.UUID("22222222-2222-2222-2222-222222222222"),
        username="admin@empresa.com",
        full_name="Admin General",
        role="admin",
    )


@patch("app.services.period_lock.locked_period_for", new_callable=AsyncMock, return_value=None)
def test_create_adjustment_request_as_supervisor(_mock_lock, client: TestClient, supervisor_user):
    from app.main import app

    mock_db = AsyncMock()
    mock_db.execute.return_value.scalar_one_or_none.return_value = None  # user_profile doesn't exist, will create
    mock_db.commit = AsyncMock()
    mock_db.refresh = AsyncMock()

    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: supervisor_user

    try:
        payload = {
            "tipo_ajuste": "agregar",
            "pin": "1001",
            "fecha_hora_ajuste": "2026-10-15T08:00:00Z",
            "sentido": 0,
            "motivo": "Olvido checar entrada por atencion a proveedor urgente",
        }
        res = client.post("/api/v1/attendance-adjustments", json=payload)
        assert res.status_code == 201, res.text
        data = res.json()
        assert data["tipo_ajuste"] == "agregar"
        assert data["status"] == "pendiente"
        assert data["pin"] == "1001"
        assert data["solicitado_por_user_id"] == str(supervisor_user.id)
    finally:
        app.dependency_overrides.clear()


def test_approve_adjustment_prevents_self_approval(client: TestClient, admin_user):
    from app.main import app

    mock_adjustment = AttendanceAdjustment(
        id=uuid.uuid4(),
        tipo_ajuste="agregar",
        pin="1001",
        fecha_hora_ajuste=datetime(2026, 10, 15, 8, 0, tzinfo=timezone.utc),
        sentido=0,
        motivo="Olvido de checada justificado",
        status="pendiente",
        solicitado_por_user_id=admin_user.id,  # El mismo admin lo solicitó
        fecha_solicitud=datetime.now(timezone.utc),
    )

    mock_db = AsyncMock()
    mock_res = MagicMock()
    mock_res.scalar_one_or_none.return_value = mock_adjustment
    mock_db.execute.return_value = mock_res

    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: admin_user

    try:
        res = client.post(f"/api/v1/attendance-adjustments/{mock_adjustment.id}/approve")
        assert res.status_code == 403
        assert "segregación de funciones" in res.json()["detail"]
    finally:
        app.dependency_overrides.clear()


@patch("app.services.period_lock.locked_period_for", new_callable=AsyncMock, return_value=None)
@patch("app.workers.tasks.summary_calculator.calculate_daily_summary_async", new_callable=AsyncMock)
def test_approve_adjustment_by_different_admin(mock_calc, _mock_lock, client: TestClient, admin_user, supervisor_user):
    from app.main import app

    mock_adjustment = AttendanceAdjustment(
        id=uuid.uuid4(),
        tipo_ajuste="agregar",
        pin="1001",
        fecha_hora_ajuste=datetime(2026, 10, 15, 8, 0, tzinfo=timezone.utc),
        sentido=0,
        motivo="Olvido de checada justificado",
        status="pendiente",
        solicitado_por_user_id=supervisor_user.id,  # Solicitado por supervisor
        fecha_solicitud=datetime.now(timezone.utc),
    )

    mock_db = AsyncMock()
    mock_res = MagicMock()
    mock_res.scalar_one_or_none.side_effect = [mock_adjustment, None]  # adjustment, then user_profile check
    mock_db.execute.return_value = mock_res
    mock_db.commit = AsyncMock()
    mock_db.refresh = AsyncMock()

    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: admin_user

    try:
        res = client.post(f"/api/v1/attendance-adjustments/{mock_adjustment.id}/approve")
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["status"] == "aprobado"
        assert data["aprobado_por_user_id"] == str(admin_user.id)
        mock_calc.assert_called_once()
    finally:
        app.dependency_overrides.clear()


def test_reject_adjustment_as_admin(client: TestClient, admin_user):
    from app.main import app

    mock_adjustment = AttendanceAdjustment(
        id=uuid.uuid4(),
        tipo_ajuste="agregar",
        pin="1001",
        fecha_hora_ajuste=datetime(2026, 10, 15, 8, 0, tzinfo=timezone.utc),
        sentido=0,
        motivo="Olvido de checada justificado",
        status="pendiente",
        solicitado_por_user_id=uuid.uuid4(),
        fecha_solicitud=datetime.now(timezone.utc),
    )

    mock_db = AsyncMock()
    mock_res = MagicMock()
    mock_res.scalar_one_or_none.side_effect = [mock_adjustment, None]
    mock_db.execute.return_value = mock_res
    mock_db.commit = AsyncMock()
    mock_db.refresh = AsyncMock()

    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: admin_user

    try:
        payload = {"motivo_rechazo": "No presentó evidencia documental ni autorización del jefe directo"}
        res = client.post(f"/api/v1/attendance-adjustments/{mock_adjustment.id}/reject", json=payload)
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["status"] == "rechazado"
        assert data["motivo_rechazo"] == payload["motivo_rechazo"]
    finally:
        app.dependency_overrides.clear()


def test_unauthorized_operator_cannot_request_adjustment(client: TestClient):
    from app.main import app

    operator_user = UserProfile(
        id=uuid.uuid4(),
        username="operador@empresa.com",
        full_name="Operador Reloj",
        role="operator",
    )

    mock_db = AsyncMock()
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: operator_user

    try:
        payload = {
            "tipo_ajuste": "agregar",
            "pin": "1001",
            "fecha_hora_ajuste": "2026-10-15T08:00:00Z",
            "sentido": 0,
            "motivo": "Olvido checar entrada",
        }
        res = client.post("/api/v1/attendance-adjustments", json=payload)
        assert res.status_code == 403
    finally:
        app.dependency_overrides.clear()
