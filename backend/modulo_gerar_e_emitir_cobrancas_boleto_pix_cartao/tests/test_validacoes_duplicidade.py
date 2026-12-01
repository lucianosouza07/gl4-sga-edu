"""Testes de validações de entrada, duplicidade e falha de gateway."""

from datetime import date, timedelta
from unittest.mock import patch

from ..gateway_adapter import GatewayIndisponivelError
from ..router import _gateway, _repository
from ..schemas import StatusCobranca


def test_rejeitar_valor_invalido(client, headers_financeiro, payload_base):
    payload_base["valor"] = -10.0
    resp = client.post("/api/v1/cobrancas", json=payload_base, headers=headers_financeiro)
    assert resp.status_code == 422


def test_rejeitar_vencimento_passado(client, headers_financeiro, payload_base):
    payload_base["data_vencimento"] = (date.today() - timedelta(days=1)).isoformat()
    resp = client.post("/api/v1/cobrancas", json=payload_base, headers=headers_financeiro)
    assert resp.status_code == 422


def test_bloquear_duplicidade_cobranca_pendente(client, headers_financeiro, payload_base):
    resp1 = client.post("/api/v1/cobrancas", json=payload_base, headers=headers_financeiro)
    assert resp1.status_code == 201

    resp2 = client.post("/api/v1/cobrancas", json=payload_base, headers=headers_financeiro)
    assert resp2.status_code == 409


def test_bloquear_titulo_ja_pago(client, headers_financeiro, payload_base):
    resp1 = client.post("/api/v1/cobrancas", json=payload_base, headers=headers_financeiro)
    cobranca_id = resp1.json()["id"]
    cobranca = _repository.buscar_por_id(cobranca_id)
    _repository.salvar(cobranca.model_copy(update={"status": StatusCobranca.PAGA}))

    resp2 = client.post("/api/v1/cobrancas", json=payload_base, headers=headers_financeiro)
    assert resp2.status_code == 409


def test_falha_gateway_retorna_502(client, headers_financeiro, payload_base):
    with patch.object(
        _gateway, "emitir_cobranca", side_effect=GatewayIndisponivelError("timeout")
    ):
        resp = client.post("/api/v1/cobrancas", json=payload_base, headers=headers_financeiro)
    assert resp.status_code == 502
