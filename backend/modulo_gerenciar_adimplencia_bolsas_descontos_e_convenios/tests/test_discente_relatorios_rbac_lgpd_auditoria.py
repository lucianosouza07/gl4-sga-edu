"""Testes automatizados da US4: Consulta Discente, Relatórios Gerenciais, RBAC, LGPD, Auditoria e Latência."""

import sqlite3
import time
from fastapi.testclient import TestClient
import pytest

try:
    from .conftest import coletar_chaves_recursivas
except ImportError:
    from conftest import coletar_chaves_recursivas
from security import criar_token_sessao

CHAVES_PROIBIDAS_LGPD = {
    "cpf",
    "email",
    "telefone",
    "data_nascimento",
    "senha_hash",
    "tokenmfa",
    "linha_digitavel_boleto",
    "payload_pix_copia_cola",
}


def test_consulta_autoatendida_exclusiva_do_discente(client: TestClient, headers_por_perfil: dict):
    r_meus = client.get(
        "/api/financeiro/adimplencia/meus-contratos",
        headers=headers_por_perfil["aluno1"],
    )
    assert r_meus.status_code == 200
    contratos = r_meus.json()
    assert len(contratos) == 1
    assert contratos[0]["aluno_matricula"] == 2026001
    assert len(contratos[0]["beneficios"]) == 2
    assert contratos[0]["resumo_calculo"]["percentual_desconto_total"] == "25.00"
    assert contratos[0]["resumo_calculo"]["valor_liquido_semestral"] == "4500.00"

    # Próprio contrato, benefícios, cálculo líquido e elegibilidade são permitidos
    assert client.get("/api/financeiro/adimplencia/contratos/1", headers=headers_por_perfil["aluno1"]).status_code == 200
    assert client.get("/api/financeiro/adimplencia/contratos/1/beneficios", headers=headers_por_perfil["aluno1"]).status_code == 200
    assert client.get("/api/financeiro/adimplencia/contratos/1/calculo-liquido", headers=headers_por_perfil["aluno1"]).status_code == 200
    assert client.get(
        "/api/financeiro/adimplencia/alunos/2026001/elegibilidade",
        headers=headers_por_perfil["aluno1"],
        params={"data_referencia": "2026-08-01"},
    ).status_code == 200


def test_rbac_bloqueio_horizontal_vertical_e_autenticacao(client: TestClient, headers_por_perfil: dict):
    # Sem token ou token inválido/expirado -> 401
    assert client.get("/api/financeiro/adimplencia/contratos").status_code == 401
    token_expirado = criar_token_sessao(1, 5, ttl_segundos=-10)
    assert client.get(
        "/api/financeiro/adimplencia/contratos",
        headers={"Authorization": f"Bearer {token_expirado}"},
    ).status_code == 401

    # Conta inativa -> 403
    assert client.get(
        "/api/financeiro/adimplencia/contratos",
        headers=headers_por_perfil["inativo"],
    ).status_code == 403

    # Aluno1 tentando contrato de Aluno2 E contrato inexistente -> ambos 403 (sem vazar existência)
    assert client.get("/api/financeiro/adimplencia/contratos/2", headers=headers_por_perfil["aluno1"]).status_code == 403
    assert client.get("/api/financeiro/adimplencia/contratos/9999", headers=headers_por_perfil["aluno1"]).status_code == 403
    assert client.get("/api/financeiro/adimplencia/alunos/2026002/elegibilidade", headers=headers_por_perfil["aluno1"]).status_code == 403
    assert client.get("/api/financeiro/adimplencia/alunos/9999999/elegibilidade", headers=headers_por_perfil["aluno1"]).status_code == 403

    # Aluno tentando rotas gerenciais -> 403
    assert client.get("/api/financeiro/adimplencia/contratos", headers=headers_por_perfil["aluno1"]).status_code == 403
    assert client.get("/api/financeiro/adimplencia/relatorios/consolidado", headers=headers_por_perfil["aluno1"]).status_code == 403
    assert client.get("/api/financeiro/adimplencia/auditoria", headers=headers_por_perfil["aluno1"]).status_code == 403

    # Professor bloqueado em todas as rotas -> 403
    for rota in [
        "/api/financeiro/adimplencia/contratos",
        "/api/financeiro/adimplencia/contratos/1",
        "/api/financeiro/adimplencia/meus-contratos",
        "/api/financeiro/adimplencia/alunos/2026001/elegibilidade",
        "/api/financeiro/adimplencia/relatorios/consolidado",
        "/api/financeiro/adimplencia/auditoria",
    ]:
        assert client.get(rota, headers=headers_por_perfil["professor"]).status_code == 403

    # Secretaria bloqueada em relatórios, contratos e auditoria -> 403
    assert client.get("/api/financeiro/adimplencia/contratos", headers=headers_por_perfil["secretaria"]).status_code == 403
    assert client.get("/api/financeiro/adimplencia/relatorios/consolidado", headers=headers_por_perfil["secretaria"]).status_code == 403
    assert client.get("/api/financeiro/adimplencia/auditoria", headers=headers_por_perfil["secretaria"]).status_code == 403


