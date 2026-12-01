"""Serviço de sanitização LGPD para trilha de auditoria e extração de IP (SGA-34)."""

import json
from typing import Any, Optional
from fastapi import Request

CAMPOS_SENSIVEIS_LGPD: frozenset[str] = frozenset(
    {
        "cpf",
        "email",
        "telefone",
        "data_nascimento",
        "login",
        "senha",
        "senha_inicial",
        "senha_hash",
        "token",
        "tokenmfa",
        "token_mfa",
        "authorization",
    }
)


def extrair_ip_origem(request: Optional[Request]) -> str:
    if request is None:
        return "127.0.0.1"
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        primeiro_ip = forwarded.split(",")[0].strip()
        if primeiro_ip:
            return primeiro_ip[:45]
    if request.client and request.client.host:
        return str(request.client.host)[:45]
    return "127.0.0.1"


def _sanitizar_recursivo(objeto: Any) -> Any:
    if isinstance(objeto, dict):
        return {
            chave: _sanitizar_recursivo(valor)
            for chave, valor in objeto.items()
            if str(chave).lower() not in CAMPOS_SENSIVEIS_LGPD
        }
    if isinstance(objeto, list):
        return [_sanitizar_recursivo(item) for item in objeto]
    return objeto


def serializar_snapshot_auditoria(dados: Optional[dict[str, Any]]) -> Optional[str]:
    if dados is None:
        return None
    return json.dumps(_sanitizar_recursivo(dados), ensure_ascii=False, sort_keys=True)
