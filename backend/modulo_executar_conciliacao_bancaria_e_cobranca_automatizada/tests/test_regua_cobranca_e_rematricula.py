"""Testes da régua de cobrança automatizada, relatório e desbloqueio de rematrícula."""

from datetime import date

from modulo_executar_conciliacao_bancaria_e_cobranca_automatizada.repository import (
    default_repository,
)
from modulo_executar_conciliacao_bancaria_e_cobranca_automatizada.schemas import (
    StatusTitulo,
    TituloCobranca,
)


def test_regua_cobranca_notifica_vencidos_e_a_vencer(client, headers_financeiro):
    default_repository.salvar_titulo(
        TituloCobranca(
            id="tit_vencido",
            transaction_id="tx_v1",
            aluno_id="alu_10",
            valor_esperado=400.00,
            data_vencimento=date(2026, 11, 25),
        )
    )
    default_repository.salvar_titulo(
        TituloCobranca(
            id="tit_proximo",
            transaction_id="tx_p1",
            aluno_id="alu_11",
            valor_esperado=450.00,
            data_vencimento=date(2026, 12, 4),
        )
    )

    resp = client.post(
        "/api/v1/cobranca/regua/executar",
        json={"data_referencia": "2026-12-02", "dias_lembrete_vencimento": 3, "canal_padrao": "EMAIL"},
        headers=headers_financeiro,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_notificacoes"] == 2
    assert data["enviadas"] == 2
    assert default_repository.titulos["tit_vencido"].status == StatusTitulo.VENCIDO


def test_desbloqueio_rematricula_apos_conciliacao(
    client, headers_financeiro, headers_webhook, titulo_em_aberto
):
    resp_antes = client.get(
        "/api/v1/conciliacao/alunos/alu_001/elegibilidade-rematricula",
        headers=headers_financeiro,
    )
    assert resp_antes.status_code == 200
    assert resp_antes.json()["regularizado"] is False
    assert resp_antes.json()["titulos_pendentes"] == 1

    client.post(
        "/api/v1/conciliacao/webhook",
        json={
            "event_id": "evt_quitacao",
            "transaction_id": "tx_001",
            "valor_pago": 500.00,
            "data_liquidacao": "2026-12-02T14:00:00Z",
        },
        headers=headers_webhook,
    )

    resp_depois = client.get(
        "/api/v1/conciliacao/alunos/alu_001/elegibilidade-rematricula",
        headers=headers_financeiro,
    )
    assert resp_depois.status_code == 200
    assert resp_depois.json()["regularizado"] is True
    assert resp_depois.json()["titulos_pendentes"] == 0
