from typing import Dict, List, Optional

SECTIONS: List[str] = [
    "dashboard",
    "live",
    "devices",
    "employees",
    "schedules",
    "attendance",
    "incidents",
    "vacations",
    "payroll",
    "reports",
    "security",
]

ACTIONS: List[str] = ["read", "create", "update", "delete", "export"]

SECTION_DESCRIPTIONS: Dict[str, str] = {
    "dashboard": "Panel principal y KPIs generales",
    "live": "Monitor de checadas en tiempo real (Feed)",
    "devices": "Gestión de terminales biométricas SilkFP",
    "employees": "Directorio de colaboradores y enrolamiento",
    "schedules": "Plantillas de turno, tolerancias y días festivos",
    "attendance": "Registros de asistencia y ajustes manuales",
    "incidents": "Incidencias, faltas justificadas y permisos",
    "vacations": "Control y cálculo de saldos de vacaciones",
    "payroll": "Periodos de nómina y layouts (SUA, NOI, CONTPAQi)",
    "reports": "Reportes ejecutivos y exportaciones analíticas",
    "security": "Administración de usuarios, roles y llaves API",
}

DEFAULT_ROLE_PERMISSIONS: Dict[str, Dict[str, List[str]]] = {
    "superadmin": {sec: ACTIONS.copy() for sec in SECTIONS},
    "admin": {
        "dashboard": ["read", "export"],
        "live": ["read"],
        "devices": ["read", "create", "update", "delete"],
        "employees": ["read", "create", "update", "delete", "export"],
        "schedules": ["read", "create", "update", "delete", "export"],
        "attendance": ["read", "create", "update", "export"],
        "incidents": ["read", "create", "update", "delete", "export"],
        "vacations": ["read", "create", "update", "export"],
        "payroll": ["read", "create", "update", "export"],
        "reports": ["read", "export"],
        "security": ["read", "create", "update", "delete"],
    },
    "rh": {
        "dashboard": ["read"],
        "live": ["read"],
        "devices": ["read"],
        "employees": ["read", "create", "update", "export"],
        "schedules": ["read", "create", "update"],
        "attendance": ["read", "update", "export"],
        "incidents": ["read", "create", "update", "delete", "export"],
        "vacations": ["read", "create", "update", "export"],
        "payroll": ["read", "create", "update", "export"],
        "reports": ["read", "export"],
        "security": [],
    },
    "supervisor": {
        "dashboard": ["read"],
        "live": ["read"],
        "devices": ["read"],
        "employees": ["read"],
        "schedules": ["read", "update"],
        "attendance": ["read", "create", "update"],
        "incidents": ["read", "create", "update"],
        "vacations": ["read"],
        "payroll": [],
        "reports": ["read"],
        "security": [],
    },
    "auditor": {
        "dashboard": ["read", "export"],
        "live": ["read"],
        "devices": ["read"],
        "employees": ["read", "export"],
        "schedules": ["read"],
        "attendance": ["read", "export"],
        "incidents": ["read", "export"],
        "vacations": ["read", "export"],
        "payroll": ["read", "export"],
        "reports": ["read", "export"],
        "security": ["read"],
    },
    "consulta": {
        "dashboard": ["read"],
        "live": ["read"],
        "devices": ["read"],
        "employees": ["read"],
        "schedules": ["read"],
        "attendance": ["read"],
        "incidents": ["read"],
        "vacations": ["read"],
        "payroll": [],
        "reports": ["read"],
        "security": [],
    },
    "custom": {sec: [] for sec in SECTIONS},
}


def get_effective_permissions(
    role: str,
    user_permissions: Optional[dict] = None,
    is_superadmin: bool = False,
) -> Dict[str, List[str]]:
    """Calcula la matriz final de permisos para un usuario."""
    if is_superadmin or role == "superadmin":
        return {sec: ACTIONS.copy() for sec in SECTIONS}

    base = DEFAULT_ROLE_PERMISSIONS.get(role, DEFAULT_ROLE_PERMISSIONS["consulta"])
    result = {sec: list(base.get(sec, [])) for sec in SECTIONS}

    if user_permissions and isinstance(user_permissions, dict):
        for sec, acts in user_permissions.items():
            if sec in SECTIONS and isinstance(acts, list):
                # Anulación explícita o adición limpia
                valid_acts = [a for a in acts if a in ACTIONS]
                result[sec] = valid_acts

    return result


def has_permission(
    effective_permissions: Dict[str, List[str]],
    is_superadmin: bool,
    section: str,
    action: str,
) -> bool:
    """Verifica si el conjunto de permisos autoriza una acción sobre una sección."""
    if is_superadmin:
        return True
    allowed_actions = effective_permissions.get(section, [])
    return action in allowed_actions
