"""Testes automatizados da US2: Gestão de Bolsas, Descontos e Convênios e Cálculo de Valor Líquido."""

from fastapi.testclient import TestClient


def test_conceder_multiplos_beneficios_e_calcular_valor_liquido_decimal(
    client: TestClient, headers_por_perfil: dict
):
    # Contrato 2 inicia sem benefícios, valor_semestral_bruto = 6000.00 (6x R$ 1000.00)
    r_bolsa = client.post(
        "/api/financeiro/adimplencia/contratos/2/beneficios",
        headers=headers_por_perfil["financeiro"],
        json={
            "tipo_beneficio": "BOLSA_ESTUDO",
            "descricao": "Bolsa Socioeconômica Institucional",
            "percentual_desconto": "40.00",
            "justificativa": "Aprovação em edital socioeconômico 2026.1",
        },
    )
    assert r_bolsa.status_code == 201
    assert r_bolsa.json()["percentual_desconto"] == "40.00"
    assert r_bolsa.json()["ativo"] is True

    r_conv = client.post(
        "/api/financeiro/adimplencia/contratos/2/beneficios",
        headers=headers_por_perfil["financeiro"],
        json={
            "tipo_beneficio": "CONVENIO",
            "descricao": "Convênio Sindicato dos Servidores",
            "percentual_desconto": "20.00",
            "justificativa": "Comprovante de filiação sindical validado",
        },
    )
    assert r_conv.status_code == 201

    # Cenário US2 AS2: 40% + 20% = 60% sobre parcela de R$ 1000,00 -> desconto R$ 600,00 e líquido R$ 400,00
    r_calc = client.get(
        "/api/financeiro/adimplencia/contratos/2/calculo-liquido",
        headers=headers_por_perfil["financeiro"],
        params={"valor_nominal": "1000.00"},
    )
    assert r_calc.status_code == 200
    calc = r_calc.json()
    assert calc["percentual_desconto_total"] == "60.00"
    assert calc["valor_desconto_parcela"] == "600.00"
    assert calc["valor_liquido_parcela"] == "400.00"
    assert calc["valor_desconto_semestral"] == "3600.00"
    assert calc["valor_liquido_semestral"] == "2400.00"
    assert calc["quantidade_beneficios_ativos"] == 2
    assert calc["moeda"] == "BRL"


def test_rejeitar_soma_acima_100_e_faixa_invalida(client: TestClient, headers_por_perfil: dict):
    # Contrato 1 já tem 25.00% ativo (bolsa id 1).
    # Conceder 45.00% -> soma 70.00% (OK)
    r_ok = client.post(
        "/api/financeiro/adimplencia/contratos/1/beneficios",
        headers=headers_por_perfil["financeiro"],
        json={
            "tipo_beneficio": "DESCONTO_INSTITUCIONAL",
            "descricao": "Desconto Pontualidade",
            "percentual_desconto": "45.00",
            "justificativa": "Política institucional de adimplência antecipada",
        },
    )
    assert r_ok.status_code == 201
    beneficio_id = r_ok.json()["id_beneficio"]

    # Tentar conceder +40.00% (soma 110.00%) -> 409 Conflict
    r_excede = client.post(
        "/api/financeiro/adimplencia/contratos/1/beneficios",
        headers=headers_por_perfil["financeiro"],
        json={
            "tipo_beneficio": "CONVENIO",
            "descricao": "Convênio Excedente",
            "percentual_desconto": "40.00",
            "justificativa": "Tentativa acima do limite acumulado",
        },
    )
    assert r_excede.status_code == 409

    # Tentar editar benefício ativo para 80.00% (25 + 80 = 105%) -> 409 Conflict
    r_edit_excede = client.patch(
        f"/api/financeiro/adimplencia/beneficios/{beneficio_id}",
        headers=headers_por_perfil["financeiro"],
        json={
            "percentual_desconto": "80.00",
            "justificativa": "Tentativa de majoração acima do teto",
        },
    )
    assert r_edit_excede.status_code == 409

    # Percentual negativo ou > 100 -> 422
    for pct_invalido in ["-0.01", "100.01", "12.345"]:
        r_inv = client.post(
            "/api/financeiro/adimplencia/contratos/1/beneficios",
            headers=headers_por_perfil["financeiro"],
            json={
                "tipo_beneficio": "BOLSA_ESTUDO",
                "descricao": "Percentual Inválido",
                "percentual_desconto": pct_invalido,
                "justificativa": "Teste de validação de faixa",
            },
        )
        assert r_inv.status_code == 422


