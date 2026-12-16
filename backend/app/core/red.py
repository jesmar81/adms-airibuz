"""Clasificación de IPs de los relojes."""
import ipaddress
from typing import Optional

from app.core.config import settings


def es_ip_de_red(ip: Optional[str]) -> bool:
    """IP real de un equipo de la red: ni localhost ni la red interna de Docker (peticiones locales)."""
    try:
        a = ipaddress.ip_address((ip or "").strip())
    except ValueError:
        return False
    try:
        interna = ipaddress.ip_network(settings.ADMS_RED_INTERNA, strict=False)
    except ValueError:
        interna = None
    return not a.is_loopback and not (interna is not None and a in interna)
