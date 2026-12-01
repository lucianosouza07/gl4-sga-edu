"""Testes automatizados de US1 — Dashboard Consolidado de Notas e Rendimento Acadêmico."""

from .conftest import auth_headers


def test_dashboard_notas_visao_institucional_completa(client, tokens):
    resp = client.get("/api/dashboards/notas", headers=auth_headers(tokens["admin"]))
    assert resp.status_code == 200
    body = resp.json()

    # 10 matrículas totais; id=7 (Bruno na Turma 3) sem media_final nem AvaliacaoNota => 9 avaliados, 1 sem lançamento
    # Notas avaliadas: 8.50, 6.00, 7.50, 5.99, 3.50, 8.50 (av), 5.00 (av), 9.20, 9.00 -> soma = 63.19, média = 7.02
    assert body["recorte"]["escopo_visibilidade"] == "INSTITUCIONAL"
    assert body["total_matriculas_recorte"] == 10
    assert body["total_avaliados"] == 9
    assert body["sem_lancamento_nota"] == 1
    assert body["media_geral"] == 7.02
    assert body["aprovados_nota"] == 6  # 8.50, 6.00 (fronteira!), 7.50, 8.50, 9.20, 9.00
    assert body["reprovados_nota"] == 3  # 5.99, 3.50, 5.00
    assert body["taxa_aprovacao_percentual"] == 66.67
    assert body["taxa_reprovacao_nota_percentual"] == 33.33

    # Distribuição nas 4 faixas padronizadas:
    # 0.0-3.9: 1 (3.50) | 4.0-5.9: 2 (5.99, 5.00) | 6.0-7.9: 2 (6.00, 7.50) | 8.0-10.0: 4 (8.50, 8.50, 9.20, 9.00)
    faixas = {f["faixa"]: f["quantidade"] for f in body["distribuicao_faixas"]}
    assert faixas == {"0.0-3.9": 1, "4.0-5.9": 2, "6.0-7.9": 2, "8.0-10.0": 4}

    # Agrupamentos presentes
    assert len(body["por_curso"]) == 2
    assert len(body["por_disciplina"]) == 3
    assert len(body["por_turma"]) == 4
    assert [p["periodo_letivo_codigo"] for p in body["evolucao_periodos"]] == ["2025.2", "2026.1", "2026.2"]

    # Alertas de baixo rendimento (3 reprovados por nota, ordenados por nota crescente)
    assert len(body["alertas_baixo_rendimento"]) == 3
    assert [a["media_final"] for a in body["alertas_baixo_rendimento"]] == [3.5, 5.0, 5.99]
    for alerta in body["alertas_baixo_rendimento"]:
        assert "cpf" not in alerta
        assert "email" not in alerta
        assert "telefone" not in alerta


def test_dashboard_notas_fronteira_6_00_e_fallback_avaliacao(client, tokens):
    # Turma 1 (2025.2): Ana (8.50) e Bruno (6.00) -> ambos aprovados (100% aprovação)
    resp_t1 = client.get("/api/dashboards/notas?turma_id=1", headers=auth_headers(tokens["secretaria"]))
    assert resp_t1.status_code == 200
    b1 = resp_t1.json()
    assert b1["total_avaliados"] == 2
    assert b1["aprovados_nota"] == 2
    assert b1["reprovados_nota"] == 0
    assert b1["taxa_aprovacao_percentual"] == 100.0

    # Turma 3 (2026.2): Ana (8.50 via AvaliacaoNota), Carla (5.00 via AvaliacaoNota), Bruno (sem lançamento)
    resp_t3 = client.get("/api/dashboards/notas?turma_id=3", headers=auth_headers(tokens["admin"]))
    assert resp_t3.status_code == 200
    b3 = resp_t3.json()
    assert b3["total_matriculas_recorte"] == 3
    assert b3["total_avaliados"] == 2
    assert b3["sem_lancamento_nota"] == 1
    assert b3["media_geral"] == 6.75  # (8.50 + 5.00) / 2 — Bruno sem nota não distorce para 4.50!


def test_dashboard_notas_escopo_docente_coordenacao_e_discente(client, tokens):
    # Professor Ricardo (id=2) leciona Turmas 1, 2 e 4 (NÃO leciona Turma 3)
    resp_prof = client.get("/api/dashboards/notas", headers=auth_headers(tokens["professor"]))
    assert resp_prof.status_code == 200
    bp = resp_prof.json()
    assert bp["recorte"]["escopo_visibilidade"] == "DOCENTE"
    assert sorted(t["chave_id"] for t in bp["por_turma"]) == [1, 2, 4]
    assert bp["total_matriculas_recorte"] == 7

    # Coordenadora Ana (id=1) coordena Curso 1 (ES: Turmas 1, 2, 3), não vê Turma 4 (ADM)
    resp_coord = client.get("/api/dashboards/notas", headers=auth_headers(tokens["coordenador"]))
    assert resp_coord.status_code == 200
    bc = resp_coord.json()
    assert bc["recorte"]["escopo_visibilidade"] == "COORDENACAO"
    assert sorted(t["chave_id"] for t in bc["por_turma"]) == [1, 2, 3]

    # Aluna Ana (2026001) possui 4 matrículas (Turmas 1, 2, 3, 4), todas avaliadas: 8.50, 7.50, 8.50, 9.20 -> média 8.43
    resp_aluno = client.get("/api/dashboards/notas", headers=auth_headers(tokens["aluno_ana"]))
    assert resp_aluno.status_code == 200
    ba = resp_aluno.json()
    assert ba["recorte"]["escopo_visibilidade"] == "DISCENTE"
    assert ba["total_matriculas_recorte"] == 4
    assert ba["total_avaliados"] == 4
    assert ba["ira_medio"] == 8.5
    assert ba["media_geral"] == 8.43
    assert ba["aprovados_nota"] == 4
    assert ba["alertas_baixo_rendimento"] == []


def test_dashboard_notas_recorte_vazio_sem_divisao_por_zero(client, tokens):
    # Período 2027.1 (id=4) existe mas não tem turmas nem matrículas
    resp = client.get("/api/dashboards/notas?periodo_letivo_codigo=2027.1", headers=auth_headers(tokens["admin"]))
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_matriculas_recorte"] == 0
    assert body["total_avaliados"] == 0
    assert body["media_geral"] is None
    assert body["ira_medio"] is None
    assert body["taxa_aprovacao_percentual"] is None
    assert all(f["quantidade"] == 0 and f["percentual"] == 0.0 for f in body["distribuicao_faixas"])


def test_dashboard_notas_filtro_ultimos_periodos(client, tokens):
    # 4 períodos ordenados: 2025.2, 2026.1, 2026.2, 2027.1 -> ultimos_periodos=2 => 2026.2 e 2027.1
    resp = client.get("/api/dashboards/notas?ultimos_periodos=2", headers=auth_headers(tokens["admin"]))
    assert resp.status_code == 200
    body = resp.json()
    assert [p["periodo_letivo_codigo"] for p in body["evolucao_periodos"]] == ["2026.2"]
    assert body["recorte"]["ultimos_periodos"] == 2
