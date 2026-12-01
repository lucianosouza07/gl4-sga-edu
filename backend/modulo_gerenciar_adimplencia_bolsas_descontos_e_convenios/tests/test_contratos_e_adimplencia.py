"""Testes automatizados da US1: Gestão de Contratos Financeiros e Apuração de Adimplência."""

from fastapi.testclient import TestClient


def test_criar_contrato_com_sucesso_e_auditoria(client: TestClient, headers_por_perfil: dict):
    resp = client.post(
        "/api/financeiro/adimplencia/contratos",
        headers=headers_por_perfil["financeiro"],
        json={
            "aluno_matricula": 2026003,
            "periodo_letivo_id": 2,
            "numero_contrato": "  ctr-2026-2-003  ",
            "valor_semestral_bruto": "7200.00",
            "quantidade_parcelas": 6,
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["numero_contrato"] == "CTR-2026-2-003"
    assert body["aluno_matricula"] == 2026003
    assert body["periodo_letivo_codigo"] == "2026.2"
    assert body["situacao_adimplencia"] == "ADIMPLENTE"
    assert body["resumo_calculo"]["valor_semestral_bruto"] == "7200.00"
    assert body["resumo_calculo"]["valor_parcela_bruto"] == "1200.00"
    assert body["resumo_calculo"]["percentual_desconto_total"] == "0.00"
    assert body["resumo_calculo"]["valor_liquido_parcela"] == "1200.00"
    assert body["beneficios"] == []

    aud = client.get(
        "/api/financeiro/adimplencia/auditoria",
        headers=headers_por_perfil["admin"],
        params={"acao": "CONTRATO_CRIADO"},
    )
    assert aud.status_code == 200
    assert any(item["id_registro_afetado"] == f"contrato:{body['id_contrato']}" for item in aud.json())


def test_rejeitar_contrato_duplicado_numero_e_aluno_periodo(client: TestClient, headers_por_perfil: dict):
    # Número de contrato já existente
    r_num = client.post(
        "/api/financeiro/adimplencia/contratos",
        headers=headers_por_perfil["financeiro"],
        json={
            "aluno_matricula": 2026003,
            "periodo_letivo_id": 2,
            "numero_contrato": "CTR-2026-1-001",
            "valor_semestral_bruto": "5000.00",
            "quantidade_parcelas": 6,
        },
    )
    assert r_num.status_code == 409

    # Mesmo aluno e mesmo período letivo (2026001 em periodo 1 já existe)
    r_par = client.post(
        "/api/financeiro/adimplencia/contratos",
        headers=headers_por_perfil["admin"],
        json={
            "aluno_matricula": 2026001,
            "periodo_letivo_id": 1,
            "numero_contrato": "CTR-2026-1-999",
            "valor_semestral_bruto": "5000.00",
            "quantidade_parcelas": 6,
        },
    )
    assert r_par.status_code == 409


def test_validacoes_criacao_contrato_404_e_422(client: TestClient, headers_por_perfil: dict):
    # Aluno inexistente
    r_aluno = client.post(
        "/api/financeiro/adimplencia/contratos",
        headers=headers_por_perfil["financeiro"],
        json={
            "aluno_matricula": 9999999,
            "periodo_letivo_id": 2,
            "numero_contrato": "CTR-INEX-001",
            "valor_semestral_bruto": "4500.00",
            "quantidade_parcelas": 6,
        },
    )
    assert r_aluno.status_code == 404

    # Período inexistente
    r_per = client.post(
        "/api/financeiro/adimplencia/contratos",
        headers=headers_por_perfil["financeiro"],
        json={
            "aluno_matricula": 2026003,
            "periodo_letivo_id": 999,
            "numero_contrato": "CTR-INEX-002",
            "valor_semestral_bruto": "4500.00",
            "quantidade_parcelas": 6,
        },
    )
    assert r_per.status_code == 404

    # Valor bruto <= 0 e parcelas inválidas
    r_val = client.post(
        "/api/financeiro/adimplencia/contratos",
        headers=headers_por_perfil["financeiro"],
        json={
            "aluno_matricula": 2026003,
            "periodo_letivo_id": 2,
            "numero_contrato": "CTR-INV-001",
            "valor_semestral_bruto": "0.00",
            "quantidade_parcelas": 0,
        },
    )
    assert r_val.status_code == 422


def test_listar_e_atualizar_contrato_com_justificativa_em_bloqueio(client: TestClient, headers_por_perfil: dict):
    lista = client.get(
        "/api/financeiro/adimplencia/contratos",
        headers=headers_por_perfil["financeiro"],
        params={"periodo_letivo_codigo": "2026.1"},
    )
    assert lista.status_code == 200
    assert len(lista.json()) == 2

    # Alterar para BLOQUEADO sem justificativa -> 422
    r_sem_just = client.patch(
        "/api/financeiro/adimplencia/contratos/1",
        headers=headers_por_perfil["financeiro"],
        json={"situacao_adimplencia": "BLOQUEADO"},
    )
    assert r_sem_just.status_code == 422

    # Alterar valor bruto e BLOQUEADO com justificativa -> 200
    r_ok = client.patch(
        "/api/financeiro/adimplencia/contratos/1",
        headers=headers_por_perfil["financeiro"],
        json={
            "valor_semestral_bruto": "6600.00",
            "situacao_adimplencia": "BLOQUEADO",
            "justificativa": "Bloqueio preventivo por pendência documental financeira",
        },
    )
    assert r_ok.status_code == 200
    body = r_ok.json()
    assert body["valor_semestral_bruto"] == "6600.00"
    assert body["situacao_adimplencia"] == "BLOQUEADO"
    assert body["justificativa_adimplencia"] == "Bloqueio preventivo por pendência documental financeira"


def test_recalculo_automatico_adimplencia_com_parcela_vencida_e_liquidacao(
    client: TestClient, db_repo, headers_por_perfil: dict
):
    # Contrato 1 tem cobrança 2 pendente com vencimento 2026-08-10.
    # Em 2026-08-10 (fronteira no prazo) -> permanece ADIMPLENTE
    r_prazo = client.post(
        "/api/financeiro/adimplencia/contratos/1/recalcular-adimplencia",
        headers=headers_por_perfil["financeiro"],
        json={"data_referencia": "2026-08-10"},
    )
    assert r_prazo.status_code == 200
    assert r_prazo.json()["situacao_adimplencia"] == "ADIMPLENTE"

    # Em 2026-08-11 (vencida) -> muda para INADIMPLENTE
    r_venc = client.post(
        "/api/financeiro/adimplencia/contratos/1/recalcular-adimplencia",
        headers=headers_por_perfil["financeiro"],
        json={"data_referencia": "2026-08-11"},
    )
    assert r_venc.status_code == 200
    assert r_venc.json()["situacao_adimplencia"] == "INADIMPLENTE"

    # Registra liquidação integral da cobrança 2 em PagamentoConciliacao (mesmo antes de alterar status_cobranca)
    with db_repo._conexao() as conn:
        conn.execute(
            """
            INSERT INTO PagamentoConciliacao (
                cobranca_id, identificador_transacao, meio_pagamento,
                valor_pago, data_pagamento, conciliado_automaticamente
            )
            VALUES (2, 'TX-0002-LIQ', 'PIX', '750.00', '2026-08-12T09:00:00+00:00', 1)
            """
        )

    # Recalcular novamente -> volta automaticamente para ADIMPLENTE
    r_quit = client.post(
        "/api/financeiro/adimplencia/contratos/1/recalcular-adimplencia",
        headers=headers_por_perfil["financeiro"],
        json={"data_referencia": "2026-08-15"},
    )
    assert r_quit.status_code == 200
    assert r_quit.json()["situacao_adimplencia"] == "ADIMPLENTE"


def test_recalculo_preserva_desbloqueio_exceto_quando_forcado(client: TestClient, headers_por_perfil: dict):
    # Desbloqueia contrato 2 (que possui parcela vencida em 2026-03-10)
    r_desb = client.post(
        "/api/financeiro/adimplencia/contratos/2/desbloqueio",
        headers=headers_por_perfil["financeiro"],
        json={"status_destino": "DESBLOQUEADO", "justificativa": "Acordo formal assinado com 1a parcela agendada"},
    )
    assert r_desb.status_code == 200
    assert r_desb.json()["situacao_adimplencia"] == "DESBLOQUEADO"

    # Recálculo padrão (forcar_reavaliacao=False) preserva DESBLOQUEADO
    r_preserva = client.post(
        "/api/financeiro/adimplencia/contratos/2/recalcular-adimplencia",
        headers=headers_por_perfil["financeiro"],
        json={"data_referencia": "2026-05-01", "forcar_reavaliacao": False},
    )
    assert r_preserva.status_code == 200
    assert r_preserva.json()["situacao_adimplencia"] == "DESBLOQUEADO"

    # Recálculo forçado reavalia contra cobranças vencidas -> volta para INADIMPLENTE
    r_forca = client.post(
        "/api/financeiro/adimplencia/contratos/2/recalcular-adimplencia",
        headers=headers_por_perfil["admin"],
        json={
            "data_referencia": "2026-05-01",
            "forcar_reavaliacao": True,
            "justificativa": "Reavaliação forçada por quebra do acordo",
        },
    )
    assert r_forca.status_code == 200
    assert r_forca.json()["situacao_adimplencia"] == "INADIMPLENTE"
