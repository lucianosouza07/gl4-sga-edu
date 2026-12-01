"""Serviço criptográfico, códigos verificadores, assinatura MEC e mascaramento LGPD (SGA-30)."""

import hashlib
import hmac
import json
import os
import secrets
from typing import Any

_DEFAULT_ICP_SECRET = "sga-edu-icp-brasil-institutional-key-2026"
_DEFAULT_QRCODE_BASE_URL = "https://sga-edu.institucional.edu.br/api/documentos-discentes/validar"

PREFIXOS_CODIGO: dict[str, str] = {
    "HISTORICO_ESCOLAR": "SGA-HIS",
    "ATESTADO_MATRICULA": "SGA-ATM",
    "DECLARACAO_SITUACAO_ACADEMICA": "SGA-DSA",
    "DECLARACAO_INTEGRALIZACAO": "SGA-DIN",
}


def _obter_segredo_icp() -> bytes:
    segredo = os.getenv("SGA_ICP_BRASIL_SECRET") or _DEFAULT_ICP_SECRET
    return segredo.encode("utf-8")


def serializar_conteudo_canonico(conteudo: dict[str, Any]) -> str:
    """Serializa o conteúdo consolidado de forma determinística para cálculo de hash SHA-256."""
    return json.dumps(conteudo, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def calcular_hash_sha256(conteudo_ou_bytes: dict[str, Any] | str | bytes) -> str:
    """Calcula resumo criptográfico SHA-256 (64 caracteres hexadecimais)."""
    if isinstance(conteudo_ou_bytes, bytes):
        bruto = conteudo_ou_bytes
    elif isinstance(conteudo_ou_bytes, str):
        bruto = conteudo_ou_bytes.encode("utf-8")
    else:
        bruto = serializar_conteudo_canonico(conteudo_ou_bytes).encode("utf-8")
    return hashlib.sha256(bruto).hexdigest()


def gerar_codigo_verificacao(tipo_documento: str) -> str:
    """Gera código verificador institucional único com entropia criptográfica."""
    prefixo = PREFIXOS_CODIGO.get(tipo_documento, "SGA-DOC")
    sufixo = secrets.token_hex(8).upper()
    return f"{prefixo}-{sufixo}"


def normalizar_codigo_verificacao(codigo: str) -> str:
    """Normaliza espaços nas extremidades e caixa para consultas públicas tolerantes."""
    return codigo.strip().upper()


def gerar_url_validacao_qrcode(codigo_verificacao: str) -> str:
    """Compõe a URL institucional de validação pública para incorporação no QR Code."""
    base_url = (os.getenv("SGA_DOC_DISCENTE_VALIDACAO_BASE_URL") or _DEFAULT_QRCODE_BASE_URL).rstrip("/")
    return f"{base_url}/{codigo_verificacao}"


def gerar_assinatura_icp_brasil(
    hash_sha256: str,
    carimbo_tempo: str,
    portaria_referencia: str,
    codigo_verificacao: str,
) -> str:
    """Gera assinatura institucional determinística de 128 hex chars (HMAC-SHA512)."""
    mensagem = f"{hash_sha256}|{carimbo_tempo}|{portaria_referencia}|{codigo_verificacao}"
    return hmac.new(_obter_segredo_icp(), mensagem.encode("utf-8"), hashlib.sha512).hexdigest()


def verificar_assinatura_icp_brasil(
    assinatura_armazenada: str,
    hash_sha256: str,
    carimbo_tempo: str,
    portaria_referencia: str,
    codigo_verificacao: str,
) -> bool:
    """Valida a assinatura institucional em tempo constante contra ataques de temporização."""
    esperada = gerar_assinatura_icp_brasil(
        hash_sha256=hash_sha256,
        carimbo_tempo=carimbo_tempo,
        portaria_referencia=portaria_referencia,
        codigo_verificacao=codigo_verificacao,
    )
    return hmac.compare_digest(assinatura_armazenada, esperada)


def mascarar_nome_lgpd(nome_completo: str) -> str:
    """Aplica minimização LGPD preservando o primeiro nome e mascarando sobrenomes."""
    partes = [parte for parte in nome_completo.strip().split() if parte]
    if not partes:
        return "Titular não informado"
    if len(partes) == 1:
        primeiro = partes[0]
        if len(primeiro) <= 2:
            return primeiro[0] + "***"
        return primeiro[:2] + "***"

    mascaradas = [partes[0]]
    for parte in partes[1:]:
        if len(parte) <= 2:
            mascaradas.append(parte[0] + "*")
        else:
            mascaradas.append(parte[0] + "***")
    return " ".join(mascaradas)
