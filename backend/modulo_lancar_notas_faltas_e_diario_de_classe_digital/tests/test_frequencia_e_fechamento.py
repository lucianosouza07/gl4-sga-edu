"""Testes das US3 e US4: Frequência, alerta de 25% de faltas, fechamento e reabertura (SGA-32)."""

from typing import Any
from .conftest import auth_headers


def test_chamada_diaria_idempotente_e_alerta_25_por_cento_faltas(
    contexto: dict[str, Any],
) -> None:
    client = contexto["client"]
    h_prof = auth_headers(contexto["tokens"]["prof_carlos"])
    tid = contexto["turma_carlos"]
    a1, a2, a3 = contexto["alunos"]

    # 4 aulas de 2h = 8 aulas:
    # a1: 4 presenças (100%)
    # a2: 3 presenças, 1 falta (75.00% -> fronteira REGULAR/ALERTA_FREQUENCIA, NÃO reprovado)
    # a3: 2 presenças, 2 faltas -> depois mais 1 aula para ficar < 75%
    datas = ["2026-08-03", "2026-08-10", "2026-08-17", "2026-08-24"]
    for idx, data_aula in enumerate(datas):
        r = client.post(
            f"/api/diario/turmas/{tid}/frequencias",
            json={
                "data_aula": data_aula,
                "quantidade_aulas": 2,
                "chamadas": [
                    {"aluno_matricula": a1, "presente": True},
                    {"aluno_matricula": a2, "presente": idx < 3},
                    {"aluno_matricula": a3, "presente": idx < 2},
                ],
            },
            headers=h_prof,
        )
        assert r.status_code == 200

    res_map = {item["aluno_matricula"]: item for item in r.json()["resultados"]}
    assert res_map[a1]["percentual_frequencia"] == 100.0
    assert res_map[a1]["alerta_frequencia"] == "REGULAR"
    assert res_map[a2]["percentual_frequencia"] == 75.0
    assert res_map[a2]["alerta_frequencia"] == "ALERTA_FREQUENCIA"
    assert res_map[a3]["percentual_frequencia"] == 50.0
    assert res_map[a3]["alerta_frequencia"] == "LIMITE_FALTAS_ATINGIDO"

    # Atualização idempotente na mesma data não duplica total_aulas
    r_idemp = client.post(
        f"/api/diario/turmas/{tid}/frequencias",
        json={
            "data_aula": "2026-08-24",
            "quantidade_aulas": 2,
            "chamadas": [{"aluno_matricula": a3, "presente": False, "justificativa": "Sem atestado"}],
        },
        headers=h_prof,
    )
    assert r_idemp.status_code == 200
    assert r_idemp.json()["resultados"][0]["total_aulas"] == 8


def test_fechamento_consolida_situacoes_e_reabertura_controlada(
    contexto: dict[str, Any],
) -> None:
    client = contexto["client"]
    h_prof = auth_headers(contexto["tokens"]["prof_carlos"])
    h_sec = auth_headers(contexto["tokens"]["secretaria"])
    tid = contexto["turma_carlos"]
    a1, a2, a3 = contexto["alunos"]

    # Notas: a1 = 8.0 (aprovado), a2 = 4.5 (reprovado por nota), a3 = 9.5 (mas 50% freq -> reprovado por falta)
    r_notas = client.post(
        f"/api/diario/turmas/{tid}/notas",
        json={
            "lancamentos": [
                {"aluno_matricula": a1, "etapa": "FINAL", "nota": 8.0},
                {"aluno_matricula": a2, "etapa": "FINAL", "nota": 4.5},
                {"aluno_matricula": a3, "etapa": "FINAL", "nota": 9.5},
            ]
        },
        headers=h_prof,
    )
    assert r_notas.status_code == 200

    for idx, data_aula in enumerate(["2026-09-01", "2026-09-08"]):
        r_freq = client.post(
            f"/api/diario/turmas/{tid}/frequencias",
            json={
                "data_aula": data_aula,
                "quantidade_aulas": 2,
                "chamadas": [
                    {"aluno_matricula": a1, "presente": True},
                    {"aluno_matricula": a2, "presente": True},
                    {"aluno_matricula": a3, "presente": idx == 0},  # 50% presença
                ],
            },
            headers=h_prof,
        )
        assert r_freq.status_code == 200

    r_fechar = client.post(f"/api/diario/turmas/{tid}/fechar", headers=h_prof)
    assert r_fechar.status_code == 200
    fech = r_fechar.json()
    assert fech["status_turma"] == "ENCERRADA"
    sit_map = {a["aluno_matricula"]: a["situacao_final"] for a in fech["alunos"]}
    assert sit_map[a1] == "APROVADO"
    assert sit_map[a2] == "REPROVADO_POR_NOTA"
    assert sit_map[a3] == "REPROVADO_POR_FALTA"

    # Pós-fechamento bloqueia notas e frequências (409)
    assert (
        client.post(
            f"/api/diario/turmas/{tid}/notas",
            json={"lancamentos": [{"aluno_matricula": a1, "etapa": "FINAL", "nota": 9.0}]},
            headers=h_prof,
        ).status_code
        == 409
    )

    # Professor não pode reabrir (403); Secretaria pode reabrir (200)
    assert (
        client.post(
            f"/api/diario/turmas/{tid}/reabrir",
            json={"justificativa": "Retificação solicitada"},
            headers=h_prof,
        ).status_code
        == 403
    )
    r_reabrir = client.post(
        f"/api/diario/turmas/{tid}/reabrir",
        json={"justificativa": "Retificação autorizada pelo colegiado"},
        headers=h_sec,
    )
    assert r_reabrir.status_code == 200
    assert r_reabrir.json()["status_atual"] == "ABERTA"
