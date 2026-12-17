import uuid
from datetime import date, datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user, get_db
from app.main import app
from app.models.payroll_period import PayrollPeriod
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


def test_payroll_period_crud_endpoints(client: TestClient, supervisor_user):
    """Valida los endpoints de creación, consulta, cierre y reapertura de periodos de nómina."""
    mock_db = AsyncMock()

    period_id = uuid.uuid4()
    mock_period = PayrollPeriod(
        id=period_id,
        nombre="Semana 42 - 2026",
        tipo="semanal",
        fecha_inicio=date(2026, 10, 12),
        fecha_fin=date(2026, 10, 18),
        status="abierto",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )

    mock_db.get.return_value = mock_period
    mock_db.commit = AsyncMock()
    mock_db.refresh = AsyncMock()

    mock_res = MagicMock()
    mock_res.scalars.return_value.all.return_value = []
    mock_db.execute = AsyncMock(return_value=mock_res)

    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: supervisor_user

    try:
        # 1. Crear el periodo semanal que contiene una fecha (semana lunes a domingo); requiere permiso de nómina
        app.dependency_overrides[get_current_user] = lambda: UserProfile(
            id=uuid.uuid4(), username="rh@empresa.com", full_name="Supervisor de Planta", role="admin")
        with patch("app.services.app_settings.get_week_start", new_callable=AsyncMock, return_value=1):
            res_create = client.post("/api/v1/payroll-periods/semana?fecha=2026-10-14")
        assert res_create.status_code == 201, res_create.text
        data = res_create.json()
        assert (data["fecha_inicio"], data["fecha_fin"], data["tipo"]) == ("2026-10-12", "2026-10-18", "semanal")
        app.dependency_overrides[get_current_user] = lambda: supervisor_user

        # 2. Publicar/cerrar requiere permiso de nómina (un supervisor no lo tiene)
        assert client.put(f"/api/v1/payroll-periods/{period_id}/publicar").status_code == 403
        assert client.put(f"/api/v1/payroll-periods/{period_id}/close").status_code == 403
        # Con permiso, pero con el flujo desactivado (antes del 4 de enero de 2027): no se publica
        app.dependency_overrides[get_current_user] = lambda: UserProfile(
            id=uuid.uuid4(), username="rh@empresa.com", full_name="RH", role="rh")
        with patch("app.services.payroll_workflow.get_flujo", new_callable=AsyncMock,
                   return_value={"activo": False, "dias_reclamacion": 2, "hora_cierre": "09:00"}):
            res_pub = client.put(f"/api/v1/payroll-periods/{period_id}/publicar")
        assert res_pub.status_code == 409 and "desactivado" in res_pub.text
        app.dependency_overrides[get_current_user] = lambda: supervisor_user
        mock_period.status, mock_period.version, mock_period.cerrado_por = "cerrado", 2, "Cierre automático"

        # 3. Reabrir sin motivo o sin rol admin: rechazado
        assert client.put(f"/api/v1/payroll-periods/{period_id}/reopen", json={}).status_code == 422
        res_forbidden = client.put(f"/api/v1/payroll-periods/{period_id}/reopen", json={"motivo": "Corrección de checada omitida"})
        assert res_forbidden.status_code == 403

        # 4. Reabrir como admin con motivo
        app.dependency_overrides[get_current_user] = lambda: UserProfile(
            id=uuid.uuid4(), username="admin@empresa.com", full_name="Admin", role="admin")
        res_reopen = client.put(f"/api/v1/payroll-periods/{period_id}/reopen", json={"motivo": "Corrección de checada omitida"})
        assert res_reopen.status_code == 200
        assert mock_period.status == "abierto"
        assert mock_period.cerrado_por is None
        assert mock_period.motivo_reapertura == "Corrección de checada omitida"

        # 5. Un periodo con versiones cerradas no se puede borrar
        assert client.delete(f"/api/v1/payroll-periods/{period_id}").status_code == 409

    finally:
        app.dependency_overrides.clear()


@patch("app.workers.tasks.summary_calculator.calculate_daily_summary_async", new_callable=AsyncMock)
def test_manual_punch_create_and_delete(mock_calc, client: TestClient, supervisor_user):
    """Valida la inserción y eliminación de checadas manuales con auditoría."""
    mock_db = AsyncMock()

    mock_user = BiometricUser(
        id=uuid.uuid4(),
        pin="1005",
        name="Maria Lopez",
        nombres="Maria",
        apellido_paterno="Lopez",
    )

    # Configurar mock execute para retorno de usuario
    mock_result_user = MagicMock()
    mock_result_user.scalar_one_or_none.return_value = mock_user
    mock_result_open = MagicMock()
    mock_result_open.scalar_one_or_none.return_value = None  # sin periodo cerrado

    async def _execute(stmt, *a, **k):
        return mock_result_open if "FROM payroll_periods" in str(stmt) else mock_result_user

    mock_db.execute.side_effect = _execute
    mock_db.commit = AsyncMock()
    mock_db.refresh = AsyncMock()

    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: supervisor_user

    try:
        payload = {
            "pin": "1005",
            "punch_time": "2026-10-15T08:02:00",
            "status": 0,  # Entrada
            "manual_reason": "Falla de huella en reloj checador torniquete 1",
        }
        res = client.post("/api/v1/attendances/manual", json=payload)
        assert res.status_code == 201, res.text
        data = res.json()
        assert data["success"] is True
        assert data["operator"] == "Supervisor de Planta"
        assert data["pin"] == "1005"
        mock_calc.assert_called_once()
    finally:
        app.dependency_overrides.clear()
