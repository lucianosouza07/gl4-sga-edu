"""Testes de RBAC, auditoria e consulta de relatório de lote."""

from fastapi.testclient import TestClient

from modulo_migrar_dados_legados.audit_service import audit_service


def test_rbac_bloqueia_perfis_nao_autorizados(client: TestClient) -> None:
    for role in ("ALUNO", "PROFESSOR", ""):
        headers = {"X-User-Role": role} if role else {}
        resp = client.post("/api/v1/migracao-legados/executar", json={}, headers=headers)
        assert resp.status_code == 403


def test_consultar_lote_e_auditoria(client: TestClient, admin_headers: dict[str, str]) -> None:
    exec_resp = client.post(
        "/api/v1/migracao-legados/executar",
        json={"docentes": [{"cpf": "12345678901", "nome": "Ana", "email": "ana@edu.br"}]},
        headers=admin_headers,
    )
    batch_id = exec_resp.json()["batch_id"]

    get_resp = client.get(f"/api/v1/migracao-legados/lotes/{batch_id}", headers=admin_headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["batch_id"] == batch_id

    not_found = client.get("/api/v1/migracao-legados/lotes/inexistente", headers=admin_headers)
    assert not_found.status_code == 404

    events = audit_service.list_events()
    assert len(events) == 1
    assert events[0]["action"] == "MIGRATION_BATCH_EXECUTED"
    assert events[0]["actor"] == "admin-migracao"
    assert events[0]["batch_id"] == batch_id
