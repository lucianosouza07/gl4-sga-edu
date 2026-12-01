"""Testes das US1, US2 e US3: Plano de ensino, CRUD de materiais e consulta discente (SGA-34)."""

from typing import Any
from .conftest import auth_headers


def test_plano_ensino_rascunho_publicacao_e_consulta_discente(contexto: dict[str, Any]) -> None:
    client = contexto["client"]
    tid = contexto["turma_carlos"]
    h_prof = auth_headers(contexto["tokens"]["prof_carlos"])
    h_aluno = auth_headers(contexto["tokens"]["aluno_matriculado"])

    # Salva plano como RASCUNHO -> professor vê, aluno recebe 404
    r_rasc = client.put(
        f"/api/planos-materiais/turmas/{tid}/plano",
        json={
            "objetivos": "Compreender estruturas de dados lineares e árvores.",
            "metodologia": "Aulas expositivas e práticas em laboratório.",
            "criterios_avaliacao": "Duas provas e trabalhos práticos.",
            "bibliografia": "Cormen et al. Algoritmos.",
            "status_aprovacao": "RASCUNHO",
        },
        headers=h_prof,
    )
    assert r_rasc.status_code == 200
    assert client.get(f"/api/planos-materiais/turmas/{tid}/plano", headers=h_prof).status_code == 200
    assert client.get(f"/api/planos-materiais/turmas/{tid}/plano", headers=h_aluno).status_code == 404

    # Atualiza idempotentemente para PUBLICADO -> aluno passa a visualizar
    r_pub = client.put(
        f"/api/planos-materiais/turmas/{tid}/plano",
        json={
            "objetivos": "Compreender estruturas de dados lineares, árvores e grafos.",
            "metodologia": "Aulas expositivas e práticas em laboratório.",
            "criterios_avaliacao": "Duas provas e trabalhos práticos.",
            "bibliografia": "Cormen et al. Algoritmos.",
            "status_aprovacao": "PUBLICADO",
        },
        headers=h_prof,
    )
    assert r_pub.status_code == 200
    r_get_aluno = client.get(f"/api/planos-materiais/turmas/{tid}/plano", headers=h_aluno)
    assert r_get_aluno.status_code == 200
    assert "grafos" in r_get_aluno.json()["objetivos"]


def test_crud_materiais_e_consulta_discente(contexto: dict[str, Any]) -> None:
    client = contexto["client"]
    tid = contexto["turma_carlos"]
    h_prof = auth_headers(contexto["tokens"]["prof_carlos"])
    h_aluno = auth_headers(contexto["tokens"]["aluno_matriculado"])

    r_post = client.post(
        f"/api/planos-materiais/turmas/{tid}/materiais",
        json={"titulo": "Slides Aula 01", "descricao": "Introdução", "url_recurso": "https://cdn.sga.edu/aula01.pdf"},
        headers=h_prof,
    )
    assert r_post.status_code == 201
    mid = r_post.json()["id_material"]

    r_list = client.get(f"/api/planos-materiais/turmas/{tid}/materiais", headers=h_aluno)
    assert r_list.status_code == 200
    assert r_list.json()["total"] == 1

    r_put = client.put(
        f"/api/planos-materiais/turmas/{tid}/materiais/{mid}",
        json={"titulo": "Slides Aula 01 (Revisado)", "descricao": "Atualizado", "url_recurso": "https://cdn.sga.edu/aula01-v2.pdf"},
        headers=h_prof,
    )
    assert r_put.status_code == 200
    assert r_put.json()["titulo"] == "Slides Aula 01 (Revisado)"

    r_del = client.delete(f"/api/planos-materiais/turmas/{tid}/materiais/{mid}", headers=h_prof)
    assert r_del.status_code == 200
    assert r_del.json()["removido"] is True
    assert client.get(f"/api/planos-materiais/turmas/{tid}/materiais", headers=h_aluno).json()["total"] == 0
