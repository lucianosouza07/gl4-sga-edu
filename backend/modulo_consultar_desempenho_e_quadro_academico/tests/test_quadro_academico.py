from fastapi.testclient import TestClient


def test_consultar_quadro_academico_consolidado(client: TestClient) -> None:
    resp = client.get(
        "/api/v1/academico/estudantes/alu-1/quadro-academico",
        headers={"x-user-id": "coord-1", "x-user-role": "COORDENACAO"},
    )
    assert resp.status_code == 200
    dados = resp.json()
    assert dados["estudante_id"] == "alu-1"
    assert dados["carga_horaria_total"] == 160
    assert dados["coeficiente_rendimento_geral"] == 7.19
    assert len(dados["periodos"]) == 2
    assert dados["periodos"][0]["periodo_letivo"] == "2026.1"
    assert dados["periodos"][0]["status_aprovacao"] == "APROVADO"
    assert dados["periodos"][1]["periodo_letivo"] == "2026.2"
    assert dados["periodos"][1]["status_aprovacao"] == "EM_ANDAMENTO"


def test_consultar_quadro_academico_sem_registros(client: TestClient) -> None:
    resp = client.get(
        "/api/v1/academico/estudantes/alu-2/quadro-academico",
        headers={"x-user-id": "coord-1", "x-user-role": "COORDENACAO"},
    )
    assert resp.status_code == 200
    dados = resp.json()
    assert dados["periodos"] == []
    assert dados["carga_horaria_total"] == 0
    assert dados["coeficiente_rendimento_geral"] == 0.0
