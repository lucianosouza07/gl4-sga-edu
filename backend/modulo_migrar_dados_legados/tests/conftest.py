"""Fixtures compartilhadas para os testes do módulo de migração de dados legados."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from modulo_migrar_dados_legados.audit_service import audit_service
from modulo_migrar_dados_legados.repository import repository
from modulo_migrar_dados_legados.router import router


@pytest.fixture(autouse=True)
def reset_state() -> None:
    """Garante isolamento entre testes limpando repositório e auditoria."""
    repository.clear()
    audit_service.clear()


@pytest.fixture
def client() -> TestClient:
    """Cria TestClient FastAPI com o router de migração montado."""
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


@pytest.fixture
def admin_headers() -> dict[str, str]:
    """Headers de operador autorizado."""
    return {"X-User-Role": "ADMIN", "X-User-Id": "admin-migracao"}
