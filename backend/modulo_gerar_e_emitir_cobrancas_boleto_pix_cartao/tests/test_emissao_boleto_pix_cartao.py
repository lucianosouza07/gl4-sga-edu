"""Testes de emissão de cobranças nas modalidades boleto, Pix e cartão."""


def test_emitir_boleto_sucesso(client, headers_financeiro, payload_base):
    resp = client.post("/api/v1/cobrancas", json=payload_base, headers=headers_financeiro)
    assert resp.status_code == 201
    body = resp.json()
    assert body["modalidade"] == "boleto"
    assert body["status"] == "pendente"
    assert body["gateway_transacao_id"].startswith("gw_")
    assert body["dados_pagamento"]["boleto"]["codigo_barras"]
    assert body["dados_pagamento"]["boleto"]["linha_digitavel"]


def test_emitir_pix_sucesso(client, headers_financeiro, payload_base):
    payload_base["modalidade"] = "pix"
    resp = client.post("/api/v1/cobrancas", json=payload_base, headers=headers_financeiro)
    assert resp.status_code == 201
    body = resp.json()
    assert body["modalidade"] == "pix"
    assert body["status"] == "pendente"
    assert body["dados_pagamento"]["pix"]["chave_copia_cola"]
    assert body["dados_pagamento"]["pix"]["qr_code"].startswith("data:image/png;base64,")


def test_emitir_cartao_autorizado(client, headers_financeiro, payload_base):
    payload_base["modalidade"] = "cartao"
    payload_base["dados_cartao"] = {
        "token_cartao": "tok_visa_1234",
        "ultimos_digitos": "4242",
        "bandeira": "Visa",
        "parcelas": 2,
    }
    resp = client.post("/api/v1/cobrancas", json=payload_base, headers=headers_financeiro)
    assert resp.status_code == 201
    body = resp.json()
    assert body["modalidade"] == "cartao"
    assert body["status"] == "pendente"
    assert body["dados_pagamento"]["cartao"]["autorizacao_id"].startswith("auth_")


def test_emitir_cartao_recusado(client, headers_financeiro, payload_base):
    payload_base["modalidade"] = "cartao"
    payload_base["dados_cartao"] = {
        "token_cartao": "recusar_saldo",
        "ultimos_digitos": "0000",
        "bandeira": "Mastercard",
        "parcelas": 1,
    }
    resp = client.post("/api/v1/cobrancas", json=payload_base, headers=headers_financeiro)
    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "recusada"
    assert body["dados_pagamento"]["cartao"]["motivo_recusa"]
