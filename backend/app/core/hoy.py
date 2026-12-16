"""Fecha y hora de la empresa (México). Los contenedores corren en UTC: nunca usar date.today()."""
from datetime import date, datetime
import zoneinfo

MX = zoneinfo.ZoneInfo("America/Mexico_City")


def ahora_mx() -> datetime:
    return datetime.now(MX)


def hoy_mx() -> date:
    """Día de hoy en México. date.today() en el servidor (UTC) ya es "mañana" desde las 18:00."""
    return ahora_mx().date()
