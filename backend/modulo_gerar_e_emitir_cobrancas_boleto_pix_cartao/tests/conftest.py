"""Fixtures compartilhadas para os testes do módulo de cobranças."""

from datetime import date, timedelta
from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from ..router import _audit, _repository, router


@pytest.fixture(autouse=True)
def limpar_estado():
    _repository.limpar()
    _audit.limpar()
    yield
    _repository.limpar()
    _audit.limpar()


@pytest.fixture()
def client() -> TestClient:
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


@pytest.fixture()
def headers_financeiro() -> dict[str, str]:
    return {"x-user-id": "fin-001", "x-user-role": "financeiro"}


@pytest.fixture()
def payload_base() -> dict:
    return {
        "referencia_id": "MENS-2026-001",
        "aluno_id": "ALU-100",
        "pagador": {
            "nome": "Maria Silva",
            "documento": "123.456.789-01",
            "email": "maria@exemplo.com",
        },
        "valor": 850.50,
        "data_vencimento": (date.today() + timedelta(days=5)).isoformat(),
        "modalidade": "boleto",
    }
