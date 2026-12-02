"""Testes da bateria de homologação, parecer formal, RBAC e auditoria LGPD (SGA-42)."""

from typing import Any
from .conftest import auth_headers


def test_executar_bateria_homologacao_e_registrar_parecer(contexto: dict[str, Any]) -> None:
    client = contexto["client"]
    h_fin = auth_headers(contexto["tokens"]["financeiro"])
    h_sec = auth_headers(contexto["tokens"]["secretaria"])

    # Execução completa aprovada
    r_exec = client.post(
        "/api/homologacao/execucoes",
        json={"ambiente": "HOMOLOGACAO", "ciclo_referencia": "2026.2"},
        headers={**h_fin, "X-Forwarded-For": "203.0.113.99"},
    )
    assert r_exec.status_code == 201
    exec_data = r_exec.json()
    assert exec_data["status_execucao"] == "APROVADA"
    assert exec_data["total_cenarios"] == 5
    assert exec_data["cenarios_aprovados"] == 5
    protocolo = exec_data["protocolo"]

    # Consulta por protocolo e listagem
    assert client.get(f"/api/homologacao/execucoes/{protocolo}", headers=h_sec).status_code == 200
    assert client.get("/api/homologacao/execucoes", headers=h_sec).json()["total"] == 1

    # Registro de parecer formal HOMOLOGADO
    r_par = client.post(
        f"/api/homologacao/execucoes/{protocolo}/parecer",
        json={"decisao": "HOMOLOGADO", "observacao": "Fluxo rematrícula-pagamentos validado para Go-Live."},
        headers=h_sec,
    )
    assert r_par.status_code == 200
    assert r_par.json()["decisao_parecer"] == "HOMOLOGADO"

    # Imutabilidade: segundo parecer -> 409
    assert (
        client.post(
            f"/api/homologacao/execucoes/{protocolo}/parecer",
            json={"decisao": "REPROVADO", "observacao": "Tentativa de sobrescrita"},
            headers=h_sec,
        ).status_code
        == 409
    )


def test_bloqueia_homologacao_sobre_execucao_reprovada(contexto: dict[str, Any]) -> None:
    client = contexto["client"]
    h_adm = auth_headers(contexto["tokens"]["admin"])

    r_falha = client.post(
        "/api/homologacao/execucoes",
        json={"simular_falha_cenario": "C3_CONCILIACAO_BANCARIA"},
        headers=h_adm,
    )
    assert r_falha.status_code == 201
    assert r_falha.json()["status_execucao"] == "REPROVADA"
    assert r_falha.json()["cenarios_reprovados"] == 1
    protocolo = r_falha.json()["protocolo"]

    r_bloq = client.post(
        f"/api/homologacao/execucoes/{protocolo}/parecer",
        json={"decisao": "HOMOLOGADO", "observacao": "Tentativa indevida de aprovar"},
        headers=h_adm,
    )
    assert r_bloq.status_code == 422


def test_rbac_e_auditoria_lgpd(contexto: dict[str, Any]) -> None:
    client = contexto["client"]
    h_adm = auth_headers(contexto["tokens"]["admin"])

    assert client.post("/api/homologacao/execucoes", json={}).status_code == 401
    assert client.post("/api/homologacao/execucoes", json={}, headers=auth_headers(contexto["tokens"]["expirado"])).status_code == 401
    assert client.post("/api/homologacao/execucoes", json={}, headers=auth_headers(contexto["tokens"]["inativo"])).status_code == 403
    for perfil in ("aluno", "professor"):
        assert client.post("/api/homologacao/execucoes", json={}, headers=auth_headers(contexto["tokens"][perfil])).status_code == 403

    client.post("/api/homologacao/execucoes", json={}, headers={**h_adm, "X-Forwarded-For": "198.51.100.20"})
    r_aud = client.get("/api/homologacao/auditoria", headers=h_adm)
    assert r_aud.status_code == 200
    assert r_aud.json()["total"] == 1
    assert r_aud.json()["eventos"][0]["ip_origem"] == "198.51.100.20"
