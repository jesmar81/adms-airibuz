"""Un reloj autorizado solo se acepta desde su IP fija (el número de serie se puede falsificar)."""
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException

from app.api.adms.router import _get_or_create_device
from app.core.red import es_ip_de_red
from app.models.device import Device, DeviceStatus


def _db(device):
    db = MagicMock()
    res = MagicMock()
    res.scalar_one_or_none.return_value = device
    db.execute = AsyncMock(return_value=res)
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    return db


def _reloj(**kw):
    d = Device(sn="OMX1", alias="Planta", authorization_status="authorized", status=DeviceStatus.ONLINE,
               ip_address="192.168.1.211", ip_permitida="192.168.1.211", rechazos_ip=0)
    for k, v in kw.items():
        setattr(d, k, v)
    return d


@pytest.mark.asyncio
async def test_authorized_clock_from_its_ip_is_accepted():
    d = _reloj()
    assert await _get_or_create_device(_db(d), "OMX1", client_ip="192.168.1.211") is d
    assert d.rechazos_ip == 0


@pytest.mark.asyncio
async def test_same_serial_from_another_ip_is_rejected_and_recorded():
    d = _reloj()
    with pytest.raises(HTTPException) as e:
        await _get_or_create_device(_db(d), "OMX1", client_ip="192.168.1.50")
    assert e.value.status_code == 403
    assert (d.rechazos_ip, d.ultimo_rechazo_ip) == (1, "192.168.1.50")
    assert d.ip_address == "192.168.1.211"  # la IP registrada no la cambia el impostor


@pytest.mark.asyncio
async def test_clock_without_pinned_ip_keeps_working():
    d = _reloj(ip_permitida=None)
    assert await _get_or_create_device(_db(d), "OMX1", client_ip="192.168.1.99") is d


def test_docker_and_localhost_are_not_network_ips():
    assert es_ip_de_red("192.168.1.211") and es_ip_de_red("172.16.5.20") and es_ip_de_red("10.0.0.8")
    assert not es_ip_de_red("172.28.0.1") and not es_ip_de_red("127.0.0.1") and not es_ip_de_red(None)
