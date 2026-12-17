from fastapi import APIRouter
from app.api.v1.auth import router as auth_router
from app.api.v1.devices import router as devices_router
from app.api.v1.users import router as users_router
from app.api.v1.attendances import router as attendances_router
from app.api.v1.shifts import router as shifts_router
from app.api.v1.summaries import router as summaries_router
from app.api.v1.websocket import router as ws_router
from app.api.v1.holidays import router as holidays_router
from app.api.v1.overtime import router as overtime_router
from app.api.v1.break_overrides import router as break_overrides_router
from app.api.v1.payroll_periods import router as payroll_periods_router
from app.api.v1.incidents import router as incidents_router
from app.api.v1.attendance_adjustments import router as attendance_adjustments_router
from app.api.v1.vacations import router as vacations_router
from app.api.v1.security import router as security_router
from app.api.v1.labor import router as labor_router
from app.api.v1.prenomina import router as prenomina_router
from app.api.v1.integrity import router as integrity_router
from app.api.v1.correcciones import router as correcciones_router
from app.api.v1.empleados_frappe import router as empleados_frappe_router
from app.api.v1.alertas import router as alertas_router
from app.api.v1.privacidad import router as privacidad_router

api_v1_router = APIRouter(prefix="/api/v1")

api_v1_router.include_router(auth_router)
api_v1_router.include_router(devices_router)
api_v1_router.include_router(users_router)
api_v1_router.include_router(attendances_router)
api_v1_router.include_router(shifts_router)
api_v1_router.include_router(summaries_router)
api_v1_router.include_router(ws_router)
api_v1_router.include_router(holidays_router)
api_v1_router.include_router(overtime_router)
api_v1_router.include_router(break_overrides_router)
api_v1_router.include_router(payroll_periods_router)
api_v1_router.include_router(incidents_router)
api_v1_router.include_router(attendance_adjustments_router)
api_v1_router.include_router(vacations_router)
api_v1_router.include_router(security_router)
api_v1_router.include_router(labor_router)
api_v1_router.include_router(prenomina_router)
api_v1_router.include_router(integrity_router)
api_v1_router.include_router(correcciones_router)
api_v1_router.include_router(empleados_frappe_router)
api_v1_router.include_router(alertas_router)
api_v1_router.include_router(privacidad_router)
