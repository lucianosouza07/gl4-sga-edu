"""Testes da US2: Efetivação transacional, regras curriculares, financeiro e concorrência (SGA-28)."""

from concurrent.futures import ThreadPoolExecutor
from typing import Any
from .conftest import auth_headers


def test_confirmar_rematricula_valida_horarios_contiguos_e_correquisito_simultaneo(
    contexto: dict[str, Any],
) -> None:
    client = contexto["client"]
    repo = contexto["repo"]
    headers = auth_headers(contexto["tokens"]["aluno_regular"])
    t = contexto["turmas"]

    # ed_seg (Seg 19:00-20:40), bd_seg_contiguo (Seg 20:40-22:20 - contíguo SEM choque!),
    # lab_bd_ter (Ter 19:00-20:40 - correquisito D4 incluído simultaneamente!)
    lote = [t["ed_seg"], t["bd_seg_contiguo"], t["lab_bd_ter"]]
    vagas_antes = {
        tid: info["vagas_ocupadas"]
        for tid, info in repo.buscar_turmas_por_ids(lote).items()
    }

    resp = client.post(
        "/api/matriculas/confirmar",
        json={
            "periodo_letivo_id": contexto["periodo_aberto_id"],
            "tipo_operacao": "REMATRICULA",
            "turmas_ids": lote,
            "emitir_comprovante": True,
        },
        headers=headers,
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "CONFIRMADA"
    assert len(body["matriculas_efetivadas"]) == 3
    assert body["carga_horaria_total_periodo"] == 150  # 60 + 60 + 30
    assert body["comprovante"] is not None
    assert body["comprovante"]["codigo_verificacao"].startswith("MAT-2026-")
    assert len(body["comprovante"]["hash_sha256"]) == 64

    vagas_depois = {
        tid: info["vagas_ocupadas"]
        for tid, info in repo.buscar_turmas_por_ids(lote).items()
    }
    for tid in lote:
        assert vagas_depois[tid] == vagas_antes[tid] + 1


def test_prerequisito_satisfeito_por_equivalencia_ativa(contexto: dict[str, Any]) -> None:
    """Estudante aprovado em SI101E (equivalente ativa de SI101) pode cursar SI201."""
    client = contexto["client"]
    headers = auth_headers(contexto["tokens"]["aluno_equiv"])
    t = contexto["turmas"]

    resp = client.post(
        "/api/matriculas/confirmar",
        json={
            "periodo_letivo_id": contexto["periodo_aberto_id"],
            "tipo_operacao": "REMATRICULA",
            "turmas_ids": [t["ed_seg"]],
        },
        headers=headers,
    )
    assert resp.status_code == 201
    assert resp.json()["matriculas_efetivadas"][0]["disciplina_codigo"] == "SI201"


def test_matricula_inicial_sem_contrato_anterior_nao_sofre_falso_bloqueio(
    contexto: dict[str, Any],
) -> None:
    client = contexto["client"]
    headers = auth_headers(contexto["tokens"]["aluno_ingressante"])
    t = contexto["turmas"]

    resp = client.post(
        "/api/matriculas/confirmar",
        json={
            "periodo_letivo_id": contexto["periodo_aberto_id"],
            "tipo_operacao": "MATRICULA_INICIAL",
            "turmas_ids": [t["algoritmos"]],
        },
        headers=headers,
    )
    assert resp.status_code == 201
    assert resp.json()["tipo_operacao"] == "MATRICULA_INICIAL"


def test_lote_parcialmente_invalido_rejeita_atomicamente_sem_gravacao_parcial(
    contexto: dict[str, Any],
) -> None:
    """Se 1 turma do lote viola regra (pré-requisito), nenhuma turma é gravada."""
    client = contexto["client"]
    repo = contexto["repo"]
    headers = auth_headers(contexto["tokens"]["aluno_regular"])
    t = contexto["turmas"]

    vagas_bd_antes = repo.buscar_turmas_por_ids([t["bd_seg_contiguo"]])[
        t["bd_seg_contiguo"]
    ]["vagas_ocupadas"]

    # bd_seg_contiguo é válida, mas eng_soft exige SI201 (pré-requisito pendente)
    resp = client.post(
        "/api/matriculas/confirmar",
        json={
            "periodo_letivo_id": contexto["periodo_aberto_id"],
            "tipo_operacao": "REMATRICULA",
            "turmas_ids": [t["bd_seg_contiguo"], t["eng_soft"]],
        },
        headers=headers,
    )
    assert resp.status_code == 422
    detalhes = resp.json()["detail"]
    avaliadas = {item["turma_id"]: item for item in detalhes["turmas_avaliadas"]}
    assert "PREREQUISITO_PENDENTE" in [
        i["codigo"] for i in avaliadas[t["eng_soft"]]["impedimentos"]
    ]

    # Confirma rollback completo (0 gravação parcial)
    vagas_bd_depois = repo.buscar_turmas_por_ids([t["bd_seg_contiguo"]])[
        t["bd_seg_contiguo"]
    ]["vagas_ocupadas"]
    assert vagas_bd_depois == vagas_bd_antes
    grade = client.get(
        "/api/matriculas/grade",
        params={"periodo_letivo_id": contexto["periodo_aberto_id"]},
        headers=headers,
    ).json()
    assert grade["total_turmas_ativas"] == 0


def test_bloqueios_duplicidade_fora_da_matriz_turma_fechada_periodo_e_aluno_trancado(
    contexto: dict[str, Any],
) -> None:
    client = contexto["client"]
    headers = auth_headers(contexto["tokens"]["aluno_regular"])
    t = contexto["turmas"]

    # 1. ID repetido no lote
    r_dup_id = client.post(
        "/api/matriculas/confirmar",
        json={
            "periodo_letivo_id": contexto["periodo_aberto_id"],
            "tipo_operacao": "REMATRICULA",
            "turmas_ids": [t["ed_seg"], t["ed_seg"]],
        },
        headers=headers,
    )
    assert r_dup_id.status_code == 422

    # 2. Duas turmas distintas da mesma disciplina no mesmo lote
    r_dup_disc = client.post(
        "/api/matriculas/confirmar",
        json={
            "periodo_letivo_id": contexto["periodo_aberto_id"],
            "tipo_operacao": "REMATRICULA",
            "turmas_ids": [t["ed_seg"], t["ed_qua"]],
        },
        headers=headers,
    )
    assert r_dup_disc.status_code == 422

    # 3. Turma fora da matriz curricular do curso do aluno
    r_fora = client.post(
        "/api/matriculas/confirmar",
        json={
            "periodo_letivo_id": contexto["periodo_aberto_id"],
            "tipo_operacao": "REMATRICULA",
            "turmas_ids": [t["fora_matriz_adm"]],
        },
        headers=headers,
    )
    assert r_fora.status_code == 422

    # 4. Turma fechada
    r_fechada = client.post(
        "/api/matriculas/confirmar",
        json={
            "periodo_letivo_id": contexto["periodo_aberto_id"],
            "tipo_operacao": "REMATRICULA",
            "turmas_ids": [t["fechada"]],
        },
        headers=headers,
    )
    assert r_fechada.status_code == 422

    # 5. Período encerrado
    r_periodo = client.post(
        "/api/matriculas/confirmar",
        json={
            "periodo_letivo_id": contexto["periodo_encerrado_id"],
            "tipo_operacao": "REMATRICULA",
            "turmas_ids": [t["ed_seg"]],
        },
        headers=headers,
    )
    assert r_periodo.status_code == 422

    # 6. Aluno com status TRANCADO
    r_trancado = client.post(
        "/api/matriculas/confirmar",
        json={
            "periodo_letivo_id": contexto["periodo_aberto_id"],
            "tipo_operacao": "REMATRICULA",
            "turmas_ids": [t["algoritmos"]],
        },
        headers=auth_headers(contexto["tokens"]["aluno_trancado"]),
    )
    assert r_trancado.status_code == 422
    assert any(
        imp["codigo"] == "ALUNO_INATIVO"
        for imp in r_trancado.json()["detail"]["impedimentos_gerais"]
    )


def test_rematricula_bloqueada_por_inadimplencia_e_liberada_apos_desbloqueio(
    contexto: dict[str, Any],
) -> None:
    client = contexto["client"]
    repo = contexto["repo"]
    headers = auth_headers(contexto["tokens"]["aluno_inadimplente"])
    t = contexto["turmas"]

    # Bloqueio enquanto inadimplente
    r_bloq = client.post(
        "/api/matriculas/confirmar",
        json={
            "periodo_letivo_id": contexto["periodo_aberto_id"],
            "tipo_operacao": "REMATRICULA",
            "turmas_ids": [t["ed_seg"]],
        },
        headers=headers,
    )
    assert r_bloq.status_code == 422
    detail = r_bloq.json()["detail"]
    assert any(i["codigo"] == "PENDENCIA_FINANCEIRA" for i in detail["impedimentos_gerais"])
    assert len(detail["situacao_financeira"]["pendencias"]) >= 1
    # Garante que dados bancários sensíveis não vazam no diagnóstico
    raw_texto = str(detail)
    assert "34191.79001" not in raw_texto
    assert "chave-secreta" not in raw_texto

    # Setor financeiro registra desbloqueio do contrato
    conn = repo._conectar()
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "UPDATE ContratoFinanceiro SET situacao_adimplencia = 'DESBLOQUEADO' WHERE id_contrato = 3"
        )
        conn.execute("COMMIT")
    finally:
        conn.close()

    # Nova tentativa agora passa com 201
    r_ok = client.post(
        "/api/matriculas/confirmar",
        json={
            "periodo_letivo_id": contexto["periodo_aberto_id"],
            "tipo_operacao": "REMATRICULA",
            "turmas_ids": [t["ed_seg"]],
        },
        headers=headers,
    )
    assert r_ok.status_code == 201