def test_relatorio_consolidado_filtros_recorte_vazio_e_lgpd(client: TestClient, headers_por_perfil: dict):
    # Relatório geral de 2026.1 (2 contratos: 1 ADIMPLENTE com 25% bolsa, 1 INADIMPLENTE sem benefícios)
    r_geral = client.get(
        "/api/financeiro/adimplencia/relatorios/consolidado",
        headers=headers_por_perfil["financeiro"],
        params={"periodo_letivo_codigo": "2026.1"},
    )
    assert r_geral.status_code == 200
    rep = r_geral.json()
    assert rep["total_contratos"] == 2
    assert rep["contratos_por_situacao"]["ADIMPLENTE"] == 1
    assert rep["contratos_por_situacao"]["INADIMPLENTE"] == 1
    assert rep["percentual_adimplencia"] == "50.00"
    assert rep["percentual_inadimplencia"] == "50.00"
    assert rep["total_beneficios_ativos"] == 1
    assert rep["total_beneficios_inativos"] == 1
    assert rep["valor_bruto_total"] == "12000.00"
    assert rep["valor_descontos_total"] == "1500.00"
    assert rep["valor_liquido_total"] == "10500.00"

    # Recorte vazio (período 2027.1 sem contratos) -> sem divisão por zero
    r_vazio = client.get(
        "/api/financeiro/adimplencia/relatorios/consolidado",
        headers=headers_por_perfil["admin"],
        params={"periodo_letivo_codigo": "2027.1"},
    )
    assert r_vazio.status_code == 200
    vazio = r_vazio.json()
    assert vazio["total_contratos"] == 0
    assert vazio["percentual_adimplencia"] is None
    assert vazio["percentual_inadimplencia"] is None
    assert vazio["valor_bruto_total"] == "0.00"
    assert vazio["valor_descontos_total"] == "0.00"
    assert vazio["valor_liquido_total"] == "0.00"

    # Período inválido (422) e inexistente (404)
    assert client.get(
        "/api/financeiro/adimplencia/relatorios/consolidado",
        headers=headers_por_perfil["financeiro"],
        params={"periodo_letivo_codigo": "2026-3"},
    ).status_code == 422
    assert client.get(
        "/api/financeiro/adimplencia/relatorios/consolidado",
        headers=headers_por_perfil["financeiro"],
        params={"periodo_letivo_id": 9999},
    ).status_code == 404

    # Verificação LGPD recursiva em todos os payloads principais
    respostas = [
        rep,
        client.get("/api/financeiro/adimplencia/contratos", headers=headers_por_perfil["financeiro"]).json(),
        client.get("/api/financeiro/adimplencia/contratos/1", headers=headers_por_perfil["financeiro"]).json(),
        client.get("/api/financeiro/adimplencia/meus-contratos", headers=headers_por_perfil["aluno1"]).json(),
        client.get("/api/financeiro/adimplencia/alunos/2026002/elegibilidade", headers=headers_por_perfil["financeiro"], params={"data_referencia": "2026-05-01"}).json(),
    ]
    for payload in respostas:
        chaves = coletar_chaves_recursivas(payload)
        assert chaves.isdisjoint(CHAVES_PROIBIDAS_LGPD), f"Vazamento LGPD detectado: {chaves & CHAVES_PROIBIDAS_LGPD}"
        texto = str(payload)
        assert "11122233344" not in texto
        assert "55566677788" not in texto
        assert "chave-secreta" not in texto
        assert "34191.09008" not in texto


def test_auditoria_imutavel_e_latencia_abaixo_de_2_segundos(
    client: TestClient, db_repo, headers_por_perfil: dict
):
    # Gera um evento na trilha
    client.post(
        "/api/financeiro/adimplencia/contratos/2/desbloqueio",
        headers=headers_por_perfil["financeiro"],
        json={"status_destino": "LIBERADO", "justificativa": "Teste de imutabilidade de auditoria"},
    )
    aud = client.get("/api/financeiro/adimplencia/auditoria", headers=headers_por_perfil["admin"]).json()
    assert len(aud) >= 1
    id_aud = aud[0]["id_auditoria"]

    # Triggers bloqueiam UPDATE e DELETE em LogAuditoriaSistema
    with pytest.raises(sqlite3.IntegrityError):
        with db_repo._conexao() as conn:
            conn.execute("UPDATE LogAuditoriaSistema SET acao = 'ADULTERADO' WHERE id_auditoria = ?", (id_aud,))

    with pytest.raises(sqlite3.IntegrityError):
        with db_repo._conexao() as conn:
            conn.execute("DELETE FROM LogAuditoriaSistema WHERE id_auditoria = ?", (id_aud,))

    # Latência de consulta consolidada e elegibilidade bem abaixo de 2 segundos (SC-006)
    inicio = time.perf_counter()
    for _ in range(10):
        assert client.get(
            "/api/financeiro/adimplencia/relatorios/consolidado",
            headers=headers_por_perfil["financeiro"],
        ).status_code == 200
        assert client.get(
            "/api/financeiro/adimplencia/alunos/2026002/elegibilidade",
            headers=headers_por_perfil["financeiro"],
            params={"data_referencia": "2026-05-01"},
        ).status_code == 200
    duracao_media = (time.perf_counter() - inicio) / 20.0
    assert duracao_media < 2.0
