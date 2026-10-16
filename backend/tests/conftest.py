import os
import pytest
from typing import AsyncGenerator
from fastapi.testclient import TestClient
from httpx import AsyncClient, ASGITransport

# Configurar variables de entorno para tests
os.environ["ENVIRONMENT"] = "testing"
os.environ["DEBUG"] = "False"
os.environ["AES_SECRET_KEY"] = "603deb1015ca71be2b73aef0857d77811f352c073b6108d72d9810a30914dff4"

from app.main import app


@pytest.fixture
def client() -> TestClient:
    """Cliente sincrónico de pruebas para FastAPI."""
    return TestClient(app)


@pytest.fixture
async def async_client() -> AsyncGenerator[AsyncClient, None]:
    """Cliente asíncrono para pruebas con httpx."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
