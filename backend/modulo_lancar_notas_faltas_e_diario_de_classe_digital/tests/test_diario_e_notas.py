"""Testes das US1 e US2: Consulta do diário e lançamento de notas com média ponderada (SGA-32)."""

from typing import Any
from .conftest import auth_headers


def test_consultar_turmas_e_diario_da_turma(contexto: dict[str, Any]) -> None:
    client = contexto["client"]
    h_prof = auth_headers(contexto["tokens"]["prof_carlos"])

    r_turmas = client.get("/api/diario/turmas", headers=h_prof)
    assert r_turmas.status_code == 200
    assert r_turmas.json()["total"] == 1
    assert r_turmas.json()["turmas"][0]["id_turma"] == contexto["turma_carlos"]

    r_diario = client.get(f"/api/diario/turmas/{contexto['turma_carlos']}", headers=h_prof)
    assert r_diario.status_code == 200
    diario = r_diario.json()
    assert diario["turma"]["codigo_turma"] == "SI201-20262-A"
    assert len(diario["alunos"]) == 3  # Não inclui aluno_cancelado


def test_lancar_e_atualizar_notas_recalcula_media_ponderada(contexto: dict[str, Any]) -> None:
    client = contexto["client"]
    h_prof = auth_headers(contexto["tokens"]["prof_carlos"])
    tid = contexto["turma_carlos"]
    a1 = contexto["alunos"][0]

    # Lança N1 (peso 2) = 8.0 e N2 (peso 3) = 5.5 -> média = (16 + 16.5)/5 = 6.5
    r1 = client.post(
        f"/api/diario/turmas/{tid}/notas",
        json={
            "lancamentos": [
                {"aluno_matricula": a1, "etapa": "N1", "nota": 8.0, "peso": 2.0},
                {"aluno_matricula": a1, "etapa": "N2", "nota": 5.5, "peso": 3.0},
            ]
        },
        headers=h_prof,
    )
    assert r1.status_code == 200
    assert r1.json()["resultados"][-1]["media_atualizada"] == 6.5

    # Atualiza N2 (idempotente) para 9.0 -> média = (16 + 27)/5 = 8.6
    r2 = client.post(
        f"/api/diario/turmas/{tid}/notas",
        json={
            "lancamentos": [
                {"aluno_matricula": a1, "etapa": "N2", "nota": 9.0, "peso": 3.0, "observacao": "Retificação"}
            ]
        },
        headers=h_prof,
    )
    assert r2.status_code == 200
    assert r2.json()["resultados"][0]["media_atualizada"] == 8.6


def test_rejeita_notas_fora_do_intervalo_peso_invalido_e_aluno_cancelado(
    contexto: dict[str, Any],
) -> None:
    client = contexto["client"]
    h_prof = auth_headers(contexto["tokens"]["prof_carlos"])
    tid = contexto["turma_carlos"]
    a1 = contexto["alunos"][0]

    assert (
        client.post(
            f"/api/diario/turmas/{tid}/notas",
            json={"lancamentos": [{"aluno_matricula": a1, "etapa": "N1", "nota": 10.5}]},
            headers=h_prof,
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/diario/turmas/{tid}/notas",
            json={"lancamentos": [{"aluno_matricula": a1, "etapa": "N1", "nota": -0.1}]},
            headers=h_prof,
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/diario/turmas/{tid}/notas",
            json={"lancamentos": [{"aluno_matricula": a1, "etapa": "N1", "nota": 7.0, "peso": 0}]},
            headers=h_prof,
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/diario/turmas/{tid}/notas",
            json={"lancamentos": [{"aluno_matricula": contexto["aluno_cancelado"], "etapa": "N1", "nota": 7.0}]},
            headers=h_prof,
        ).status_code
        == 422
    )
