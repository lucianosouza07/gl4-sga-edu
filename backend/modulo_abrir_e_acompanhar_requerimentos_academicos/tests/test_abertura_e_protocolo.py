"""Testes de abertura de requerimento e geração de protocolo único (US1)."""


def test_abrir_requerimento_com_sucesso(client, headers_discente_1):
    payload = {
        "tipo": "SEGUNDA_CHAMADA",
        "justificativa": "Atestado médico referente à ausência na avaliação P1.",
        "anexos": [
            {
                "nome_arquivo": "atestado.pdf",
                "content_type": "application/pdf",
                "tamanho_bytes": 102400,
            }
        ],
    }
    resp = client.post("/requerimentos", json=payload, headers=headers_discente_1)
    assert resp.status_code == 201
    data = resp.json()
    assert data["protocolo"].startswith("REQ-")
    assert data["status"] == "ABERTO"
    assert len(data["anexos"]) == 1
    assert len(data["tramitacoes"]) == 1
    assert data["tramitacoes"][0]["status_novo"] == "ABERTO"


def test_abrir_requerimento_campos_invalidos(client, headers_discente_1):
    payload = {"tipo": "ATESTADO", "justificativa": "curta"}
    resp = client.post("/requerimentos", json=payload, headers=headers_discente_1)
    assert resp.status_code == 422


def test_rejeitar_anexo_formato_nao_suportado(client, headers_discente_1):
    payload = {
        "tipo": "REVISAO_NOTA",
        "justificativa": "Solicito revisão da questão 3 da prova final.",
        "anexos": [
            {
                "nome_arquivo": "script.exe",
                "content_type": "application/x-msdownload",
                "tamanho_bytes": 2048,
            }
        ],
    }
    resp = client.post("/requerimentos", json=payload, headers=headers_discente_1)
    assert resp.status_code == 422


def test_rejeitar_anexo_acima_do_limite(client, headers_discente_1):
    payload = {
        "tipo": "OUTROS",
        "justificativa": "Solicitação com arquivo muito grande.",
        "anexos": [
            {
                "nome_arquivo": "grande.pdf",
                "content_type": "application/pdf",
                "tamanho_bytes": 6 * 1024 * 1024,
            }
        ],
    }
    resp = client.post("/requerimentos", json=payload, headers=headers_discente_1)
    assert resp.status_code == 422
