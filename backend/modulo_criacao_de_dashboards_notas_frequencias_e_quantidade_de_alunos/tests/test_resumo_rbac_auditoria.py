"""Testes automatizados de US4 — Resumo Executivo, Matriz RBAC, Filtros, LGPD, Auditoria e Latência."""

import sqlite3
import time
from typing import Any
import pytest

from .conftest import auth_headers

CAMPOS_PROIBIDOS_LGPD = frozenset({"cpf", "email", "telefone", "data_nascimento", "senha_hash", "tokenmfa"})


def _assert_sem_campos_sensiveis_lgpd(payload: Any) -> None:
    """Valida recursivamente que nenhuma chave sensível vedada pela LGPD trafega no payload."""
    if isinstance(payload, dict):
        for chave, valor in payload.items():
            assert chave.lower() not in CAMPOS_PROIBIDOS_LGPD, f"Campo sensível vazado: {chave}"
            _assert_sem_campos_sensiveis_lgpd(valor)
    elif isinstance(payload, list):
        for item in payload:
            _assert_sem_campos_sensiveis_lgpd(item)


def test_resumo_executivo_coerencia_exata_com_paineis_tematicos(client, tokens):
    headers = auth_headers(tokens["admin"])
    query = "?periodo_letivo_codigo=2026.2"

    r_resumo = client.get(f"/api/dashboards/resumo{query}", headers=headers)
    r_notas = client.get(f"/api/dashboards/notas{query}", headers=headers)
    r_freq = client.get(f"/api/dashboards/frequencias{query}", headers=headers)
    r_alunos = client.get(f"/api/dashboards/alunos{query}", headers=headers)

    assert all(r.status_code == 200 for r in (r_resumo, r_notas, r_freq, r_alunos))
    resumo, notas, freq, alunos = r_resumo.json(), r_notas.json(), r_freq.json(), r_alunos.json()

    assert resumo["total_alunos_unicos"] == alunos["total_alunos_unicos"] == 4
    assert resumo["total_alunos_ativos"] == alunos["total_alunos_ativos"] == 4
    assert resumo["total_matriculas_turmas"] == alunos["total_matriculas_turmas"] == 5
    assert resumo["total_turmas"] == alunos["total_turmas"] == 2
    assert resumo["taxa_ocupacao_media_percentual"] == alunos["taxa_ocupacao_media_percentual"]
    assert resumo["media_geral_notas"] == notas["media_geral"]
    assert resumo["ira_medio"] == notas["ira_medio"]
    assert resumo["taxa_aprovacao_percentual"] == notas["taxa_aprovacao_percentual"]
    assert resumo["taxa_media_presenca"] == freq["taxa_media_presenca"]
    assert resumo["total_em_alerta_frequencia"] == freq["distribuicao"]["alerta_frequencia"]
    assert resumo["total_limite_faltas_atingido"] == freq["distribuicao"]["limite_faltas_atingido"]
    assert resumo["distribuicao_status_alunos"] == alunos["distribuicao_status"]
    assert resumo["recorte"]["escopo_visibilidade"] == "INSTITUCIONAL"
    assert resumo["recorte"]["gerado_em"].endswith("Z")

    for payload in (resumo, notas, freq, alunos):
        _assert_sem_campos_sensiveis_lgpd(payload)


def test_resumo_executivo_discente_minimizado(client, tokens):
    resp = client.get("/api/dashboards/resumo", headers=auth_headers(tokens["aluno_ana"]))
    assert resp.status_code == 200
    body = resp.json()
    assert body["recorte"]["escopo_visibilidade"] == "DISCENTE"
    assert body["total_alunos_unicos"] == 1
    assert body["total_matriculas_turmas"] == 4
    assert body["taxa_ocupacao_media_percentual"] is None
    assert body["distribuicao_status_alunos"] is None
    assert body["media_geral_notas"] == 8.43
    assert body["taxa_media_presenca"] == 78.75
    _assert_sem_campos_sensiveis_lgpd(body)


