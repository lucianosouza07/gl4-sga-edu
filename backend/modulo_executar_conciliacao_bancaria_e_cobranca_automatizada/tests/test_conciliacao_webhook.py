"""Testes de conciliação automática via webhook e idempotência."""

from modulo_executar_conciliacao_bancaria_e_cobranca_automatizada.repository import (
    default_repository,
)
from modulo_executar_conciliacao_bancaria_e_cobranca_automatizada.schemas import StatusTitulo


def test_webhook_concilia_titulo_em_aberto(client, headers_webhook, titulo_em_aberto):
    payload = {
        "event_id": "evt_100",
        "transaction_id": "tx_001",
        "valor_pago": 500.00,
        "data_liquidacao": "2026-12-02T10:00:00Z",
        "origem": "WEBHOOK",
    }
    resp = client.post("/api/v1/conciliacao/webhook", json=payload, headers=headers_webhook)
    assert resp.status_code == 200
    data = resp.json()
    assert data["resultado"] == "conciliado"
    assert data["titulo_id"] == "tit_001"
    assert default_repository.titulos["tit_001"].status == StatusTitulo.CONCILIADO


def test_webhook_idempotente_nao_duplica_baixa(client, headers_webhook, titulo_em_aberto):
    payload = {
        "event_id": "evt_101",
        "transaction_id": "tx_001",
        "valor_pago": 500.00,
        "data_liquidacao": "2026-12-02T10:00:00Z",
        "origem": "WEBHOOK",
    }
    resp1 = client.post("/api/v1/conciliacao/webhook", json=payload, headers=headers_webhook)
    resp2 = client.post("/api/v1/conciliacao/webhook", json=payload, headers=headers_webhook)

    assert resp1.status_code == 200
    assert resp1.json()["resultado"] == "conciliado"
    assert resp2.status_code == 200
    assert resp2.json()["resultado"] == "ignorado_duplicado"
    assert len(default_repository.auditorias) == 1
