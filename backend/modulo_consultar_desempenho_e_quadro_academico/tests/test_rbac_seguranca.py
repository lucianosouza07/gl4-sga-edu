from fastapi.testclient import TestClient


def test_acesso_sem_autenticacao_retorna_401(client: TestClient) -> None:
    resp = client.get("/api/v1/academico/estudantes/alu-1/desempenho")
    assert resp.status_code == 401


def test_estudante_nao_pode_consultar_outro_estudante(client: TestClient) -> None:
    resp = client.get(
        "/api/v1/academico/estudantes/alu-1/desempenho",
        headers={"x-user-id": "alu-2", "x-user-role": "ESTUDANTE"},
    )
    assert resp.status_code == 403


def test_docente_vinculado_pode_consultar(client: TestClient) -> None:
    resp = client.get(
        "/api/v1/academico/estudantes/alu-1/quadro-academico",
        headers={"x-user-id": "doc-1", "x-user-role": "DOCENTE"},
    )
    assert resp.status_code == 200


def test_docente_sem_vinculo_recebe_403(client: TestClient) -> None:
    resp = client.get(
        "/api/v1/academico/estudantes/alu-1/quadro-academico",
        headers={"x-user-id": "doc-999", "x-user-role": "DOCENTE"},
    )
    assert resp.status_code == 403