def test_concorrencia_ultima_vaga_impede_superlotacao(contexto: dict[str, Any]) -> None:
    """Dois estudantes disputam simultaneamente a última vaga de SI202-20262-ULT."""
    client = contexto["client"]
    repo = contexto["repo"]
    turma_ult = contexto["turmas"]["ultima_vaga"]

    def tentar_matricular(token_key: str) -> int:
        resp = client.post(
            "/api/matriculas/confirmar",
            json={
                "periodo_letivo_id": contexto["periodo_aberto_id"],
                "tipo_operacao": "REMATRICULA",
                "turmas_ids": [turma_ult],
                "emitir_comprovante": False,
            },
            headers=auth_headers(contexto["tokens"][token_key]),
        )
        return resp.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(tentar_matricular, "aluno_regular")
        f2 = pool.submit(tentar_matricular, "aluno_equiv")
        codigos = sorted([f1.result(), f2.result()])

    assert codigos == [201, 409]
    turma_estado = repo.buscar_turmas_por_ids([turma_ult])[turma_ult]
    assert turma_estado["vagas_ocupadas"] == 1
    assert turma_estado["vagas_ocupadas"] <= turma_estado["vagas_totais"]


def test_confirmar_bloqueia_choque_horario_intra_lote_e_contra_turma_ja_cursando(
    contexto: dict[str, Any],
) -> None:
    client = contexto["client"]
    repo = contexto["repo"]
    headers = auth_headers(contexto["tokens"]["aluno_regular"])
    t = contexto["turmas"]

    # 1. Sobreposição parcial no mesmo lote: ed_seg (Seg 19:00-20:40) vs lab_bd_choque (Seg 20:00-21:40)
    # Incluímos bd_seg_contiguo (D4) para satisfazer o correquisito de lab_bd_choque (D5) e isolar CHOQUE_HORARIO
    vagas_ed_antes = repo.buscar_turmas_por_ids([t["ed_seg"]])[t["ed_seg"]]["vagas_ocupadas"]
    r_lote = client.post(
        "/api/matriculas/confirmar",
        json={
            "periodo_letivo_id": contexto["periodo_aberto_id"],
            "tipo_operacao": "REMATRICULA",
            "turmas_ids": [t["ed_seg"], t["bd_seg_contiguo"], t["lab_bd_choque"]],
        },
        headers=headers,
    )
    assert r_lote.status_code == 422
    avaliadas_lote = {
        item["turma_id"]: [i["codigo"] for i in item["impedimentos"]]
        for item in r_lote.json()["detail"]["turmas_avaliadas"]
    }
    assert "CHOQUE_HORARIO" in avaliadas_lote[t["ed_seg"]]
    assert "CHOQUE_HORARIO" in avaliadas_lote[t["lab_bd_choque"]]
    assert repo.buscar_turmas_por_ids([t["ed_seg"]])[t["ed_seg"]]["vagas_ocupadas"] == vagas_ed_antes

    # 2. Efetiva primeiro ed_seg + bd_seg_contiguo (contíguos, sem choque) e tenta depois incluir lab_bd_choque
    r_ok = client.post(
        "/api/matriculas/confirmar",
        json={
            "periodo_letivo_id": contexto["periodo_aberto_id"],
            "tipo_operacao": "REMATRICULA",
            "turmas_ids": [t["ed_seg"], t["bd_seg_contiguo"]],
        },
        headers=headers,
    )
    assert r_ok.status_code == 201

    r_contra_ativa = client.post(
        "/api/matriculas/confirmar",
        json={
            "periodo_letivo_id": contexto["periodo_aberto_id"],
            "tipo_operacao": "REMATRICULA",
            "turmas_ids": [t["lab_bd_choque"]],
        },
        headers=headers,
    )
    assert r_contra_ativa.status_code == 422
    avaliadas_ativa = {
        item["turma_id"]: [i["codigo"] for i in item["impedimentos"]]
        for item in r_contra_ativa.json()["detail"]["turmas_avaliadas"]
    }
    assert "CHOQUE_HORARIO" in avaliadas_ativa[t["lab_bd_choque"]]
