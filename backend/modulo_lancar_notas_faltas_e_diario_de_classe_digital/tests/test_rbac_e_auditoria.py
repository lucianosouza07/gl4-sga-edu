"""Testes da US5: RBAC, isolamento docente e auditoria LGPD (SGA-32)."""

from typing import Any
from .conftest import auth_headers


def test_rbac_bloqueia_anonimo_expirado_inativo_e_perfis_sem_permissao(
    contexto: dict[str, Any],
) -> None:
    client = contexto["client"]
    tid = contexto["turma_carlos"]
    a1 = contexto["alunos"][0]

    rotas = [
        ("GET", "/api/diario/turmas", {}),
        ("GET", f"/api/diario/turmas/{tid}", {}),
        ("POST", f"/api/diario/turmas/{tid}/notas", {"json": {"lancamentos": [{"aluno_matricula": a1, "etapa": "N1", "nota": 7.0}]}}),
        ("POST", f"/api/diario/turmas/{tid}/frequencias", {"json": {"data_aula": "2026-08-03", "chamadas": [{"aluno_matricula": a1, "presente": True}]}}),
        ("POST", f"/api/diario/turmas/{tid}/fechar", {}),
        ("POST", f"/api/diario/turmas/{tid}/reabrir", {"json": {"justificativa": "Justificativa válida"}}),
        ("GET", "/api/diario/auditoria", {}),
    ]

    for metodo, url, kwargs in rotas:
        assert client.request(metodo, url, **kwargs).status_code == 401
        assert client.request(metodo, url, headers=auth_headers(contexto["tokens"]["expirado"]), **kwargs).status_code == 401
        assert client.request(metodo, url, headers=auth_headers(contexto["tokens"]["prof_inativo"]), **kwargs).status_code == 403
        for perfil in ("aluno", "financeiro"):
            assert client.request(metodo, url, headers=auth_headers(contexto["tokens"][perfil]), **kwargs).status_code == 403


def test_isolamento_docente_impede_acesso_a_turma_de_terceiro_e_auditoria_lgpd(
    contexto: dict[str, Any],
) -> None:
    client = contexto["client"]
    h_marina = auth_headers(contexto["tokens"]["prof_marina"])
    h_carlos = auth_headers(contexto["tokens"]["prof_carlos"])
    h_admin = auth_headers(contexto["tokens"]["admin"])
    tid_carlos = contexto["turma_carlos"]
    a1 = contexto["alunos"][0]

    # Profa. Marina não pode consultar nem operar a turma de Prof. Carlos
    assert client.get(f"/api/diario/turmas/{tid_carlos}", headers=h_marina).status_code == 403
    assert client.post(f"/api/diario/turmas/{tid_carlos}/notas", json={"lancamentos": [{"aluno_matricula": a1, "etapa": "N1", "nota": 7.0}]}, headers=h_marina).status_code == 403
    assert client.post(f"/api/diario/turmas/{tid_carlos}/frequencias", json={"data_aula": "2026-08-03", "chamadas": [{"aluno_matricula": a1, "presente": True}]}, headers=h_marina).status_code == 403
    assert client.post(f"/api/diario/turmas/{tid_carlos}/fechar", headers=h_marina).status_code == 403

    # Prof. Carlos lança nota e Admin consulta auditoria
    assert client.post(
        f"/api/diario/turmas/{tid_carlos}/notas",
        json={"lancamentos": [{"aluno_matricula": a1, "etapa": "N1", "nota": 8.5}]},
        headers={**h_carlos, "X-Forwarded-For": "203.0.113.88"},
    ).status_code == 200

    assert client.get("/api/diario/auditoria", headers=h_carlos).status_code == 403
    r_aud = client.get("/api/diario/auditoria", headers=h_admin)
    assert r_aud.status_code == 200
    aud = r_aud.json()
    assert aud["total"] == 1
    assert aud["eventos"][0]["ip_origem"] == "203.0.113.88"
    texto_aud = str(aud)
    for sensivel in ("12345678901", "ana@email.com", "11988880001", "11122233344", "carlos@sga.edu"):
        assert sensivel not in texto_aud
