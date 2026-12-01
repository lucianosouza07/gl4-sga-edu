"""Testes automatizados da US2 — Emissão de Atestados de Matrícula e Declarações Acadêmicas."""

from fastapi.testclient import TestClient


def test_aluno_ativo_emite_atestado_de_matricula_e_baixa_pdf(
    client: TestClient,
    tokens: dict[str, dict[str, str]],
) -> None:
    resp = client.post(
        "/api/documentos-discentes/declaracoes",
        json={
            "tipo_declaracao": "ATESTADO_MATRICULA",
            "finalidade": "Comprovação para estágio obrigatório",
        },
        headers=tokens["aluno_ativo"],
    )
    assert resp.status_code == 201, resp.text
    dados = resp.json()
    assert dados["tipo_documento"] == "ATESTADO_MATRICULA"
    assert dados["codigo_verificacao"].startswith("SGA-ATM-")
    assert dados["escopo_referencia"] == "PERIODO:2026.2"
    assert dados["conteudo_consolidado"]["finalidade"] == "Comprovação para estágio obrigatório"
    assert len(dados["conteudo_consolidado"]["disciplinas_periodo"]) == 1
    assert dados["conteudo_consolidado"]["disciplinas_periodo"][0]["codigo_disciplina"] == "SI202"

    pdf_resp = client.get(dados["url_download_pdf"], headers=tokens["aluno_ativo"])
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF-1.4")


def test_bloqueio_atestado_matricula_para_aluno_trancado(
    client: TestClient,
    tokens: dict[str, dict[str, str]],
) -> None:
    resp = client.post(
        "/api/documentos-discentes/declaracoes",
        json={"tipo_declaracao": "ATESTADO_MATRICULA"},
        headers=tokens["aluno_trancado"],
    )
    assert resp.status_code == 422
    assert "TRANCADO" in resp.json()["detail"]
    assert "Declaração de Situação Acadêmica" in resp.json()["detail"]


def test_bloqueio_atestado_matricula_para_aluno_ativo_sem_disciplinas_no_periodo(
    client: TestClient,
    tokens: dict[str, dict[str, str]],
) -> None:
    # Aluno 2023005 (concluinte) é ATIVO, mas não possui disciplinas CURSANDO em 2026.2
    resp = client.post(
        "/api/documentos-discentes/declaracoes",
        json={"tipo_declaracao": "ATESTADO_MATRICULA", "periodo_letivo": "2026.2"},
        headers=tokens["aluno_concluinte"],
    )
    assert resp.status_code == 422
    assert "não possui disciplinas com matrícula ativa" in resp.json()["detail"]


def test_declaracao_situacao_academica_permitida_para_aluno_trancado(
    client: TestClient,
    tokens: dict[str, dict[str, str]],
) -> None:
    resp = client.post(
        "/api/documentos-discentes/declaracoes",
        json={"tipo_declaracao": "DECLARACAO_SITUACAO_ACADEMICA"},
        headers=tokens["aluno_trancado"],
    )
    assert resp.status_code == 201
    dados = resp.json()
    assert dados["codigo_verificacao"].startswith("SGA-DSA-")
    assert dados["escopo_referencia"] == "SITUACAO:TRANCADO"
    assert "TRANCADO" in dados["conteudo_consolidado"]["texto_declaratorio"]


def test_declaracao_integralizacao_e_indicador_provavel_concluinte(
    client: TestClient,
    tokens: dict[str, dict[str, str]],
) -> None:
    # Aluno 2023005: 180h / 240h = 75.0% -> provavel_concluinte = True
    resp_concl = client.post(
        "/api/documentos-discentes/declaracoes",
        json={"tipo_declaracao": "DECLARACAO_INTEGRALIZACAO"},
        headers=tokens["aluno_concluinte"],
    )
    assert resp_concl.status_code == 201
    dados_concl = resp_concl.json()
    assert dados_concl["codigo_verificacao"].startswith("SGA-DIN-")
    assert dados_concl["conteudo_consolidado"]["resumo_academico"]["provavel_concluinte"] is True
    assert "PROVÁVEL CONCLUINTE" in dados_concl["conteudo_consolidado"]["texto_declaratorio"]

    # Aluno ingressante: 0% -> provavel_concluinte = False
    resp_ing = client.post(
        "/api/documentos-discentes/declaracoes",
        json={"tipo_declaracao": "DECLARACAO_INTEGRALIZACAO"},
        headers=tokens["aluno_ingressante"],
    )
    assert resp_ing.status_code == 201
    assert resp_ing.json()["conteudo_consolidado"]["resumo_academico"]["provavel_concluinte"] is False


def test_coordenador_emite_declaracao_para_discente_do_proprio_curso(
    client: TestClient,
    tokens: dict[str, dict[str, str]],
) -> None:
    resp = client.post(
        "/api/documentos-discentes/declaracoes",
        json={"aluno_matricula": 2025001, "tipo_declaracao": "ATESTADO_MATRICULA"},
        headers=tokens["coordenador_si"],
    )
    assert resp.status_code == 201
    assert resp.json()["aluno_matricula"] == 2025001
