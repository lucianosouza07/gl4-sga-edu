"""Testes automatizados da US3 + validação estrutural de PDF 1.4, QR Code ISO/IEC 18004, LGPD e latência."""

import time
from fastapi.testclient import TestClient

from modulo_emitir_historico_escolar_e_declaracoes_com_qr_code.pdf_qrcode_service import (
    gerar_matriz_qrcode,
)


def _verificar_finder_pattern_7x7(matriz: list[list[bool]], top: int, left: int) -> None:
    for dr in range(7):
        for dc in range(7):
            esperado = (
                dr in (0, 6)
                or dc in (0, 6)
                or (2 <= dr <= 4 and 2 <= dc <= 4)
            )
            assert matriz[top + dr][left + dc] is esperado


def test_qrcode_iso18004_estrutura_finder_timing_e_dimensao() -> None:
    url = "https://sga-edu.institucional.edu.br/api/documentos-discentes/validar/SGA-HIS-A1B2C3D4E5F60718"
    matriz = gerar_matriz_qrcode(url)
    size = len(matriz)

    # Dimensão válida ISO/IEC 18004: 21 + 4*(versao - 1)
    assert (size - 17) % 4 == 0
    assert 21 <= size <= 57
    assert all(len(linha) == size for linha in matriz)

    # Três padrões localizadores 7x7 nos cantos corretos
    _verificar_finder_pattern_7x7(matriz, 0, 0)
    _verificar_finder_pattern_7x7(matriz, 0, size - 7)
    _verificar_finder_pattern_7x7(matriz, size - 7, 0)

    # Timing patterns alternando escuro/claro na linha 6 e coluna 6
    for i in range(8, size - 8):
        assert matriz[6][i] is (i % 2 == 0)
        assert matriz[i][6] is (i % 2 == 0)


def test_validacao_publica_sem_login_normalizacao_e_minimizacao_lgpd(
    client: TestClient,
    tokens: dict[str, dict[str, str]],
) -> None:
    emissao = client.post(
        "/api/documentos-discentes/historico-escolar",
        json={},
        headers=tokens["aluno_ativo"],
    )
    assert emissao.status_code == 201
    codigo = emissao.json()["codigo_verificacao"]

    # Validação pública SEM cabeçalho Authorization, com espaços e caixa minúscula
    codigo_sujo = f"  {codigo.lower()}  "
    inicio = time.perf_counter()
    resp = client.get(f"/api/documentos-discentes/validar/{codigo_sujo}")
    duracao_s = time.perf_counter() - inicio

    assert resp.status_code == 200
    assert duracao_s < 2.0  # SC-003 (< 2s)
    corpo = resp.json()

    assert corpo["autentico"] is True
    assert corpo["valido"] is True
    assert corpo["status_validacao"] == "VALIDO"
    assert corpo["codigo_verificacao"] == codigo
    assert corpo["tipo_documento"] == "HISTORICO_ESCOLAR"
    assert corpo["titular_mascarado"] == "Maria S*** O***"
    assert corpo["curso_nome"] == "Sistemas de Informação"
    assert len(corpo["hash_sha256_resumido"]) == 16

    # Garantia estrita de minimização LGPD: nenhum dado sensível ou nota exposto
    texto_serializado = str(corpo)
    assert "12345678901" not in texto_serializado
    assert "aluno.ativo@sga.edu.br" not in texto_serializado
    assert "71999990001" not in texto_serializado
    assert "media_final" not in corpo
    assert "disciplinas" not in corpo
    assert "ira" not in corpo
    assert "Oliveira" not in corpo["titular_mascarado"]


def test_validacao_publica_codigo_inexistente_retorna_404(client: TestClient) -> None:
    resp = client.get("/api/documentos-discentes/validar/SGA-HIS-0000000000000000")
    assert resp.status_code == 404
    assert "não localizado" in resp.json()["detail"].lower()


def test_latencia_emissao_e_estrutura_binaria_pdf_com_qrcode_vetorial(
    client: TestClient,
    tokens: dict[str, dict[str, str]],
) -> None:
    inicio = time.perf_counter()
    emissao = client.post(
        "/api/documentos-discentes/historico-escolar",
        json={},
        headers=tokens["aluno_ativo"],
    )
    duracao_s = time.perf_counter() - inicio

    assert emissao.status_code == 201
    assert duracao_s < 5.0  # SC-001 (< 5s)

    pdf_resp = client.get(emissao.json()["url_download_pdf"], headers=tokens["aluno_ativo"])
    assert pdf_resp.status_code == 200
    raw = pdf_resp.content
    assert raw.startswith(b"%PDF-1.4\n")
    assert b"xref\n" in raw
    assert b"trailer\n" in raw
    assert b"startxref\n" in raw
    assert raw.endswith(b"%%EOF\n")
    # Verifica presença de blocos vetoriais do QR Code ("re f") e do código verificador no stream PDF
    assert raw.count(b" re f\n") > 100
    assert emissao.json()["codigo_verificacao"].encode("ascii") in raw
