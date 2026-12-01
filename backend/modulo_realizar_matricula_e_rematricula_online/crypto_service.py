"""Serviço criptográfico de autenticidade para comprovantes digitais de matrícula (SGA-28)."""

from datetime import datetime, timezone
import hashlib
import json
import secrets
from typing import Any, Optional


def serializar_conteudo_canonico(dados: dict[str, Any]) -> str:
    """Serializa payload oficial em JSON canônico determinístico (chaves ordenadas, sem espaços)."""
    return json.dumps(dados, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def calcular_hash_sha256(conteudo_canonico: str) -> str:
    """Calcula resumo criptográfico SHA-256 em hexadecimal minúsculo."""
    return hashlib.sha256(conteudo_canonico.encode("utf-8")).hexdigest()


def gerar_codigo_verificacao(ano: Optional[int] = None) -> str:
    """Gera código único institucional no padrão MAT-{ANO}-{12 HEX}."""
    ano_ref = ano if ano is not None else datetime.now(timezone.utc).year
    sufixo = secrets.token_hex(6).upper()
    return f"MAT-{ano_ref}-{sufixo}"


def gerar_url_validacao_qrcode(codigo_verificacao: str) -> str:
    """Monta a URL pública de validação por QR Code do comprovante de matrícula."""
    return f"/api/matriculas/comprovantes/validar/{codigo_verificacao}"
