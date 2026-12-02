"""Testes de idempotência em reexecuções e conferência pós-migração."""

from fastapi.testclient import TestClient


def test_reexecucao_idempotente_e_conferencia(client: TestClient, admin_headers: dict[str, str]) -> None:
    payload = {
        "docentes": [{"cpf": "999.888.777-66", "nome": "João Souza", "email": "joao@edu.br"}],
        "matrizes": [{"codigo_matriz": "MAT-01", "curso": "Direito", "disciplina_codigo": "DIR101", "carga_horaria": 80}],
        "historicos": [
            {
                "matricula_aluno": "ALU010",
                "codigo_matriz": "MAT-01",
                "codigo_disciplina": "DIR101",
                "periodo_letivo": "2025.2",
                "nota_final": 9.0,
                "situacao": "APROVADO",
            }
        ],
    }

    first = client.post("/api/v1/migracao-legados/executar", json=payload, headers=admin_headers)
    assert first.status_code == 200
    assert first.json()["totals"]["migrated"] == 3

    second = client.post("/api/v1/migracao-legados/executar", json=payload, headers=admin_headers)
    assert second.status_code == 200
    assert second.json()["totals"]["migrated"] == 0
    assert second.json()["totals"]["ignored_duplicates"] == 3

    conf = client.get("/api/v1/migracao-legados/conferencia", headers=admin_headers)
    assert conf.status_code == 200
    assert conf.json() == {
        "docentes_migrados": 1,
        "matrizes_migradas": 1,
        "historicos_migrados": 1,
        "total_lotes_executados": 2,
    }
