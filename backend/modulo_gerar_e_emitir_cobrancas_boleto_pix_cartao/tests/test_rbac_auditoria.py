"""Testes de RBAC, consulta, cancelamento e trilha de auditoria."""

from ..router import _audit


def test_rbac_bloqueia_perfil_nao_autorizado(client, payload_base):
    resp = client.post(
        "/api/v1/cobrancas",
        json=payload_base,
        headers={"x-user-id": "alu-1", "x-user-role": "aluno"},
    )
    assert resp.status_code == 403


def test_rbac_exige_autenticacao(client, payload_base):
    resp = client.post("/api/v1/cobrancas", json=payload_base)
    assert resp.status_code == 401


def test_consultar_e_cancelar_cobranca_com_auditoria(
    client, headers_financeiro, payload_base
):
    emitida = client.post("/api/v1/cobrancas", json=payload_base, headers=headers_financeiro)
    assert emitida.status_code == 201
    cobranca_id = emitida.json()["id"]

    lista = client.get(
        "/api/v1/cobrancas?modalidade=boleto&status=pendente",
        headers=headers_financeiro,
    )
    assert lista.status_code == 200
    assert len(lista.json()) == 1

    cancelada = client.post(
        f"/api/v1/cobrancas/{cobranca_id}/cancelar", headers=headers_financeiro
    )
    assert cancelada.status_code == 200
    assert cancelada.json()["status"] == "cancelada"

    eventos = _audit.listar()
    acoes = [e["acao"] for e in eventos]
    assert "EMISSAO_COBRANCA" in acoes
    assert "CANCELAMENTO_COBRANCA" in acoes
