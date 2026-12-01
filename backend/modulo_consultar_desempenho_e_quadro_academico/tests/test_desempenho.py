from fastapi.testclient import TestClient


def test_consultar_desempenho_estudante_sucesso(client: TestClient) -> None:
    resp = client.get(
        "/api/v1/academico/estudantes/alu-1/desempenho",
        headers={"x-user-id": "alu-1", "x-user-role": "ESTUDANTE"},
    )
    assert resp.status_code == 200
    dados = resp.json()
    assert len(dados) == 3
    assert all(item["validado"] is True for item in dados)


def test_consultar_desempenho_com_filtro_periodo_e_disciplina(client: TestClient) -> None:
    resp = client.get(
        "/api/v1/academico/estudantes/alu-1/desempenho?periodo_letivo=2026.1&disciplina_id=MAT101",
        headers={"x-user-id": "alu-1", "x-user-role": "ESTUDANTE"},
    )
    assert resp.status_code == 200
    dados = resp.json()
    assert len(dados) == 1
    assert dados[0]["disciplina_id"] == "MAT101"
    assert dados[0]["media_final"] == 8.5


def test_consultar_desempenho_sem_registros(client: TestClient) -> None:
    resp = client.get(
        "/api/v1/academico/estudantes/alu-1/desempenho?periodo_letivo=2025.1",
        headers={"x-user-id": "alu-1", "x-user-role": "ESTUDANTE"},
    )
    assert resp.status_code == 200
    assert resp.json() == []


def test_consultar_desempenho_periodo_invalido(client: TestClient) -> None:
    resp = client.get(
        "/api/v1/academico/estudantes/alu-1/desempenho?periodo_letivo=2026-9",
        headers={"x-user-id": "alu-1", "x-user-role": "ESTUDANTE"},
    )
    assert resp.status_code == 422