def test_bolsa_integral_100_porcento_e_limite_0_porcento(client: TestClient, headers_por_perfil: dict):
    # Limite 0.00% é válido
    r_zero = client.post(
        "/api/financeiro/adimplencia/contratos/2/beneficios",
        headers=headers_por_perfil["admin"],
        json={
            "tipo_beneficio": "DESCONTO_INSTITUCIONAL",
            "descricao": "Registro simbólico inicial",
            "percentual_desconto": "0.00",
            "justificativa": "Teste da fronteira exata de 0,00%",
        },
    )
    assert r_zero.status_code == 201

    # Limite 100.00% (bolsa integral) é válido e zera valor líquido sem erro
    r_cem = client.post(
        "/api/financeiro/adimplencia/contratos/2/beneficios",
        headers=headers_por_perfil["admin"],
        json={
            "tipo_beneficio": "BOLSA_ESTUDO",
            "descricao": "Bolsa Integral ProUni 100%",
            "percentual_desconto": "100.00",
            "justificativa": "Concessão integral conforme termo ProUni",
        },
    )
    assert r_cem.status_code == 201

    calc = client.get(
        "/api/financeiro/adimplencia/contratos/2/calculo-liquido",
        headers=headers_por_perfil["admin"],
    ).json()
    assert calc["percentual_desconto_total"] == "100.00"
    assert calc["valor_desconto_semestral"] == "6000.00"
    assert calc["valor_liquido_semestral"] == "0.00"
    assert calc["valor_liquido_parcela"] == "0.00"


def test_desativar_preserva_historico_e_reativar_valida_teto(client: TestClient, headers_por_perfil: dict):
    # Contrato 1 tem benefício 1 ativo (25%) e benefício 2 inativo (15%).
    r_desat = client.post(
        "/api/financeiro/adimplencia/beneficios/1/desativar",
        headers=headers_por_perfil["financeiro"],
        json={"justificativa": "Revisão semestral de critério de mérito"},
    )
    assert r_desat.status_code == 200
    body = r_desat.json()
    assert body["ativo"] is False
    assert body["desativado_em"] is not None

    # Tentar desativar novamente -> 409
    r_desat_dup = client.post(
        "/api/financeiro/adimplencia/beneficios/1/desativar",
        headers=headers_por_perfil["financeiro"],
        json={"justificativa": "Tentativa redundante de desativação"},
    )
    assert r_desat_dup.status_code == 409

    # Histórico preservado na listagem completa e excluído quando apenas_ativos=true
    todos = client.get(
        "/api/financeiro/adimplencia/contratos/1/beneficios",
        headers=headers_por_perfil["financeiro"],
    ).json()
    ativos = client.get(
        "/api/financeiro/adimplencia/contratos/1/beneficios",
        headers=headers_por_perfil["financeiro"],
        params={"apenas_ativos": "true"},
    ).json()
    assert len(todos) == 2
    assert len(ativos) == 0

    # Cálculo líquido volta a 0.00%
    calc = client.get(
        "/api/financeiro/adimplencia/contratos/1/calculo-liquido",
        headers=headers_por_perfil["financeiro"],
    ).json()
    assert calc["percentual_desconto_total"] == "0.00"
    assert calc["valor_liquido_semestral"] == "6000.00"
    assert calc["quantidade_beneficios_inativos"] == 2

    # Concede novo benefício de 90.00%
    r_90 = client.post(
        "/api/financeiro/adimplencia/contratos/1/beneficios",
        headers=headers_por_perfil["financeiro"],
        json={
            "tipo_beneficio": "BOLSA_ESTUDO",
            "descricao": "Bolsa Especial 90%",
            "percentual_desconto": "90.00",
            "justificativa": "Aprovação diretoria financeira",
        },
    )
    assert r_90.status_code == 201

    # Reativar benefício 1 (25%) agora violaria 100% (90 + 25 = 115%) -> 409 Conflict
    r_reat_err = client.post(
        "/api/financeiro/adimplencia/beneficios/1/reativar",
        headers=headers_por_perfil["financeiro"],
        json={"justificativa": "Tentativa de reativação excedendo teto"},
    )
    assert r_reat_err.status_code == 409

    # Reativar benefício 2 (15%) também violaria (90 + 15 = 105%) -> 409;
    # mas editando o benefício de 90% para 80% permite reativar benefício 2 (80 + 15 = 95%)
    r_edit = client.patch(
        f"/api/financeiro/adimplencia/beneficios/{r_90.json()['id_beneficio']}",
        headers=headers_por_perfil["financeiro"],
        json={"percentual_desconto": "80.00", "justificativa": "Ajuste para composição com convênio"},
    )
    assert r_edit.status_code == 200

    r_reat_ok = client.post(
        "/api/financeiro/adimplencia/beneficios/2/reativar",
        headers=headers_por_perfil["financeiro"],
        json={"justificativa": "Renovação de convênio empresarial comprovada"},
    )
    assert r_reat_ok.status_code == 200
    assert r_reat_ok.json()["ativo"] is True
    assert r_reat_ok.json()["desativado_em"] is None

    # Arredondamento financeiro exato (ROUND_HALF_UP) com valor nominal quebrado
    calc_quebrado = client.get(
        "/api/financeiro/adimplencia/contratos/1/calculo-liquido",
        headers=headers_por_perfil["financeiro"],
        params={"valor_nominal": "333.33"},
    ).json()
    assert calc_quebrado["percentual_desconto_total"] == "95.00"
    assert calc_quebrado["valor_desconto_parcela"] == "316.66"
    assert calc_quebrado["valor_liquido_parcela"] == "16.67"
