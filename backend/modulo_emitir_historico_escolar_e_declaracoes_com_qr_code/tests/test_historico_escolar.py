"""Testes automatizados da US1 — Emissão Instantânea de Histórico Escolar Digital com QR Code."""

from fastapi.testclient import TestClient
import pytest

from modulo_emitir_historico_escolar_e_declaracoes_com_qr_code import pdf_qrcode_service
from modulo_emitir_historico_escolar_e_declaracoes_com_qr_code.crypto_service import calcular_hash_sha256
from modulo_emitir_historico_escolar_e_declaracoes_com_qr_code.repository import DocumentoDiscenteRepository


def test_aluno_emite_historico_completo_e_baixa_pdf(
    client: TestClient,
    tokens: dict[str, dict[str, str]],
) -> None:
    resp = client.post(
        "/api/documentos-discentes/historico-escolar",
        json={"observacoes": "Emissão para processo seletivo de pós-graduação."},
        headers=tokens["aluno_ativo"],
    )
    assert resp.status_code == 201, resp.text
    dados = resp.json()

    assert dados["aluno_matricula"] == 2025001
    assert dados["tipo_documento"] == "HISTORICO_ESCOLAR"
    assert dados["escopo_referencia"] == "COMPLETO"
    assert dados["codigo_verificacao"].startswith("SGA-HIS-")
    assert len(dados["hash_sha256"]) == 64
    assert len(dados["pdf_hash_sha256"]) == 64
    assert dados["valido"] is True
    assert dados["custodia_mec"]["status_custodia"] == "INTEGRO"
    assert dados["custodia_mec"]["prazo_guarda"] == "PERMANENTE"

    resumo = dados["conteudo_consolidado"]["resumo_academico"]
    assert resumo["ira"] == 8.5
    assert resumo["carga_horaria_integralizada"] == 180
    assert resumo["carga_horaria_minima"] == 240
    assert resumo["percentual_integralizacao"] == 75.0
    assert resumo["total_disciplinas"] == 4
    assert resumo["disciplinas_aprovadas"] == 3
    assert resumo["disciplinas_em_curso"] == 1

    # Download do PDF gerado
    pdf_resp = client.get(dados["url_download_pdf"], headers=tokens["aluno_ativo"])
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert dados["codigo_verificacao"] in pdf_resp.headers["content-disposition"]
    assert pdf_resp.headers["x-document-sha256"] == dados["pdf_hash_sha256"]
    assert pdf_resp.content.startswith(b"%PDF-1.4")
    assert b"%%EOF" in pdf_resp.content
    assert calcular_hash_sha256(pdf_resp.content) == dados["pdf_hash_sha256"]


def test_historico_parcial_por_intervalo_de_periodos(
    client: TestClient,
    tokens: dict[str, dict[str, str]],
) -> None:
    resp = client.post(
        "/api/documentos-discentes/historico-escolar",
        json={"periodo_inicio": "2025.1", "periodo_fim": "2025.2"},
        headers=tokens["aluno_ativo"],
    )
    assert resp.status_code == 201
    dados = resp.json()
    assert dados["escopo_referencia"] == "PARCIAL:2025.1-2025.2"
    disciplinas = dados["conteudo_consolidado"]["disciplinas"]
    assert len(disciplinas) == 2
    assert {d["periodo_letivo"] for d in disciplinas} == {"2025.1", "2025.2"}

    # Validação de intervalo invertido deve falhar com 422
    resp_invalido = client.post(
        "/api/documentos-discentes/historico-escolar",
        json={"periodo_inicio": "2026.2", "periodo_fim": "2025.1"},
        headers=tokens["aluno_ativo"],
    )
    assert resp_invalido.status_code == 422


def test_historico_ingressante_sem_disciplinas_concluidas_nao_divide_por_zero(
    client: TestClient,
    tokens: dict[str, dict[str, str]],
) -> None:
    resp = client.post(
        "/api/documentos-discentes/historico-escolar",
        json={},
        headers=tokens["aluno_ingressante"],
    )
    assert resp.status_code == 201
    resumo = resp.json()["conteudo_consolidado"]["resumo_academico"]
    assert resumo["ira"] == 0.0
    assert resumo["carga_horaria_integralizada"] == 0
    assert resumo["percentual_integralizacao"] == 0.0
    assert resumo["disciplinas_em_curso"] == 1
    assert resumo["provavel_concluinte"] is False


