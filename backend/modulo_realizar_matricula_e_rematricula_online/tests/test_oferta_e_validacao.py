"""Testes da US1: Consulta de oferta elegível e pré-validação sem efeito colateral (SGA-28)."""

from typing import Any
from .conftest import auth_headers


def test_consultar_oferta_retorna_elegibilidade_e_filtros(contexto: dict[str, Any]) -> None:
    client = contexto["client"]
    headers = auth_headers(contexto["tokens"]["aluno_regular"])
    p_aberto = contexto["periodo_aberto_id"]

    resp = client.get(
        "/api/matriculas/oferta",
        params={"periodo_letivo_id": p_aberto, "tipo_operacao": "REMATRICULA"},
        headers=headers,
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["aluno_matricula"] == contexto["aluno_regular"]
    assert body["curso_nome"] == "Sistemas de Informação"
    assert body["situacao_financeira"]["elegivel"] is True
    assert body["total_turmas"] == 10  # Apenas turmas do curso SI no período 2

    por_codigo = {t["codigo_turma"]: t for t in body["turmas"]}
    # Não inclui turma de Administração (fora da matriz)
    assert "ADM101-20262-A" not in por_codigo

    # SI201 (Estruturas de Dados): pré-requisito SI101 cumprido -> elegível
    assert por_codigo["SI201-20262-A"]["elegivel"] is True
    assert por_codigo["SI201-20262-A"]["vagas_disponiveis"] == 20

    # SI101 (Algoritmos): já cumprida -> bloqueada por DISCIPLINA_JA_CUMPRIDA
    codigos_alg = [m["codigo"] for m in por_codigo["SI101-20262-A"]["motivos_bloqueio"]]
    assert por_codigo["SI101-20262-A"]["elegivel"] is False
    assert "DISCIPLINA_JA_CUMPRIDA" in codigos_alg

    # SI301 (Eng. Software): falta pré-requisito SI201 -> bloqueada
    codigos_eng = [m["codigo"] for m in por_codigo["SI301-20262-A"]["motivos_bloqueio"]]
    assert "PREREQUISITO_PENDENTE" in codigos_eng

    # Turma lotada e turma fechada
    assert "SEM_VAGAS" in [m["codigo"] for m in por_codigo["SI101-20262-LOT"]["motivos_bloqueio"]]
    assert "TURMA_NAO_ABERTA" in [m["codigo"] for m in por_codigo["SI101-20262-FEC"]["motivos_bloqueio"]]

    # Filtro por turno e semestre_ideal
    resp_filt = client.get(
        "/api/matriculas/oferta",
        params={
            "periodo_letivo_id": p_aberto,
            "turno": "MATUTINO",
            "semestre_ideal": 2,
        },
        headers=headers,
    )
    assert resp_filt.status_code == 200
    assert resp_filt.json()["total_turmas"] == 1
    assert resp_filt.json()["turmas"][0]["codigo_turma"] == "SI201-20262-B"


def test_pre_validacao_diagnostica_bloqueios_sem_efeito_colateral(
    contexto: dict[str, Any],
) -> None:
    client = contexto["client"]
    repo = contexto["repo"]
    headers = auth_headers(contexto["tokens"]["aluno_regular"])
    turmas = contexto["turmas"]

    vagas_antes = repo.buscar_turmas_por_ids([turmas["ed_seg"], turmas["lab_bd_choque"]])[
        turmas["ed_seg"]
    ]["vagas_ocupadas"]

    # Lote com choque parcial (19:00-20:40 vs 20:00-21:40) e correquisito ausente (D4 para D5)
    resp = client.post(
        "/api/matriculas/validar",
        json={
            "periodo_letivo_id": contexto["periodo_aberto_id"],
            "tipo_operacao": "REMATRICULA",
            "turmas_ids": [turmas["ed_seg"], turmas["lab_bd_choque"]],
        },
        headers=headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["valido"] is False
    por_tid = {t["turma_id"]: t for t in data["turmas_avaliadas"]}
    assert "CHOQUE_HORARIO" in [i["codigo"] for i in por_tid[turmas["ed_seg"]]["impedimentos"]]
    cods_lab = [i["codigo"] for i in por_tid[turmas["lab_bd_choque"]]["impedimentos"]]
    assert "CHOQUE_HORARIO" in cods_lab
    assert "CORREQUISITO_PENDENTE" in cods_lab

    # Confirma zero alteração no banco
    vagas_depois = repo.buscar_turmas_por_ids([turmas["ed_seg"]])[turmas["ed_seg"]]["vagas_ocupadas"]
    assert vagas_depois == vagas_antes
    grade = client.get(
        "/api/matriculas/grade",
        params={"periodo_letivo_id": contexto["periodo_aberto_id"]},
        headers=headers,
    )
    assert grade.json()["total_turmas_ativas"] == 0


def test_consultar_oferta_periodo_ou_aluno_inexistente_retorna_404(
    contexto: dict[str, Any],
) -> None:
    client = contexto["client"]

    resp_periodo = client.get(
        "/api/matriculas/oferta",
        params={"periodo_letivo_id": 9999},
        headers=auth_headers(contexto["tokens"]["aluno_regular"]),
    )
    assert resp_periodo.status_code == 404

    resp_aluno = client.get(
        "/api/matriculas/oferta",
        params={
            "periodo_letivo_id": contexto["periodo_aberto_id"],
            "aluno_matricula": 99999999,
        },
        headers=auth_headers(contexto["tokens"]["secretaria"]),
    )
    assert resp_aluno.status_code == 404