def test_matriz_rbac_bloqueios_e_trilha_auditoria(client, tokens):
    # Sem autenticação -> 401
    assert client.get("/api/dashboards/resumo").status_code == 401
    # Conta inativa -> 403
    assert client.get("/api/dashboards/resumo", headers=auth_headers(tokens["inativo"])).status_code == 403

    # Financeiro bloqueado em todas as rotas acadêmicas -> 403
    for rota in ("/api/dashboards/resumo", "/api/dashboards/notas", "/api/dashboards/frequencias", "/api/dashboards/alunos"):
        r = client.get(rota, headers=auth_headers(tokens["financeiro"]))
        assert r.status_code == 403

    # Aluno tentando filtros administrativos institucionais -> 403
    assert client.get("/api/dashboards/notas?curso_id=1", headers=auth_headers(tokens["aluno_ana"])).status_code == 403
    assert client.get("/api/dashboards/notas?turno=NOTURNO", headers=auth_headers(tokens["aluno_ana"])).status_code == 403
    assert client.get("/api/dashboards/notas?situacao_academica=ATIVO", headers=auth_headers(tokens["aluno_ana"])).status_code == 403
    # Aluno tentando consultar turma em que não está matriculado (Bruno não cursa Turma 4) -> 403
    assert client.get("/api/dashboards/notas?turma_id=4", headers=auth_headers(tokens["aluno_bruno"])).status_code == 403

    # Professor tentando filtrar turma que não leciona (Ricardo não leciona Turma 3) -> 403
    assert client.get("/api/dashboards/notas?turma_id=3", headers=auth_headers(tokens["professor"])).status_code == 403

    # Coordenadora do Curso 1 tentando filtrar Curso 2 (fora da alçada) -> 403
    assert client.get("/api/dashboards/notas?curso_id=2", headers=auth_headers(tokens["coordenador"])).status_code == 403

    # Aluno e Professor não podem consultar /auditoria -> 403
    assert client.get("/api/dashboards/auditoria", headers=auth_headers(tokens["aluno_ana"])).status_code == 403
    assert client.get("/api/dashboards/auditoria", headers=auth_headers(tokens["professor"])).status_code == 403

    # Admin consulta /auditoria e verifica eventos ACESSO_NEGADO_RBAC registrados
    r_aud = client.get("/api/dashboards/auditoria?acao=ACESSO_NEGADO_RBAC", headers=auth_headers(tokens["admin"]))
    assert r_aud.status_code == 200
    eventos = r_aud.json()
    assert len(eventos) >= 10
    assert all(ev["acao"] == "ACESSO_NEGADO_RBAC" for ev in eventos)
    assert all(ev["entidade_afetada"] == "DashboardAcademico" for ev in eventos)


def test_auditoria_consultas_administrativas_e_imutabilidade_db(client, tokens, db_repo):
    # Consulta administrativa deve gravar CONSULTA_DASHBOARD_ADMINISTRATIVO
    resp = client.get("/api/dashboards/resumo", headers=auth_headers(tokens["secretaria"]))
    assert resp.status_code == 200

    r_aud = client.get(
        "/api/dashboards/auditoria?acao=CONSULTA_DASHBOARD_ADMINISTRATIVO",
        headers=auth_headers(tokens["admin"]),
    )
    assert r_aud.status_code == 200
    eventos = r_aud.json()
    assert len(eventos) >= 1
    assert eventos[0]["acao"] == "CONSULTA_DASHBOARD_ADMINISTRATIVO"
    assert eventos[0]["id_registro_afetado"] == "resumo"
    id_ev = eventos[0]["id_auditoria"]

    # Triggers devem bloquear UPDATE e DELETE na trilha imutável
    with db_repo._conectar() as conn:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("UPDATE LogAuditoriaSistema SET acao = 'ADULTERADO' WHERE id_auditoria = ?", (id_ev,))
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("DELETE FROM LogAuditoriaSistema WHERE id_auditoria = ?", (id_ev,))


