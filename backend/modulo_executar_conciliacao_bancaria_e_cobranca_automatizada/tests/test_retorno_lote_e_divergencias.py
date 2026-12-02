"""Testes de retorno bancário em lote e detecção de divergências."""

from datetime import date

from modulo_executar_conciliacao_bancaria_e_cobranca_automatizada.repository import (
    default_repository,
)
from modulo_executar_conciliacao_bancaria_e_cobranca_automatizada.schemas import (
    StatusTitulo,
    TituloCobranca,
)


def test_retorno_lote_isola_divergencias_e_concilia_validos(
    client, headers_financeiro, titulo_em_aberto
):
    default_repository.salvar_titulo(
        TituloCobranca(
            id="tit_002",
            transaction_id="tx_002",
            aluno_id="alu_002",
            valor_esperado=800.00,
            data_vencimento=date(2026, 12, 10),
        )
    )

    payload = {
        "itens": [
            {
                "event_id": "evt_lote_1",
                "transaction_id": "tx_001",
                "valor_pago": 500.00,
                "data_liquidacao": "2026-12-02T12:00:00Z",
                "origem": "RETORNO_BANCARIO",
            },
            {
                "event_id": "evt_lote_2",
                "transaction_id": "tx_002",
                "valor_pago": 750.00,  # valor divergente
                "data_liquidacao": "2026-12-02T12:00:00Z",
                "origem": "RETORNO_BANCARIO",
            },
            {
                "event_id": "evt_lote_3",
                "transaction_id": "tx_inexistente",
                "valor_pago": 300.00,
                "data_liquidacao": "2026-12-02T12:00:00Z",
                "origem": "RETORNO_BANCARIO",
            },
        ]
    }

    resp = client.post("/api/v1/conciliacao/retorno-lote", json=payload, headers=headers_financeiro)
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_processados"] == 3
    assert data["conciliados"] == 1
    assert data["divergentes"] == 2
    assert default_repository.titulos["tit_001"].status == StatusTitulo.CONCILIADO
    assert default_repository.titulos["tit_002"].status == StatusTitulo.COM_DIVERGENCIA
    assert len(default_repository.divergencias) == 2
