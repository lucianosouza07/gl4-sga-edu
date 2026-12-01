"""Testes automatizados da US3: Elegibilidade Financeira e Desbloqueio para Matrícula e Rematrícula."""

from fastapi.testclient import TestClient

try:
    from .conftest import coletar_chaves_recursivas
except ImportError:
    from conftest import coletar_chaves_recursivas


def test_elegibilidade_ingressante_sem_contrato_matricula_inicial(
    client: TestClient, headers_por_perfil: dict
):
    resp = client.get(
        "/api/financeiro/adimplencia/alunos/2026003/elegibilidade",
        headers=headers_por_perfil["secretaria"],
        params={"tipo_operacao": "MATRICULA_INICIAL", "data_referencia": "2026-08-01"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["elegivel"] is True
    assert body["status"] == "SEM_CONTRATO_ANTERIOR"
    assert body["total_contratos"] == 0
    assert body["pendencias"] == []


def test_elegibilidade_fronteira_data_vencimento_rematricula(
    client: TestClient, headers_por_perfil: dict
):
    # Aluno 2026001 possui parcela 2 pendente com vencimento 2026-08-10.
    # Na data exata do vencimento (2026-08-10): ainda no prazo -> ELEGÍVEL / ADIMPLENTE
    r_no_dia = client.get(
        "/api/financeiro/adimplencia/alunos/2026001/elegibilidade",
        headers=headers_por_perfil["secretaria"],
        params={"tipo_operacao": "REMATRICULA", "data_referencia": "2026-08-10"},
    )
    assert r_no_dia.status_code == 200
    assert r_no_dia.json()["elegivel"] is True
    assert r_no_dia.json()["status"] == "ADIMPLENTE"
    assert r_no_dia.json()["pendencias"] == []

    # No dia seguinte (2026-08-11): parcela vencida -> NÃO ELEGÍVEL / INADIMPLENTE
    r_vencida = client.get(
        "/api/financeiro/adimplencia/alunos/2026001/elegibilidade",
        headers=headers_por_perfil["secretaria"],
        params={"tipo_operacao": "REMATRICULA", "data_referencia": "2026-08-11"},
    )
    assert r_vencida.status_code == 200
    body = r_vencida.json()
    assert body["elegivel"] is False
    assert body["status"] == "INADIMPLENTE"
    assert len(body["pendencias"]) == 1
    assert body["pendencias"][0]["numero_parcela"] == 2
    assert body["pendencias"][0]["competencia"] == "2026-08"

    # Verifica ausência total de dados bancários e pessoais sensíveis
    chaves = coletar_chaves_recursivas(body)
    proibidas = {"cpf", "email", "telefone", "data_nascimento", "linha_digitavel_boleto", "payload_pix_copia_cola"}
    assert chaves.isdisjoint(proibidas)


def test_desbloqueio_excepcional_e_reversao_imediata(client: TestClient, headers_por_perfil: dict):
    # Aluno 2026002 possui contrato 2 INADIMPLENTE + parcela vencida em 2026-03-10
    r_antes = client.get(
        "/api/financeiro/adimplencia/alunos/2026002/elegibilidade",
        headers=headers_por_perfil["secretaria"],
        params={"tipo_operacao": "REMATRICULA", "data_referencia": "2026-05-01"},
    )
    assert r_antes.status_code == 200
    assert r_antes.json()["elegivel"] is False
    assert r_antes.json()["status"] == "INADIMPLENTE"
    assert len(r_antes.json()["pendencias"]) == 2  # contrato inadimplente + parcela vencida

    # Desbloqueio sem justificativa válida -> 422
    r_invalido = client.post(
        "/api/financeiro/adimplencia/contratos/2/desbloqueio",
        headers=headers_por_perfil["financeiro"],
        json={"status_destino": "DESBLOQUEADO", "justificativa": "ok"},
    )
    assert r_invalido.status_code == 422

    # Desbloqueio autorizado pelo Financeiro com justificativa formal -> 200
    r_desb = client.post(
        "/api/financeiro/adimplencia/contratos/2/desbloqueio",
        headers=headers_por_perfil["financeiro"],
        json={
            "status_destino": "DESBLOQUEADO",
            "justificativa": "Negociação parcelada aprovada pela gerência financeira",
        },
    )
    assert r_desb.status_code == 200
    assert r_desb.json()["situacao_adimplencia"] == "DESBLOQUEADO"

    # Elegibilidade imediatamente liberada com status DESBLOQUEADO
    r_depois = client.get(
        "/api/financeiro/adimplencia/alunos/2026002/elegibilidade",
        headers=headers_por_perfil["secretaria"],
        params={"tipo_operacao": "REMATRICULA", "data_referencia": "2026-05-01"},
    )
    assert r_depois.status_code == 200
    assert r_depois.json()["elegivel"] is True
    assert r_depois.json()["status"] == "DESBLOQUEADO"
    assert r_depois.json()["pendencias"] == []

    # Reversão do desbloqueio para BLOQUEADO -> volta a bloquear imediatamente
    r_rev = client.post(
        "/api/financeiro/adimplencia/contratos/2/reverter-desbloqueio",
        headers=headers_por_perfil["admin"],
        json={
            "status_destino": "BLOQUEADO",
            "justificativa": "Quebra de acordo financeiro na primeira parcela",
        },
    )
    assert r_rev.status_code == 200
    assert r_rev.json()["situacao_adimplencia"] == "BLOQUEADO"

    r_bloqueado = client.get(
        "/api/financeiro/adimplencia/alunos/2026002/elegibilidade",
        headers=headers_por_perfil["secretaria"],
        params={"tipo_operacao": "REMATRICULA", "data_referencia": "2026-05-01"},
    )
    assert r_bloqueado.status_code == 200
    assert r_bloqueado.json()["elegivel"] is False
    assert r_bloqueado.json()["status"] == "INADIMPLENTE"


def test_secretaria_bloqueada_para_desbloqueio_e_mutacoes(client: TestClient, headers_por_perfil: dict):
    r_sec_desb = client.post(
        "/api/financeiro/adimplencia/contratos/2/desbloqueio",
        headers=headers_por_perfil["secretaria"],
        json={"status_destino": "LIBERADO", "justificativa": "Tentativa indevida pela secretaria"},
    )
    assert r_sec_desb.status_code == 403

    r_sec_rev = client.post(
        "/api/financeiro/adimplencia/contratos/2/reverter-desbloqueio",
        headers=headers_por_perfil["secretaria"],
        json={"status_destino": "BLOQUEADO", "justificativa": "Tentativa indevida pela secretaria"},
    )
    assert r_sec_rev.status_code == 403

    # Verifica registro de ACESSO_NEGADO_RBAC na auditoria
    aud = client.get(
        "/api/financeiro/adimplencia/auditoria",
        headers=headers_por_perfil["admin"],
        params={"acao": "ACESSO_NEGADO_RBAC"},
    ).json()
    assert len(aud) >= 2