def test_aluno_trancado_pode_emitir_historico_escolar(
    client: TestClient,
    tokens: dict[str, dict[str, str]],
) -> None:
    resp = client.post(
        "/api/documentos-discentes/historico-escolar",
        json={},
        headers=tokens["aluno_trancado"],
    )
    assert resp.status_code == 201
    dados = resp.json()
    assert dados["conteudo_consolidado"]["discente"]["status_academico"] == "TRANCADO"
    assert dados["conteudo_consolidado"]["resumo_academico"]["ira"] == 7.0
    assert dados["conteudo_consolidado"]["resumo_academico"]["carga_horaria_integralizada"] == 60


def test_reemissao_apos_atualizacao_de_nota_preserva_historico_anterior(
    client: TestClient,
    repo: DocumentoDiscenteRepository,
    tokens: dict[str, dict[str, str]],
) -> None:
    resp1 = client.post(
        "/api/documentos-discentes/historico-escolar",
        json={},
        headers=tokens["aluno_ativo"],
    )
    assert resp1.status_code == 201
    doc1 = resp1.json()

    # Atualiza disciplina SI202 (em curso) para APROVADO com nota 10.0
    repo.execute_raw(
        "UPDATE MatriculaTurma SET media_final = 10.0, situacao = 'APROVADO' WHERE aluno_matricula = 2025001 AND turma_id = 4"
    )

    resp2 = client.post(
        "/api/documentos-discentes/historico-escolar",
        json={},
        headers=tokens["aluno_ativo"],
    )
    assert resp2.status_code == 201
    doc2 = resp2.json()

    assert doc1["id_documento"] != doc2["id_documento"]
    assert doc1["codigo_verificacao"] != doc2["codigo_verificacao"]
    assert doc1["hash_sha256"] != doc2["hash_sha256"]
    # IRA novo = (9.0*60 + 8.0*60 + 10.0*60) / 180 = 9.0
    assert doc2["conteudo_consolidado"]["resumo_academico"]["ira"] == 9.0
    assert doc2["conteudo_consolidado"]["resumo_academico"]["carga_horaria_integralizada"] == 240

    # Documento anterior permanece intacto e consultável
    consulta1 = client.get(f"/api/documentos-discentes/{doc1['id_documento']}", headers=tokens["aluno_ativo"])
    assert consulta1.status_code == 200
    assert consulta1.json()["conteudo_consolidado"]["resumo_academico"]["ira"] == 8.5


def test_atomicidade_em_falha_de_geracao_pdf_nao_persiste_codigo_orfao(
    client: TestClient,
    repo: DocumentoDiscenteRepository,
    tokens: dict[str, dict[str, str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _falha_pdf(*_args, **_kwargs):
        raise RuntimeError("Falha simulada no motor de PDF")

    monkeypatch.setattr(pdf_qrcode_service, "gerar_pdf_historico_escolar", _falha_pdf)

    with pytest.raises(RuntimeError, match="Falha simulada"):
        client.post(
            "/api/documentos-discentes/historico-escolar",
            json={},
            headers=tokens["aluno_ativo"],
        )

    total, itens = repo.listar_documentos(aluno_matricula=2025001)
    assert total == 0
    assert itens == []


def test_secretaria_emite_historico_para_discente_e_registra_auditoria(
    client: TestClient,
    tokens: dict[str, dict[str, str]],
) -> None:
    resp = client.post(
        "/api/documentos-discentes/historico-escolar",
        json={"aluno_matricula": 2025001, "portaria_referencia": "PORTARIA_MEC_315_2018"},
        headers=tokens["secretaria"],
    )
    assert resp.status_code == 201
    dados = resp.json()
    assert dados["custodia_mec"]["portaria_referencia"] == "PORTARIA_MEC_315_2018"

    aud = client.get("/api/documentos-discentes/auditoria?acao=EMISSAO_DOCUMENTO", headers=tokens["secretaria"])
    assert aud.status_code == 200
    assert aud.json()["total"] >= 1
    assert aud.json()["itens"][0]["usuario_id"] == 30
