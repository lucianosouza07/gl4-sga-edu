"""Testes de controle de acesso RBAC, segurança de webhook e auditoria."""


def test_rbac_bloqueia_perfil_nao_autorizado(client):
    resp = client.get(
        "/api/v1/conciliacao/relatorio",
        headers={"X-User-Role": "aluno", "X-User-Id": "alu_99"},
    )
    assert resp.status_code == 403


def test_webhook_rejeita_segredo_invalido(client):
    resp = client.post(
        "/api/v1/conciliacao/webhook",
        json={
            "event_id": "evt_invalid",
            "transaction_id": "tx_001",
            "valor_pago": 100.0,
            "data_liquidacao": "2026-12-02T10:00:00Z",
        },
        headers={"X-Webhook-Secret": "segredo-errado"},
    )
    assert resp.status_code == 401
