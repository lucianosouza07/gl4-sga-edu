"""Fixtures compartilhadas para os testes do módulo de requerimentos."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from modulo_abrir_e_acompanhar_requerimentos_academicos.router import (
    get_audit_service,
    get_repository,
    router,
)


@pytest.fixture(autouse=True)
def limpar_estado():
    """Garante isolamento entre os casos de teste."""
    get_repository().limpar()
    get_audit_service().limpar()
    yield
    get_repository().limpar()
    get_audit_service().limpar()


@pytest.fixture
def client() -> TestClient:
    """Retorna TestClient configurado com o router de requerimentos."""
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


@pytest.fixture
def headers_discente_1() -> dict:
    return {"X-User-Id": "discente-01", "X-User-Role": "discente"}


@pytest.fixture
def headers_discente_2() -> dict:
    return {"X-User-Id": "discente-02", "X-User-Role": "discente"}


@pytest.fixture
def headers_coordenacao() -> dict:
    return {"X-User-Id": "coord-01", "X-User-Role": "coordenacao"}
