"""Testes da US5: Governança RBAC, isolamento discente e auditoria LGPD (SGA-28)."""

from typing import Any
from .conftest import auth_headers


def test_rbac_bloqueia_anonimo_expirado_inativo_e_perfis_nao_autorizados(
    contexto: dict[str, Any],
) -> None:
    client = contexto["client"]
    p_aberto = contexto["periodo_aberto_id"]
    t = contexto["turmas"]

    rotas_privadas = [
        ("GET", "/api/matriculas/oferta", {"params": {"periodo_letivo_id": p_aberto}}),
        (
            "POST",
            "/api/matriculas/validar",
            {"json": {"periodo_letivo_id": p_aberto, "turmas_ids": [t["ed_seg"]]}},
        ),
        (
            "POST",
            "/api/matriculas/confirmar",
            {"json": {"periodo_letivo_id": p_aberto, "turmas_ids": [t["ed_seg"]]}},
        ),
        ("GET", "/api/matriculas/grade", {"params": {"periodo_letivo_id": p_aberto}}),
        ("POST", "/api/matriculas/1/cancelar", {}),
        ("POST", "/api/matriculas/comprovantes", {"json": {"periodo_letivo_id": p_aberto}}),
        ("GET", "/api/matriculas/comprovantes", {}),
        ("GET", "/api/matriculas/auditoria", {}),
    ]

    for metodo, url, kwargs in rotas_privadas:
        # Sem autenticação -> 401
        r_anon = client.request(metodo, url, **kwargs)
        assert r_anon.status_code == 401, f"{metodo} {url} deveria exigir auth"

        # Token expirado -> 401
        r_exp = client.request(
            metodo, url, headers=auth_headers(contexto["tokens"]["expirado"]), **kwargs
        )
        assert r_exp.status_code == 401

        # Conta inativa -> 403
        r_inat = client.request(
            metodo,
            url,
            headers=auth_headers(contexto["tokens"]["conta_inativa"]),
            **kwargs,
        )
        assert r_inat.status_code == 403

        # Perfis Professor e Financeiro -> 403
        for perfil_proibido in ("professor", "financeiro"):
            r_prof = client.request(
                metodo,
                url,
                headers=auth_headers(contexto["tokens"][perfil_proibido]),
                **kwargs,
            )
            assert r_prof.status_code == 403


def test_isolamento_discente_impede_aluno_operar_sobre_terceiro(
    contexto: dict[str, Any],
) -> None:
    client = contexto["client"]
    p_aberto = contexto["periodo_aberto_id"]
    t = contexto["turmas"]
    outro_aluno = contexto["aluno_equiv"]
    headers_a1 = auth_headers(contexto["tokens"]["aluno_regular"])
    headers_a2 = auth_headers(contexto["tokens"]["aluno_equiv"])

    # Aluno 2 efetiva uma matrícula própria
    r_m2 = client.post(
        "/api/matriculas/confirmar",
        json={"periodo_letivo_id": p_aberto, "turmas_ids": [t["ed_seg"]]},
        headers=headers_a2,
    )
    assert r_m2.status_code == 201
    id_mat_a2 = r_m2.json()["matriculas_efetivadas"][0]["id_matricula_turma"]

    # Aluno 1 tenta consultar oferta, validar, confirmar, ver grade, cancelar, emitir e listar de Aluno 2 -> 403 em TODAS
    assert (
        client.get(
            "/api/matriculas/oferta",
            params={"periodo_letivo_id": p_aberto, "aluno_matricula": outro_aluno},
            headers=headers_a1,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/matriculas/validar",
            json={
                "aluno_matricula": outro_aluno,
                "periodo_letivo_id": p_aberto,
                "turmas_ids": [t["bd_seg_contiguo"]],
            },
            headers=headers_a1,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/matriculas/confirmar",
            json={
                "aluno_matricula": outro_aluno,
                "periodo_letivo_id": p_aberto,
                "turmas_ids": [t["bd_seg_contiguo"]],
            },
            headers=headers_a1,
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/matriculas/grade",
            params={"periodo_letivo_id": p_aberto, "aluno_matricula": outro_aluno},
            headers=headers_a1,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/matriculas/{id_mat_a2}/cancelar",
            headers=headers_a1,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/matriculas/comprovantes",
            json={"aluno_matricula": outro_aluno, "periodo_letivo_id": p_aberto},
            headers=headers_a1,
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/matriculas/comprovantes",
            params={"aluno_matricula": outro_aluno},
            headers=headers_a1,
        ).status_code
        == 403
    )
    # Aluno também não pode acessar trilha de auditoria
    assert client.get("/api/matriculas/auditoria", headers=headers_a1).status_code == 403