def test_validacao_filtros_invalidos_e_inexistentes(client, tokens):
    headers = auth_headers(tokens["admin"])
    # Formato inválido de período -> 422
    assert client.get("/api/dashboards/notas?periodo_letivo_codigo=2026-9", headers=headers).status_code == 422
    # Turno inválido -> 422
    assert client.get("/api/dashboards/notas?turno=MADRUGADA", headers=headers).status_code == 422
    # Situação inválida -> 422
    assert client.get("/api/dashboards/alunos?situacao_academica=DESCONHECIDO", headers=headers).status_code == 422
    # Período ID e Código contraditórios -> 422
    assert client.get("/api/dashboards/notas?periodo_letivo_id=1&periodo_letivo_codigo=2026.2", headers=headers).status_code == 422
    # Entidades inexistentes no escopo institucional -> 404
    assert client.get("/api/dashboards/notas?curso_id=9999", headers=headers).status_code == 404
    assert client.get("/api/dashboards/notas?disciplina_id=9999", headers=headers).status_code == 404
    assert client.get("/api/dashboards/notas?turma_id=9999", headers=headers).status_code == 404
    assert client.get("/api/dashboards/notas?periodo_letivo_id=9999", headers=headers).status_code == 404
    # Ação de auditoria inválida -> 422
    assert client.get("/api/dashboards/auditoria?acao=INVALIDA", headers=headers).status_code == 422


def test_latencia_consultas_abaixo_de_2_segundos(client, tokens):
    headers = auth_headers(tokens["admin"])
    for rota in (
        "/api/dashboards/resumo",
        "/api/dashboards/notas",
        "/api/dashboards/frequencias",
        "/api/dashboards/alunos",
    ):
        inicio = time.perf_counter()
        resp = client.get(rota, headers=headers)
        duracao = time.perf_counter() - inicio
        assert resp.status_code == 200
        assert duracao < 2.0, f"Rota {rota} excedeu SLA de 2s: {duracao:.3f}s"


def test_rbac_antecede_validacao_formato_filtros_com_auditoria(client, tokens):
    # Financeiro enviando turno e periodo_letivo_codigo inválidos deve receber 403 auditado (nunca 422)
    r_fin = client.get(
        "/api/dashboards/notas?turno=MADRUGADA&periodo_letivo_codigo=invalido",
        headers=auth_headers(tokens["financeiro"]),
    )
    assert r_fin.status_code == 403

    # Aluno tentando /alunos com filtro malformado ou enviando turno inválido em /notas deve receber 403 auditado
    r_aluno_alunos = client.get(
        "/api/dashboards/alunos?periodo_letivo_codigo=invalido",
        headers=auth_headers(tokens["aluno_ana"]),
    )
    assert r_aluno_alunos.status_code == 403

    r_aluno_turno = client.get(
        "/api/dashboards/notas?turno=MADRUGADA",
        headers=auth_headers(tokens["aluno_ana"]),
    )
    assert r_aluno_turno.status_code == 403

    r_aud = client.get(
        "/api/dashboards/auditoria?acao=ACESSO_NEGADO_RBAC",
        headers=auth_headers(tokens["admin"]),
    )
    assert r_aud.status_code == 200
    assert len(r_aud.json()) >= 3


def test_resumo_discente_ativo_em_periodo_sem_matriculas_preserva_status_real(client, tokens):
    # Ana é ATIVO em Aluno; em 2027.1 não possui matrículas, mas total_alunos_ativos deve continuar 1
    resp = client.get(
        "/api/dashboards/resumo?periodo_letivo_codigo=2027.1",
        headers=auth_headers(tokens["aluno_ana"]),
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["recorte"]["escopo_visibilidade"] == "DISCENTE"
    assert body["total_alunos_unicos"] == 1
    assert body["total_alunos_ativos"] == 1
    assert body["total_matriculas_turmas"] == 0
    assert body["media_geral_notas"] is None
    assert body["taxa_media_presenca"] is None
