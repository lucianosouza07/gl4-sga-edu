"""Testes automatizados de US2 — Dashboard de Frequências e Alertas de Infrequência."""

from .conftest import auth_headers


def test_dashboard_frequencias_institucional_fronteiras_e_sem_chamadas(client, tokens):
    resp = client.get("/api/dashboards/frequencias", headers=auth_headers(tokens["admin"]))
    assert resp.status_code == 200
    body = resp.json()

    # 10 matrículas totais; id=7 (Bruno na Turma 3, CURSANDO, 0 chamadas, default 100%) => sem_lancamento_frequencia=1
    # 9 com frequência efetiva:
    # - REGULAR (>= 80.00%): id=1 (90%), id=2 (80% fronteira!), id=6 (100% chamadas), id=10 (100% chamadas) => 4
    # - ALERTA_FREQUENCIA (75.00%..79.99%): id=3 (75% fronteira!), id=8 (75% chamadas) => 2
    # - LIMITE_FALTAS_ATINGIDO (< 75.00%): id=4 (74.99% fronteira!), id=5 (60%), id=9 (50% chamadas) => 3
    # Média das 9 frequências: (90 + 80 + 75 + 74.99 + 60 + 100 + 75 + 50 + 100) / 9 = 704.99 / 9 = 78.33
    assert body["recorte"]["escopo_visibilidade"] == "INSTITUCIONAL"
    assert body["total_matriculas_recorte"] == 10
    assert body["total_com_frequencia"] == 9
    assert body["sem_lancamento_frequencia"] == 1
    assert body["taxa_media_presenca"] == 78.33
    assert body["distribuicao"] == {
        "regular": 4,
        "alerta_frequencia": 2,
        "limite_faltas_atingido": 3,
        "sem_lancamento_frequencia": 1,
    }
    assert body["total_alertas_frequencia"] == 5
    # Ordenado da menor frequência para a maior
    assert [a["percentual_frequencia"] for a in body["alertas_frequencia"]] == [50.0, 60.0, 74.99, 75.0, 75.0]
    assert [a["classificacao_frequencia"] for a in body["alertas_frequencia"]] == [
        "LIMITE_FALTAS_ATINGIDO",
        "LIMITE_FALTAS_ATINGIDO",
        "LIMITE_FALTAS_ATINGIDO",
        "ALERTA_FREQUENCIA",
        "ALERTA_FREQUENCIA",
    ]

    # Minimização LGPD rigorosa nos alertas
    for alerta in body["alertas_frequencia"]:
        for campo_proibido in ("cpf", "email", "telefone", "data_nascimento"):
            assert campo_proibido not in alerta


def test_dashboard_frequencias_escopo_professor_e_aluno(client, tokens):
    # Professor Ricardo (id=2): Turmas 1, 2, 4 (7 matrículas, todas com frequência)
    resp_prof = client.get("/api/dashboards/frequencias", headers=auth_headers(tokens["professor"]))
    assert resp_prof.status_code == 200
    bp = resp_prof.json()
    assert bp["recorte"]["escopo_visibilidade"] == "DOCENTE"
    assert bp["total_matriculas_recorte"] == 7
    assert bp["sem_lancamento_frequencia"] == 0
    assert sorted(t["chave_id"] for t in bp["por_turma"]) == [1, 2, 4]

    # Aluna Ana (2026001): Turmas 1 (90% REG), 2 (75% ALERTA), 3 (100% REG), 4 (50% LIMITE) -> média 78.75%
    resp_ana = client.get("/api/dashboards/frequencias", headers=auth_headers(tokens["aluno_ana"]))
    assert resp_ana.status_code == 200
    ba = resp_ana.json()
    assert ba["recorte"]["escopo_visibilidade"] == "DISCENTE"
    assert ba["total_com_frequencia"] == 4
    assert ba["taxa_media_presenca"] == 78.75
    assert ba["distribuicao"] == {
        "regular": 2,
        "alerta_frequencia": 1,
        "limite_faltas_atingido": 1,
        "sem_lancamento_frequencia": 0,
    }
    assert ba["total_alertas_frequencia"] == 2
    assert all(a["matricula"] == 2026001 for a in ba["alertas_frequencia"])


def test_dashboard_frequencias_recorte_vazio(client, tokens):
    resp = client.get("/api/dashboards/frequencias?periodo_letivo_codigo=2027.1", headers=auth_headers(tokens["admin"]))
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_matriculas_recorte"] == 0
    assert body["total_com_frequencia"] == 0
    assert body["taxa_media_presenca"] is None
    assert body["total_alertas_frequencia"] == 0
    assert body["alertas_frequencia"] == []
