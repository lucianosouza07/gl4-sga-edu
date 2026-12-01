"""Serviço de trilha imutável de auditoria, extração de IP e sanitização LGPD para dashboards."""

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


def sanitizar_payload_auditoria(dados: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
    """Remove ou mascara chaves sensíveis antes da persistência na trilha imutável."""
    if dados is None:
        return None
    sanitizado: dict[str, Any] = {}
    for chave, valor in dados.items():
        if chave.lower() in _CHAVES_SENSIVEIS:
            sanitizado[chave] = "[REDACTED]"
        elif isinstance(valor, dict):
            sanitizado[chave] = sanitizar_payload_auditoria(valor)
        elif isinstance(valor, list):
            sanitizado[chave] = [
                sanitizar_payload_auditoria(item) if isinstance(item, dict) else item
                for item in valor
            ]
        elif isinstance(valor, bytes):
            sanitizado[chave] = f"<bytes:{len(valor)}>"
        else:
            sanitizado[chave] = valor
    return sanitizado


def serializar_auditoria_json(dados: Optional[dict[str, Any]]) -> Optional[str]:
    """Serializa payload sanitizado para armazenamento em LogAuditoriaSistema."""
    if dados is None:
        return None
    limpo = sanitizar_payload_auditoria(dados)
    return json.dumps(limpo, ensure_ascii=False, sort_keys=True)
