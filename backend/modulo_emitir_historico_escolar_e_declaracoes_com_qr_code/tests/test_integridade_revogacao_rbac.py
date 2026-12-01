"""Testes automatizados da US4 — Listagem, Integridade MEC, Revogação, RBAC e Auditoria."""

from fastapi.testclient import TestClient

from modulo_emitir_historico_escolar_e_declaracoes_com_qr_code.repository import DocumentoDiscenteRepository


def test_isolamento_rbac_entre_discentes_e_perfis_nao_autorizados(
    client: TestClient,
    tokens: dict[str, dict[str, str]],
) -> None:
    # Aluno 2025001 emite documento próprio
    emissao = client.post(
        "/api/documentos-discentes/historico-escolar",
        json={},
        headers=tokens["aluno_ativo"],
    )
    assert emissao.status_code == 201
    doc_id = emissao.json()["id_documento"]

    # Aluno ingressante tenta emitir para matrícula de terceiro -> 403
    r_emit = client.post(
        "/api/documentos-discentes/historico-escolar",
        json={"aluno_matricula": 2025001},
        headers=tokens["aluno_ingressante"],
    )
    assert r_emit.status_code == 403

    # Aluno ingressante tenta consultar documento ou baixar PDF de terceiro -> 403
    assert client.get(f"/api/documentos-discentes/{doc_id}", headers=tokens["aluno_ingressante"]).status_code == 403
    assert client.get(f"/api/documentos-discentes/{doc_id}/pdf", headers=tokens["aluno_ingressante"]).status_code == 403
    assert client.get("/api/documentos-discentes?aluno_matricula=2025001", headers=tokens["aluno_ingressante"]).status_code == 403

    # Aluno ativo tentando verificar integridade ou revogar próprio documento -> 403
    assert client.get(f"/api/documentos-discentes/{doc_id}/integridade", headers=tokens["aluno_ativo"]).status_code == 403
    assert client.post(
        f"/api/documentos-discentes/{doc_id}/revogar",
        json={"motivo": "Tentativa indevida de revogação pelo próprio aluno."},
        headers=tokens["aluno_ativo"],
    ).status_code == 403

    # Professor comum e Financeiro bloqueados -> 403
    assert client.get("/api/documentos-discentes", headers=tokens["professor_comum"]).status_code == 403
    assert client.get("/api/documentos-discentes", headers=tokens["financeiro"]).status_code == 403

    # Conta inativa -> 403; sem token -> 401
    assert client.get("/api/documentos-discentes", headers=tokens["inativo"]).status_code == 403
    assert client.get("/api/documentos-discentes").status_code == 401

    # Tentativas negadas registradas na auditoria
    aud = client.get("/api/documentos-discentes/auditoria?acao=ACESSO_NEGADO_RBAC", headers=tokens["admin"])
    assert aud.status_code == 200
    assert aud.json()["total"] >= 5


def test_escopo_coordenacao_restrito_ao_curso_coordenado(
    client: TestClient,
    tokens: dict[str, dict[str, str]],
) -> None:
    # Emite documento para aluno de SI (curso 1) e para aluno de Direito (curso 2)
    doc_si = client.post(
        "/api/documentos-discentes/historico-escolar",
        json={"aluno_matricula": 2025001},
        headers=tokens["secretaria"],
    ).json()
    doc_dir = client.post(
        "/api/documentos-discentes/historico-escolar",
        json={"aluno_matricula": 2026004},
        headers=tokens["secretaria"],
    ).json()

    # Coordenador de SI vê e verifica integridade do aluno de SI
    list_coord = client.get("/api/documentos-discentes", headers=tokens["coordenador_si"])
    assert list_coord.status_code == 200
    ids_retornados = {item["id_documento"] for item in list_coord.json()["itens"]}
    assert doc_si["id_documento"] in ids_retornados
    assert doc_dir["id_documento"] not in ids_retornados

    assert (
        client.get(
            f"/api/documentos-discentes/{doc_si['id_documento']}/integridade",
            headers=tokens["coordenador_si"],
        ).status_code
        == 200
    )

    # Coordenador de SI é bloqueado para aluno de Direito
    assert (
        client.get(
            f"/api/documentos-discentes/{doc_dir['id_documento']}",
            headers=tokens["coordenador_si"],
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/documentos-discentes/historico-escolar",
            json={"aluno_matricula": 2026004},
            headers=tokens["coordenador_si"],
        ).status_code
        == 403
    )


