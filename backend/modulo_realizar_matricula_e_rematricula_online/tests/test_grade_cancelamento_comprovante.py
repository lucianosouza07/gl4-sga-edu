"""Testes das US3 e US4: Comprovante digital/QR Code, grade, cancelamento e reinscrição (SGA-28)."""

from typing import Any
from .conftest import auth_headers


def test_comprovante_digital_validacao_publica_e_reemissao(
    contexto: dict[str, Any],
) -> None:
    client = contexto["client"]
    headers = auth_headers(contexto["tokens"]["aluno_regular"])
    t = contexto["turmas"]

    # Sem matrículas ativas, emissão sob demanda retorna 422
    r_vazio = client.post(
        "/api/matriculas/comprovantes",
        json={"periodo_letivo_id": contexto["periodo_aberto_id"]},
        headers=headers,
    )
    assert r_vazio.status_code == 422

    # Confirma matrícula com emissão automática
    r_conf = client.post(
        "/api/matriculas/confirmar",
        json={
            "periodo_letivo_id": contexto["periodo_aberto_id"],
            "tipo_operacao": "REMATRICULA",
            "turmas_ids": [t["ed_seg"], t["bd_seg_contiguo"]],
            "emitir_comprovante": True,
        },
        headers=headers,
    )
    assert r_conf.status_code == 201
    codigo = r_conf.json()["comprovante"]["codigo_verificacao"]
    url_qr = r_conf.json()["comprovante"]["url_validacao_qrcode"]
    assert url_qr == f"/api/matriculas/comprovantes/validar/{codigo}"

    # Validação pública SEM autenticação
    r_pub = client.get(url_qr)
    assert r_pub.status_code == 200
    pub = r_pub.json()
    assert pub["valido"] is True
    assert pub["integridade_verificada"] is True
    assert pub["aluno_matricula"] == contexto["aluno_regular"]
    assert pub["total_turmas"] == 2
    assert pub["carga_horaria_total"] == 120
    # Minimização LGPD no comprovante público
    pub_texto = str(pub)
    assert "12345678901" not in pub_texto
    assert "ana.lima@email.com" not in pub_texto
    assert "11988881111" not in pub_texto

    # Código inexistente -> 404
    r_invalido = client.get("/api/matriculas/comprovantes/validar/MAT-2026-INEXISTENTE")
    assert r_invalido.status_code == 404

    # Emissão sob demanda e listagem
    r_re = client.post(
        "/api/matriculas/comprovantes",
        json={"periodo_letivo_id": contexto["periodo_aberto_id"]},
        headers=headers,
    )
    assert r_re.status_code == 201
    assert r_re.json()["codigo_verificacao"] != codigo
    assert len(r_re.json()["turmas"]) == 2

    r_list = client.get(
        "/api/matriculas/comprovantes",
        params={"periodo_letivo_id": contexto["periodo_aberto_id"]},
        headers=headers,
    )
    assert r_list.status_code == 200
    assert r_list.json()["total"] == 2


