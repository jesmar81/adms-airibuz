import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user, get_db
from app.main import app
from app.models.attendance import AttendanceLog
from app.models.payroll_period import PayrollPeriod
from app.models.summary import AttendanceSummary
from app.models.user import BiometricUser
from app.schemas.auth import UserProfile
from app.schemas.payroll_period import PayrollPeriodResponse, PayrollEmployeeConsolidated
from app.services.payroll_exporter import (
    generate_contpaqi_incidencias_layout,
    generate_aspel_noi_layout,
    generate_prenomina_excel_csv,
)


@pytest.fixture
def supervisor_user():
    return UserProfile(
        id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
        username="supervisor@empresa.com",
        full_name="Supervisor de Planta",
        role="supervisor",
    )


def test_layout_exporters_formatting():
    """Valida la generación de layouts para CONTPAQi Nóminas, Aspel NOI y Pre-Nómina Excel."""
    period = PayrollPeriodResponse(
        id=uuid.uuid4(),
        nombre="Quincena 1 Octubre 2026",
        tipo="quincenal",
        fecha_inicio=date(2026, 10, 1),
        fecha_fin=date(2026, 10, 15),
        status="abierto",
        created_at=datetime.now(timezone.utc),
    )

    user = BiometricUser(
        id=uuid.uuid4(),
        pin="1001",
        nombres="Juan Carlos",
        apellido_paterno="Hernandez",
        apellido_materno="Lopez",
        rfc="HELC901015XYZ",
        curp="HELC901015HDFRPA01",
        nss_imss="12345678901",
        is_active=True,
    )
    users_map = {"1001": user}

    summaries = [
        AttendanceSummary(
            id=uuid.uuid4(),
            employee_pin="1001",
            fecha=date(2026, 10, 2),
            status="falta",
            retardo_minutos=0,
            horas_trabajadas=Decimal("0.0"),
            horas_extra_dobles=Decimal("0.0"),
            horas_extra_triples=Decimal("0.0"),
        ),
        AttendanceSummary(
            id=uuid.uuid4(),
            employee_pin="1001",
            fecha=date(2026, 10, 3),
            status="retardo",
            retardo_minutos=25,
            horas_trabajadas=Decimal("7.5"),
            horas_extra_dobles=Decimal("0.0"),
            horas_extra_triples=Decimal("0.0"),
        ),
        AttendanceSummary(
            id=uuid.uuid4(),
            employee_pin="1001",
            fecha=date(2026, 10, 4),
            status="normal",
            retardo_minutos=0,
            horas_trabajadas=Decimal("11.0"),
            horas_extra_dobles=Decimal("2.0"),
            horas_extra_triples=Decimal("1.0"),
        ),
    ]

    # 1. CONTPAQi layout test
    contpaqi_txt = generate_contpaqi_incidencias_layout(period, summaries, users_map)
    assert "CodigoEmpleado,Fecha,TipoIncidencia,Valor" in contpaqi_txt
    assert "1001,02/10/2026,FAL,1" in contpaqi_txt
    assert "1001,03/10/2026,RET,25" in contpaqi_txt
    assert "1001,04/10/2026,HE2,2.00" in contpaqi_txt
    assert "1001,04/10/2026,HE3,1.00" in contpaqi_txt

    # 2. Aspel NOI layout test
    noi_txt = generate_aspel_noi_layout(period, summaries, users_map)
    assert "ClaveTrabajador,ClaveConcepto,Fecha,MontoOHoras,Referencia" in noi_txt
    assert "1001,FAL,02/10/2026,1,FALTA_INJUSTIFICADA" in noi_txt
    assert "1001,P002,04/10/2026,2.00,HRS_EXTRA_DOBLES" in noi_txt
    assert "1001,P003,04/10/2026,1.00,HRS_EXTRA_TRIPLES" in noi_txt

    # 3. Excel CSV test
    consolidated = [
        PayrollEmployeeConsolidated(
            pin="1001",
            employee_name="Juan Carlos Hernandez Lopez",
            rfc="HELC901015XYZ",
            curp="HELC901015HDFRPA01",
            nss_imss="12345678901",
            dias_trabajados=1,
            dias_descanso=0,
            dias_festivos=0,
            dias_festivos_laborados=0,
            faltas=1,
            retardos=1,
            retardo_minutos_total=25,
            incidencias=0,
            horas_trabajadas_total=18.5,
            horas_comida_total=1.0,
            horas_extra_dobles_total=2.0,
            horas_extra_triples_total=1.0,
            dias_pagaderos=1.0,
        )
    ]
    excel_csv = generate_prenomina_excel_csv(period, consolidated)
    assert excel_csv.startswith("\ufeff")  # BOM for Excel
    assert "PIN,No. Trabajador,Nombre del Colaborador,RFC,CURP,NSS (IMSS)" in excel_csv
    assert "1001,,Juan Carlos Hernandez Lopez,HELC901015XYZ" in excel_csv
    assert "18.50,1.00,2.00,1.00,1.0" in excel_csv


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
        # 1. Crear periodo
        payload = {
            "nombre": "Semana 42 - 2026",
            "tipo": "semanal",
            "fecha_inicio": "2026-10-12",
            "fecha_fin": "2026-10-18",
            "notas": "Periodo normal de producción",
        }
        res_create = client.post("/api/v1/payroll-periods", json=payload)
        assert res_create.status_code == 201
        data = res_create.json()
        assert data["nombre"] == "Semana 42 - 2026"
        assert data["tipo"] == "semanal"

        # 2. Cerrar periodo: recalcula la semana, congela la versión 1 y genera acuses/entregas
        with patch("app.workers.tasks.summary_calculator.calculate_daily_summary_async", new_callable=AsyncMock) as calc, \
             patch("app.services.prenomina.build_period_payload", new_callable=AsyncMock,
                   return_value={"empleados": [], "periodo": {}}), \
             patch("app.services.acknowledgments.create_acknowledgments", new_callable=AsyncMock), \
             patch("app.services.webhooks.create_deliveries", new_callable=AsyncMock, return_value=[]):
            res_close = client.put(f"/api/v1/payroll-periods/{period_id}/close")
        assert res_close.status_code == 200, res_close.text
        assert calc.await_count == 7  # 12 al 18 de octubre
        assert mock_period.status == "cerrado"
        assert mock_period.version == 1
        assert mock_period.cerrado_por == "Supervisor de Planta"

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