def test_listagem_filtrada_e_paginacao(
    client: TestClient,
    tokens: dict[str, dict[str, str]],
) -> None:
    client.post("/api/documentos-discentes/historico-escolar", json={}, headers=tokens["aluno_ativo"])
    client.post(
        "/api/documentos-discentes/declaracoes",
        json={"tipo_declaracao": "ATESTADO_MATRICULA"},
        headers=tokens["aluno_ativo"],
    )
    client.post(
        "/api/documentos-discentes/declaracoes",
        json={"tipo_declaracao": "DECLARACAO_SITUACAO_ACADEMICA"},
        headers=tokens["aluno_trancado"],
    )

    # Discente vê apenas os seus 2 documentos
    resp_aluno = client.get("/api/documentos-discentes", headers=tokens["aluno_ativo"])
    assert resp_aluno.status_code == 200
    assert resp_aluno.json()["total"] == 2
    assert all(i["aluno_matricula"] == 2025001 for i in resp_aluno.json()["itens"])

    # Secretaria filtra por tipo_documento e pagina
    resp_filtro = client.get(
        "/api/documentos-discentes?tipo_documento=ATESTADO_MATRICULA&pagina=1&limite=1",
        headers=tokens["secretaria"],
    )
    assert resp_filtro.status_code == 200
    assert resp_filtro.json()["total"] == 1
    assert len(resp_filtro.json()["itens"]) == 1
    assert resp_filtro.json()["itens"][0]["tipo_documento"] == "ATESTADO_MATRICULA"


def test_verificacao_integridade_detecta_adulteracao_conteudo_e_pdf(
    client: TestClient,
    repo: DocumentoDiscenteRepository,
    tokens: dict[str, dict[str, str]],
) -> None:
    doc = client.post(
        "/api/documentos-discentes/historico-escolar",
        json={"aluno_matricula": 2025001},
        headers=tokens["secretaria"],
    ).json()
    doc_id = doc["id_documento"]

    # Antes de qualquer adulteração: íntegro
    ok_resp = client.get(f"/api/documentos-discentes/{doc_id}/integridade", headers=tokens["secretaria"])
    assert ok_resp.status_code == 200
    ok_data = ok_resp.json()
    assert ok_data["integro"] is True
    assert ok_data["hash_conteudo_valido"] is True
    assert ok_data["hash_pdf_valido"] is True
    assert ok_data["assinatura_valida"] is True
    assert ok_data["status_custodia"] == "INTEGRO"

    # Simula adulteração direta do binário PDF custodiado na base
    repo.execute_raw(
        "UPDATE DocumentoDiscenteDetalhe SET pdf_conteudo = ? WHERE documento_id = ?",
        (b"%PDF-1.4 ADULTERADO%%EOF", doc_id),
    )

    corrompido_resp = client.get(f"/api/documentos-discentes/{doc_id}/integridade", headers=tokens["admin"])
    assert corrompido_resp.status_code == 200
    corrompido = corrompido_resp.json()
    assert corrompido["integro"] is False
    assert corrompido["hash_pdf_valido"] is False
    assert corrompido["status_custodia"] == "CORROMPIDO"


def test_revogacao_controlada_reflete_na_validacao_publica_sem_exclusao_fisica(
    client: TestClient,
    tokens: dict[str, dict[str, str]],
) -> None:
    doc = client.post(
        "/api/documentos-discentes/declaracoes",
        json={"aluno_matricula": 2025001, "tipo_declaracao": "ATESTADO_MATRICULA"},
        headers=tokens["secretaria"],
    ).json()
    doc_id = doc["id_documento"]
    codigo = doc["codigo_verificacao"]

    # Justificativa curta (< 10 chars) -> 422
    resp_curta = client.post(
        f"/api/documentos-discentes/{doc_id}/revogar",
        json={"motivo": "erro"},
        headers=tokens["secretaria"],
    )
    assert resp_curta.status_code == 422

    # Revogação válida
    rev = client.post(
        f"/api/documentos-discentes/{doc_id}/revogar",
        json={"motivo": "Retificação cadastral após revisão de matrícula solicitada pelo discente."},
        headers=tokens["secretaria"],
    )
    assert rev.status_code == 200
    rev_data = rev.json()
    assert rev_data["valido"] is False
    assert rev_data["revogado_em"] is not None
    assert rev_data["custodia_mec"]["status_custodia"] == "REVOGADO"

    # Segunda revogação -> 409 Conflict
    rev2 = client.post(
        f"/api/documentos-discentes/{doc_id}/revogar",
        json={"motivo": "Tentativa duplicada de revogar documento já revogado."},
        headers=tokens["admin"],
    )
    assert rev2.status_code == 409

    # Validação pública reflete imediatamente status REVOGADO preservando o registro
    pub = client.get(f"/api/documentos-discentes/validar/{codigo}")
    assert pub.status_code == 200
    pub_data = pub.json()
    assert pub_data["autentico"] is True
    assert pub_data["valido"] is False
    assert pub_data["status_validacao"] == "REVOGADO"
    assert pub_data["revogado_em"] is not None

    # Registro preservado na listagem filtrando por valido=false
    list_rev = client.get("/api/documentos-discentes?valido=false", headers=tokens["admin"])
    assert list_rev.status_code == 200
    assert list_rev.json()["total"] == 1
    assert list_rev.json()["itens"][0]["id_documento"] == doc_id

    # Evento de revogação auditado
    aud = client.get("/api/documentos-discentes/auditoria?acao=REVOGACAO_DOCUMENTO", headers=tokens["admin"])
    assert aud.status_code == 200
    assert aud.json()["total"] == 1
    assert aud.json()["itens"][0]["id_registro_afetado"] == str(doc_id)
