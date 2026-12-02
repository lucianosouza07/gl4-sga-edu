"""Testes de saneamento, carga válida e rejeição referencial."""

from fastapi.testclient import TestClient


def test_migracao_lote_valido_com_saneamento(client: TestClient, admin_headers: dict[str, str]) -> None:
    payload = {
        "docentes": [
            {"cpf": "123.456.789-00", "nome": "  Maria   Silva ", "email": "MARIA@EDU.BR"},
        ],
        "matrizes": [
            {"codigo_matriz": "mat-2026 ", "curso": "  Sistemas de Informação ", "disciplina_codigo": "esw101", "carga_horaria": 60},
        ],
        "historicos": [
            {
                "matricula_aluno": "alu001",
                "codigo_matriz": "MAT-2026",
                "codigo_disciplina": "ESW101",
                "periodo_letivo": "2025.1",
                "nota_final": 8.5,
                "situacao": "APROVADO",
            }
        ],
    }

    resp = client.post("/api/v1/migracao-legados/executar", json=payload, headers=admin_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "COMPLETED"
    assert data["totals"] == {
        "processed": 3,
        "migrated": 3,
        "ignored_duplicates": 0,
        "rejected": 0,
    }
    assert data["issues"] == []


def test_migracao_rejeita_inconsistencias_sem_bloquear_validos(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    payload = {
        "docentes": [
            {"cpf": "12345", "nome": "Docente Inválido", "email": "invalido@edu.br"},
            {"cpf": "111.222.333-44", "nome": "Docente Válido", "email": "valido@edu.br"},
        ],
        "matrizes": [],
        "historicos": [
            {
                "matricula_aluno": "ALU999",
                "codigo_matriz": "MAT-INEXISTENTE",
                "codigo_disciplina": "DISC999",
                "periodo_letivo": "2025.1",
                "nota_final": 7.0,
                "situacao": "APROVADO",
            }
        ],
    }

    resp = client.post("/api/v1/migracao-legados/executar", json=payload, headers=admin_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "COMPLETED_WITH_ISSUES"
    assert data["totals"]["processed"] == 3
    assert data["totals"]["migrated"] == 1
    assert data["totals"]["rejected"] == 2
    assert len(data["issues"]) == 2
    assert data["issues"][0]["domain"] == "docente"
    assert data["issues"][1]["domain"] == "historico"


def test_migracao_lote_vazio(client: TestClient, admin_headers: dict[str, str]) -> None:
    resp = client.post("/api/v1/migracao-legados/executar", json={}, headers=admin_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "EMPTY"
    assert data["totals"]["processed"] == 0
