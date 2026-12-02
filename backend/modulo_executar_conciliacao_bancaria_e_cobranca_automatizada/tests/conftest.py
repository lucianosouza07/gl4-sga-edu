"""Fixtures compartilhadas para testes do módulo de conciliação bancária."""

from datetime import date

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from modulo_executar_conciliacao_bancaria_e_cobranca_automatizada.repository import (
    default_repository,
)
from modulo_executar_conciliacao_bancaria_e_cobranca_automatizada.router import router
from modulo_executar_conciliacao_bancaria_e_cobranca_automatizada.schemas import (
    StatusTitulo,
    TituloCobranca,
)


@pytest.fixture(autouse=True)
def limpar_repositorio():
    default_repository.limpar()
    yield
    default_repository.limpar()


@pytest.fixture
def client() -> TestClient:
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


@pytest.fixture
def headers_financeiro() -> dict:
    return {"X-User-Role": "financeiro", "X-User-Id": "op_fin_01"}


@pytest.fixture
def headers_webhook() -> dict:
    return {"X-Webhook-Secret": "sga-webhook-secret"}


@pytest.fixture
def titulo_em_aberto() -> TituloCobranca:
    titulo = TituloCobranca(
        id="tit_001",
        transaction_id="tx_001",
        aluno_id="alu_001",
        valor_esperado=500.00,
        data_vencimento=date(2026, 12, 10),
        status=StatusTitulo.EM_ABERTO,
    )
    return default_repository.salvar_titulo(titulo)