def test_operacao_assistida_secretaria_admin_e_auditoria_higienizada_lgpd(
    contexto: dict[str, Any],
) -> None:
    client = contexto["client"]
    p_aberto = contexto["periodo_aberto_id"]
    t = contexto["turmas"]
    h_sec = auth_headers(contexto["tokens"]["secretaria"])
    h_adm = auth_headers(contexto["tokens"]["admin"])

    # Operador sem aluno_matricula -> 422
    r_sem_mat = client.get(
        "/api/matriculas/oferta",
        params={"periodo_letivo_id": p_aberto},
        headers=h_sec,
    )
    assert r_sem_mat.status_code == 422

    # Secretaria realiza matrícula assistida para aluno_regular com IP encaminhado
    r_conf = client.post(
        "/api/matriculas/confirmar",
        json={
            "aluno_matricula": contexto["aluno_regular"],
            "periodo_letivo_id": p_aberto,
            "tipo_operacao": "REMATRICULA",
            "turmas_ids": [t["ed_seg"]],
            "emitir_comprovante": True,
        },
        headers={**h_sec, "X-Forwarded-For": "203.0.113.45"},
    )
    assert r_conf.status_code == 201
    id_mat = r_conf.json()["matriculas_efetivadas"][0]["id_matricula_turma"]

    # Admin cancela a matrícula assistidamente
    r_canc = client.post(
        f"/api/matriculas/{id_mat}/cancelar",
        json={"motivo": "Ajuste administrativo solicitado via protocolo"},
        headers={**h_adm, "X-Forwarded-For": "198.51.100.12"},
    )
    assert r_canc.status_code == 200

    # Consulta trilha de auditoria via Admin
    r_aud = client.get("/api/matriculas/auditoria", headers=h_adm)
    assert r_aud.status_code == 200
    aud = r_aud.json()
    assert aud["total"] == 3  # REMATRICULA_CONFIRMADA + COMPROVANTE_MATRICULA_EMITIDO + MATRICULA_TURMA_CANCELADA

    acoes = [ev["acao"] for ev in aud["eventos"]]
    assert acoes[0] == "MATRICULA_TURMA_CANCELADA"  # Mais recente primeiro
    assert "REMATRICULA_CONFIRMADA" in acoes
    assert "COMPROVANTE_MATRICULA_EMITIDO" in acoes

    # Confirma IPs registrados e ausência total de dados sensíveis LGPD
    ips = {ev["ip_origem"] for ev in aud["eventos"]}
    assert "203.0.113.45" in ips
    assert "198.51.100.12" in ips

    texto_auditoria = str(aud)
    for dado_sensivel in (
        "12345678901",
        "ana.lima@email.com",
        "11988881111",
        "2002-05-10",
        "aluno.regular@sga.edu",
        "$2b$12$hash",
    ):
        assert dado_sensivel not in texto_auditoria

    # Filtro por ação na auditoria
    r_aud_filt = client.get(
        "/api/matriculas/auditoria",
        params={"acao": "MATRICULA_TURMA_CANCELADA"},
        headers=h_sec,
    )
    assert r_aud_filt.status_code == 200
    assert r_aud_filt.json()["total"] == 1
