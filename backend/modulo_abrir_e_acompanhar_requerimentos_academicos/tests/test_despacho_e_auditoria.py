"""Testes de despacho, máquina de estados e trilha de auditoria (US3)."""

from modulo_abrir_e_acompanhar_requerimentos_academicos.router import get_audit_service


def test_coordenacao_despacha_e_registra_auditoria(
    client, headers_discente_1, headers_coordenacao
):
    criado = client.post(
        "/requerimentos",
        json={"tipo": "REVISAO_NOTA", "justificativa": "Revisão da nota da avaliação 2."},
        headers=headers_discente_1,
    ).json()
    protocolo = criado["protocolo"]

    resp = client.patch(
        f"/requerimentos/{protocolo}/despacho",
        json={"novo_status": "DEFERIDO", "despacho": "Nota revisada e deferida."},
        headers=headers_coordenacao,
    )
    assert resp.status_code == 200
    atualizado = resp.json()
    assert atualizado["status"] == "DEFERIDO"
    assert len(atualizado["tramitacoes"]) == 2
    assert atualizado["tramitacoes"][1]["responsavel_id"] == "coord-01"

    eventos = get_audit_service().listar_eventos(protocolo=protocolo)
    acoes = [e["acao"] for e in eventos]
    assert "REQUERIMENTO_ABERTO" in acoes
    assert "REQUERIMENTO_DESPACHADO" in acoes


def test_discente_nao_pode_despachar_requerimento(client, headers_discente_1):
    criado = client.post(
        "/requerimentos",
        json={"tipo": "ATESTADO", "justificativa": "Solicitação de atestado de vínculo."},
        headers=headers_discente_1,
    ).json()

    resp = client.patch(
        f"/requerimentos/{criado['protocolo']}/despacho",
        json={"novo_status": "DEFERIDO", "despacho": "Tentativa não autorizada."},
        headers=headers_discente_1,
    )
    assert resp.status_code == 403


def test_transicao_apos_status_final_retorna_409(
    client, headers_discente_1, headers_coordenacao
):
    criado = client.post(
        "/requerimentos",
        json={"tipo": "TRANCAMENTO", "justificativa": "Trancamento por motivo de força maior."},
        headers=headers_discente_1,
    ).json()
    protocolo = criado["protocolo"]

    client.patch(
        f"/requerimentos/{protocolo}/despacho",
        json={"novo_status": "INDEFERIDO", "despacho": "Fora do prazo regimental."},
        headers=headers_coordenacao,
    )

    resp = client.patch(
        f"/requerimentos/{protocolo}/despacho",
        json={"novo_status": "EM_ANALISE", "despacho": "Tentativa de reabertura."},
        headers=headers_coordenacao,
    )
    assert resp.status_code == 409