def test_employee_and_batch_pdf_generation():
    """Valida la generación de tarjetas checadoras individuales y lote completo en PDF (LFT)."""
    from app.services.payroll_pdf_service import generate_employee_attendance_pdf, generate_payroll_period_batch_pdf

    period = PayrollPeriodResponse(
        id=uuid.uuid4(),
        nombre="1ra Quincena Octubre 2026",
        tipo="quincenal",
        fecha_inicio=date(2026, 10, 1),
        fecha_fin=date(2026, 10, 15),
        status="abierto",
        created_at=datetime.now(timezone.utc),
    )

    user = BiometricUser(
        id=uuid.uuid4(),
        pin="1001",
        nombres="Juan Carlos",
        apellido_paterno="Hernandez",
        apellido_materno="Lopez",
        rfc="HELC901015XYZ",
        curp="HELC901015HDFRPA01",
        nss_imss="12345678901",
        is_active=True,
    )

    summaries = [
        AttendanceSummary(
            id=uuid.uuid4(),
            employee_pin="1001",
            fecha=date(2026, 10, 2),
            status="normal",
            retardo_minutos=0,
            horas_trabajadas=Decimal("8.0"),
            horas_extra_dobles=Decimal("2.0"),
            horas_extra_triples=Decimal("0.0"),
        )
    ]
    logs = [
        AttendanceLog(
            id=uuid.uuid4(),
            pin="1001",
            punch_time=datetime(2026, 10, 2, 8, 0, tzinfo=timezone.utc),
            status=0,
            raw_line="TEST",
        ),
        AttendanceLog(
            id=uuid.uuid4(),
            pin="1001",
            punch_time=datetime(2026, 10, 2, 17, 0, tzinfo=timezone.utc),
            status=1,
            raw_line="TEST",
        ),
    ]

    # PDF individual
    pdf_bytes = generate_employee_attendance_pdf(period, user, summaries, logs)
    assert len(pdf_bytes) > 1000
    assert pdf_bytes.startswith(b"%PDF-")

    # PDF por lote
    batch_pdf_bytes = generate_payroll_period_batch_pdf(period, [user], summaries, logs)
    assert len(batch_pdf_bytes) > 1000
    assert batch_pdf_bytes.startswith(b"%PDF-")

