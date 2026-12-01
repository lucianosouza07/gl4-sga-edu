"""Testes automatizados de US3 — Dashboard de Quantidade de Alunos e Evolução de Vínculos."""

from .conftest import auth_headers


def test_dashboard_alunos_institucional_todos_status_e_sem_duplicidade(client, tokens):
    resp = client.get("/api/dashboards/alunos", headers=auth_headers(tokens["admin"]))
    assert resp.status_code == 200
    body = resp.json()

    # 8 alunos únicos cadastrados em Aluno (4 ATIVO, 1 TRANCADO, 1 TRANSFERIDO, 1 CANCELADO, 1 JUBILADO)
    # 10 matrículas em turmas distribuídas em 4 turmas (40+30+20+25 = 115 vagas -> 10/115 = 8.70%)
    assert body["recorte"]["escopo_visibilidade"] == "INSTITUCIONAL"
    assert body["total_alunos_unicos"] == 8
    assert body["total_alunos_ativos"] == 4
    assert body["total_matriculas_turmas"] == 10
    assert body["total_turmas"] == 4
    assert body["taxa_ocupacao_media_percentual"] == 8.7
    assert body["distribuicao_status"] == {
        "ATIVO": 4,
        "TRANCADO": 1,
        "TRANSFERIDO": 1,
        "CANCELADO": 1,
        "JUBILADO": 1,
    }

    # Agrupamento por curso: ES (5 alunos, 3 ativos, 8 matrículas) e ADM (3 alunos, 1 ativo, 2 matrículas)
    por_curso = {c["curso_id"]: c for c in body["por_curso"]}
    assert por_curso[1]["total_alunos_unicos"] == 5
    assert por_curso[1]["total_alunos_ativos"] == 3
    assert por_curso[1]["total_matriculas_turmas"] == 8
    assert por_curso[2]["total_alunos_unicos"] == 3
    assert por_curso[2]["total_alunos_ativos"] == 1
    assert por_curso[2]["total_matriculas_turmas"] == 2

    # Evolução histórica com evasões deferidas (2026.1 tem 1 TRANCAMENTO deferido; 2026.2 tem 2 deferidos)
    evol = {e["periodo_letivo_codigo"]: e for e in body["evolucao_periodos"]}
    assert list(evol.keys()) == ["2025.2", "2026.1", "2026.2"]
    assert evol["2026.1"]["movimentacoes_evasao_deferidas"] == 1  # JUBILAMENTO indeferido não conta
    assert evol["2026.2"]["movimentacoes_evasao_deferidas"] == 2


def test_dashboard_alunos_multiplas_turmas_mesmo_periodo_sem_duplicidade(client, tokens):
    # Em 2026.2: Turma 3 (Ana, Bruno, Carla) e Turma 4 (Ana, Elena)
    # Alunos únicos = 4 (Ana contada 1 vez!), Matrículas em turmas = 5!
    resp = client.get("/api/dashboards/alunos?periodo_letivo_codigo=2026.2", headers=auth_headers(tokens["secretaria"]))
    assert resp.status_code == 200
    body = resp.json()

    assert body["total_alunos_unicos"] == 4
    assert body["total_alunos_ativos"] == 4
    assert body["total_matriculas_turmas"] == 5
    assert body["total_turmas"] == 2
    assert body["taxa_ocupacao_media_percentual"] == 11.11  # 5 / (20 + 25) = 11.11%

    turnos = {t["turno"]: t for t in body["por_turno"]}
    assert turnos["MATUTINO"]["alunos_matriculados" if "alunos_matriculados" in turnos["MATUTINO"] else "total_matriculas_turmas"] == 3
    assert turnos["MATUTINO"]["taxa_ocupacao_percentual"] == 15.0  # 3 / 20
    assert turnos["VESPERTINO"]["total_matriculas_turmas"] == 2
    assert turnos["VESPERTINO"]["taxa_ocupacao_percentual"] == 8.0  # 2 / 25


def test_dashboard_alunos_escopo_docente_docente_sem_turma_e_bloqueio_discente(client, tokens):
    # Professor Ricardo (Turmas 1, 2, 4): alunos únicos = {Ana, Bruno, Carla, Diego, Elena} = 5; matrículas = 7
    resp_prof = client.get("/api/dashboards/alunos", headers=auth_headers(tokens["professor"]))
    assert resp_prof.status_code == 200
    bp = resp_prof.json()
    assert bp["recorte"]["escopo_visibilidade"] == "DOCENTE"
    assert bp["total_turmas"] == 3
    assert bp["total_alunos_unicos"] == 5
    assert bp["total_matriculas_turmas"] == 7

    # Professor sem turmas recebe tudo zerado sem erro e sem vazar dados institucionais
    resp_sem = client.get("/api/dashboards/alunos", headers=auth_headers(tokens["professor_sem_turma"]))
    assert resp_sem.status_code == 200
    bs = resp_sem.json()
    assert bs["total_alunos_unicos"] == 0
    assert bs["total_matriculas_turmas"] == 0
    assert bs["total_turmas"] == 0
    assert bs["taxa_ocupacao_media_percentual"] is None
    assert bs["por_turma"] == []

    # Discente NÃO pode acessar /api/dashboards/alunos
    resp_aluno = client.get("/api/dashboards/alunos", headers=auth_headers(tokens["aluno_ana"]))
    assert resp_aluno.status_code == 403


def test_dashboard_alunos_ultimos_periodos(client, tokens):
    resp = client.get("/api/dashboards/alunos?ultimos_periodos=2", headers=auth_headers(tokens["admin"]))
    assert resp.status_code == 200
    body = resp.json()
    assert [e["periodo_letivo_codigo"] for e in body["evolucao_periodos"]] == ["2026.2"]
    assert body["total_alunos_unicos"] == 4
    assert body["total_matriculas_turmas"] == 5