def test_grade_cancelamento_protecao_correquisito_e_reinscricao(
    contexto: dict[str, Any],
) -> None:
    client = contexto["client"]
    repo = contexto["repo"]
    headers = auth_headers(contexto["tokens"]["aluno_regular"])
    t = contexto["turmas"]

    # Matricula em BD (D4) e Lab BD (D5, que tem D4 como CORREQUISITO)
    r_conf = client.post(
        "/api/matriculas/confirmar",
        json={
            "periodo_letivo_id": contexto["periodo_aberto_id"],
            "tipo_operacao": "REMATRICULA",
            "turmas_ids": [t["bd_seg_contiguo"], t["lab_bd_ter"]],
        },
        headers=headers,
    )
    assert r_conf.status_code == 201

    # Consulta grade consolidada
    r_grade = client.get(
        "/api/matriculas/grade",
        params={"periodo_letivo_id": contexto["periodo_aberto_id"]},
        headers=headers,
    )
    assert r_grade.status_code == 200
    grade = r_grade.json()
    assert grade["total_turmas_ativas"] == 2
    assert grade["carga_horaria_total_ativa"] == 90

    por_tid = {m["turma_id"]: m["id_matricula_turma"] for m in grade["matriculas"]}
    id_mat_bd = por_tid[t["bd_seg_contiguo"]]
    id_mat_lab = por_tid[t["lab_bd_ter"]]

    # Tentar cancelar isoladamente BD (correquisito ativo de Lab BD) -> 409 Conflict
    r_bloq_coreq = client.post(
        f"/api/matriculas/{id_mat_bd}/cancelar",
        json={"motivo": "Teste quebra correquisito"},
        headers=headers,
    )
    assert r_bloq_coreq.status_code == 409
    assert r_bloq_coreq.json()["detail"]["codigo"] == "CORREQUISITO_DEPENDENTE"

    # Cancelar primeiro Lab BD -> sucesso e liberação de vaga
    vagas_lab_antes = repo.buscar_turmas_por_ids([t["lab_bd_ter"]])[t["lab_bd_ter"]][
        "vagas_ocupadas"
    ]
    r_cancel_lab = client.post(
        f"/api/matriculas/{id_mat_lab}/cancelar",
        json={"motivo": "Ajuste de carga horária"},
        headers=headers,
    )
    assert r_cancel_lab.status_code == 200
    assert r_cancel_lab.json()["situacao_atual"] == "CANCELADA"
    assert r_cancel_lab.json()["vagas_ocupadas_turma"] == vagas_lab_antes - 1

    # Tentar cancelar novamente a mesma matrícula -> 409
    r_dup_cancel = client.post(
        f"/api/matriculas/{id_mat_lab}/cancelar",
        headers=headers,
    )
    assert r_dup_cancel.status_code == 409

    # Agora cancelar BD (sem dependente ativo) -> sucesso
    r_cancel_bd = client.post(
        f"/api/matriculas/{id_mat_bd}/cancelar",
        headers=headers,
    )
    assert r_cancel_bd.status_code == 200

    # Grade padrão oculta canceladas; incluir_canceladas=true mostra histórico
    g_ativa = client.get(
        "/api/matriculas/grade",
        params={"periodo_letivo_id": contexto["periodo_aberto_id"]},
        headers=headers,
    ).json()
    assert g_ativa["total_turmas_ativas"] == 0
    assert len(g_ativa["matriculas"]) == 0

    g_todas = client.get(
        "/api/matriculas/grade",
        params={
            "periodo_letivo_id": contexto["periodo_aberto_id"],
            "incluir_canceladas": True,
        },
        headers=headers,
    ).json()
    assert len(g_todas["matriculas"]) == 2

    # Reinscrição limpa na turma BD previamente cancelada (reativada=True)
    r_re = client.post(
        "/api/matriculas/confirmar",
        json={
            "periodo_letivo_id": contexto["periodo_aberto_id"],
            "tipo_operacao": "REMATRICULA",
            "turmas_ids": [t["bd_seg_contiguo"]],
        },
        headers=headers,
    )
    assert r_re.status_code == 201
    assert r_re.json()["matriculas_efetivadas"][0]["reativada"] is True
    assert r_re.json()["matriculas_efetivadas"][0]["id_matricula_turma"] == id_mat_bd


def test_cancelamento_bloqueado_em_periodo_encerrado_e_para_aluno_nao_ativo(
    contexto: dict[str, Any],
) -> None:
    client = contexto["client"]
    repo = contexto["repo"]
    headers = auth_headers(contexto["tokens"]["aluno_regular"])
    t = contexto["turmas"]

    # 1. Tentativa de cancelar matrícula pertencente ao período encerrado (2026.1) -> 422
    # Inserimos um vínculo CURSANDO no período encerrado 2026.1 (turma 1) para aluno_ingressante
    conn = repo._conectar()
    try:
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute(
            """
            INSERT INTO MatriculaTurma (aluno_matricula, turma_id, data_matricula, situacao)
            VALUES (?, 1, '2026-02-10T10:00:00Z', 'CURSANDO')
            """,
            (contexto["aluno_ingressante"],),
        )
        id_mat_encerrado = int(cur.lastrowid)
        conn.execute("COMMIT")
    finally:
        conn.close()

    vagas_t1_antes = repo.buscar_turmas_por_ids([1])[1]["vagas_ocupadas"]
    r_enc = client.post(
        f"/api/matriculas/{id_mat_encerrado}/cancelar",
        headers=auth_headers(contexto["tokens"]["aluno_ingressante"]),
    )
    assert r_enc.status_code == 422
    assert repo.buscar_turmas_por_ids([1])[1]["vagas_ocupadas"] == vagas_t1_antes
    assert repo.buscar_matricula_turma_por_id(id_mat_encerrado)["situacao"] == "CURSANDO"

    # 2. Tentativa de cancelar matrícula quando estudante passa a status_academico != 'ATIVO' -> 422
    r_conf = client.post(
        "/api/matriculas/confirmar",
        json={
            "periodo_letivo_id": contexto["periodo_aberto_id"],
            "tipo_operacao": "REMATRICULA",
            "turmas_ids": [t["ed_seg"]],
        },
        headers=headers,
    )
    assert r_conf.status_code == 201
    id_mat_ativo = r_conf.json()["matriculas_efetivadas"][0]["id_matricula_turma"]
    vagas_ed_antes = repo.buscar_turmas_por_ids([t["ed_seg"]])[t["ed_seg"]]["vagas_ocupadas"]

    conn = repo._conectar()
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "UPDATE Aluno SET status_academico = 'TRANCADO' WHERE matricula = ?",
            (contexto["aluno_regular"],),
        )
        conn.execute("COMMIT")
    finally:
        conn.close()

    r_tranc = client.post(
        f"/api/matriculas/{id_mat_ativo}/cancelar",
        headers=headers,
    )
    assert r_tranc.status_code == 422
    assert repo.buscar_turmas_por_ids([t["ed_seg"]])[t["ed_seg"]]["vagas_ocupadas"] == vagas_ed_antes
    assert repo.buscar_matricula_turma_por_id(id_mat_ativo)["situacao"] == "CURSANDO"
