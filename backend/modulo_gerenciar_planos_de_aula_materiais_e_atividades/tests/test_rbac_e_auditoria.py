"""Testes da US4: RBAC, isolamento docente/discente e auditoria LGPD (SGA-34)."""

from typing import Any
from .conftest import auth_headers


def test_rbac_bloqueia_acessos_nao_autorizados(contexto: dict[str, Any]) -> None:
    client = contexto["client"]
    tid = contexto["turma_carlos"]

    # Anônimo / expirado -> 401
    assert client.get(f"/api/planos-materiais/turmas/{tid}/materiais").status_code == 401
    assert client.get(f"/api/planos-materiais/turmas/{tid}/materiais", headers=auth_headers(contexto["tokens"]["expirado"])).status_code == 401

    # Inativo / Financeiro -> 403
    assert client.get(f"/api/planos-materiais/turmas/{tid}/materiais", headers=auth_headers(contexto["tokens"]["inativo"])).status_code == 403
    assert client.get(f"/api/planos-materiais/turmas/{tid}/materiais", headers=auth_headers(contexto["tokens"]["financeiro"])).status_code == 403

    # Outro docente -> 403
    assert client.get(f"/api/planos-materiais/turmas/{tid}/materiais", headers=auth_headers(contexto["tokens"]["prof_marina"])).status_code == 403

    # Aluno não matriculado -> 403; aluno matriculado tentando escrever -> 403
    assert client.get(f"/api/planos-materiais/turmas/{tid}/materiais", headers=auth_headers(contexto["tokens"]["aluno_nao_matriculado"])).status_code == 403
    assert (
        client.post(
            f"/api/planos-materiais/turmas/{tid}/materiais",
            json={"titulo": "Invasão", "url_recurso": "https://cdn.sga.edu/x.pdf"},
            headers=auth_headers(contexto["tokens"]["aluno_matriculado"]),
        ).status_code
        == 403
    )


def test_auditoria_lgpd_restrita_a_secretaria_e_admin(contexto: dict[str, Any]) -> None:
    client = contexto["client"]
    tid = contexto["turma_carlos"]
    h_prof = auth_headers(contexto["tokens"]["prof_carlos"])
    h_admin = auth_headers(contexto["tokens"]["admin"])

    client.post(
        f"/api/planos-materiais/turmas/{tid}/materiais",
        json={"titulo": "Lista 01", "url_recurso": "https://cdn.sga.edu/lista01.pdf"},
        headers={**h_prof, "X-Forwarded-For": "203.0.113.77"},
    )

    assert client.get("/api/planos-materiais/auditoria", headers=h_prof).status_code == 403
    r_aud = client.get("/api/planos-materiais/auditoria", headers=h_admin)
    assert r_aud.status_code == 200
    assert r_aud.json()["total"] == 1
    assert r_aud.json()["eventos"][0]["ip_origem"] == "203.0.113.77"
    assert "11122233344" not in str(r_aud.json())
