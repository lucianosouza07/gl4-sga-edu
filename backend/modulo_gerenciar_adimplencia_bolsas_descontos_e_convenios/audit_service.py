"""Serviço de trilha imutável de auditoria, extração de IP e sanitização LGPD/bancária."""

from decimal import Decimal
import json
from typing import Any, Optional
from fastapi import Request

_CHAVES_SENSIVEIS: frozenset[str] = frozenset({
    "senha",
    "senha_hash",
    "password",
    "token",
    "tokenmfa",
    "secret",
    "authorization",
    "cpf",
    "email",
    "telefone",
    "data_nascimento",
    "linha_digitavel_boleto",
    "payload_pix_copia_cola",
    "dados_bancarios",
})


def extrair_ip_origem(request: Optional[Request]) -> str:
    """Extrai o endereço IP de origem da requisição HTTP considerando proxy reverso."""
    if request is None:
        return "127.0.0.1"
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        primeiro_ip = forwarded_for.split(",")[0].strip()
        if primeiro_ip:
            return primeiro_ip[:45]
    if request.client and request.client.host:
        return str(request.client.host)[:45]
    return "127.0.0.1"


def _normalizar_valor_auditoria(valor: Any) -> Any:
    if isinstance(valor, Decimal):
        return f"{valor:.2f}"
    if isinstance(valor, dict):
        return sanitizar_payload_auditoria(valor)
    if isinstance(valor, list):
        return [_normalizar_valor_auditoria(item) for item in valor]
    if isinstance(valor, bytes):
        return f"<bytes:{len(valor)}>"
    return valor


def sanitizar_payload_auditoria(dados: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
    """Remove ou mascara chaves sensíveis LGPD/bancárias antes da persistência na trilha imutável."""
    if dados is None:
        return None
    sanitizado: dict[str, Any] = {}
    for chave, valor in dados.items():
        if chave.lower() in _CHAVES_SENSIVEIS:
            sanitizado[chave] = "[REDACTED]"
        else:
            sanitizado[chave] = _normalizar_valor_auditoria(valor)
    return sanitizado


def serializar_auditoria_json(dados: Optional[dict[str, Any]]) -> Optional[str]:
    """Serializa payload sanitizado para armazenamento em LogAuditoriaSistema."""
    if dados is None:
        return None
    limpo = sanitizar_payload_auditoria(dados)
    return json.dumps(limpo, ensure_ascii=False, sort_keys=True)
