"""Testes de consulta, acompanhamento e isolamento RBAC (US2)."""


def test_discente_lista_apenas_seus_requerimentos(
    client, headers_discente_1, headers_discente_2
):
    client.post(
        "/requerimentos",
        json={"tipo": "ATESTADO", "justificativa": "Atestado de matrícula regular."},
        headers=headers_discente_1,
    )
    client.post(
        "/requerimentos",
        json={"tipo": "TRANCAMENTO", "justificativa": "Trancamento parcial de disciplina."},
        headers=headers_discente_2,
    )

    resp = client.get("/requerimentos", headers=headers_discente_1)
    assert resp.status_code == 200
    itens = resp.json()
    assert len(itens) == 1
    assert itens[0]["discente_id"] == "discente-01"


def test_discente_nao_pode_consultar_protocolo_de_terceiro(
    client, headers_discente_1, headers_discente_2
):
    criado = client.post(
        "/requerimentos",
        json={"tipo": "SEGUNDA_CHAMADA", "justificativa": "Ausência justificada na P2."},
        headers=headers_discente_1,
    ).json()

    resp = client.get(
        f"/requerimentos/{criado['protocolo']}", headers=headers_discente_2
    )
    assert resp.status_code == 403


def test_consultar_protocolo_inexistente_retorna_404(client, headers_discente_1):
    resp = client.get("/requerimentos/REQ-99999999-000001", headers=headers_discente_1)
    assert resp.status_code == 404
