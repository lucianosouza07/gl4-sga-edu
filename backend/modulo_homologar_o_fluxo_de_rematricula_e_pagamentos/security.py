"""Tokens Bearer HMAC-SHA256 e guardião RBAC (Secretaria/Financeiro/Admin) para SGA-42."""

import base64
from dataclasses import dataclass
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Any, Optional
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

try:
    from .repository import HomologacaoRepository, get_repository
    from .schemas import PERFIS_HOMOLOGACAO_AUTORIZADOS
except ImportError:
    from repository import HomologacaoRepository, get_repository
    from schemas import PERFIS_HOMOLOGACAO_AUTORIZADOS

_EPHEMERAL_SECRET = secrets.token_hex(32)
_bearer_scheme = HTTPBearer(auto_error=False)


def _obter_segredo_sessao() -> bytes:
    return (os.getenv("SGA_SESSION_SECRET") or _EPHEMERAL_SECRET).encode("utf-8")


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(texto: str) -> bytes:
    return base64.urlsafe_b64decode((texto + "=" * (-len(texto) % 4)).encode("ascii"))


def criar_token_sessao(usuario_id: int, perfil_id: int, ttl_segundos: int = 3600) -> str:
    payload = {"uid": int(usuario_id), "pid": int(perfil_id), "exp": int(time.time()) + ttl_segundos}
    corpo = _b64url_encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    assinatura = hmac.new(_obter_segredo_sessao(), corpo.encode("ascii"), hashlib.sha256).digest()
    return f"{corpo}.{_b64url_encode(assinatura)}"


def decodificar_token_sessao(token: str) -> Optional[dict[str, Any]]:
    try:
        corpo, assinatura_b64 = token.strip().split(".", 1)
        esperada = hmac.new(_obter_segredo_sessao(), corpo.encode("ascii"), hashlib.sha256).digest()
        if not hmac.compare_digest(esperada, _b64url_decode(assinatura_b64)):
            return None
        payload = json.loads(_b64url_decode(corpo).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


@dataclass(frozen=True)
class OperadorHomologacaoAutenticado:
    usuario_id: int
    perfil_id: int


def require_homologacao_operador(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    repo: HomologacaoRepository = Depends(get_repository),
) -> OperadorHomologacaoAutenticado:
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Autenticação obrigatória ou token inválido.")
    payload = decodificar_token_sessao(credentials.credentials)
    if not payload or "uid" not in payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Autenticação obrigatória ou token inválido.")
    usuario = repo.buscar_usuario_por_id(int(payload["uid"]))
    if usuario is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Autenticação obrigatória ou token inválido.")
    if int(usuario["statusCONTA"]) != 1:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Conta de usuário inativa ou suspensa.")
    if int(usuario["perfil_RBAC"]) not in PERFIS_HOMOLOGACAO_AUTORIZADOS:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acesso restrito a Secretaria, Financeiro e Admin.")
    return OperadorHomologacaoAutenticado(usuario_id=int(usuario["id_usuario"]), perfil_id=int(usuario["perfil_RBAC"]))
