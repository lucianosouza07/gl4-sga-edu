"""Tokens Bearer HMAC-SHA256 e guardiões RBAC (Professor/Secretaria/Admin) para SGA-32."""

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
    from .repository import DiarioClasseRepository, get_repository
    from .schemas import (
        PERFIL_PROFESSOR,
        PERFIS_DIARIO_AUTORIZADOS,
        PERFIS_OPERADORES_AUTORIZADOS,
    )
except ImportError:
    from repository import DiarioClasseRepository, get_repository
    from schemas import (
        PERFIL_PROFESSOR,
        PERFIS_DIARIO_AUTORIZADOS,
        PERFIS_OPERADORES_AUTORIZADOS,
    )

_EPHEMERAL_SECRET = secrets.token_hex(32)
_bearer_scheme = HTTPBearer(auto_error=False)


def _obter_segredo_sessao() -> bytes:
    segredo = os.getenv("SGA_SESSION_SECRET") or _EPHEMERAL_SECRET
    return segredo.encode("utf-8")


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(texto: str) -> bytes:
    padding = "=" * (-len(texto) % 4)
    return base64.urlsafe_b64decode((texto + padding).encode("ascii"))


def criar_token_sessao(usuario_id: int, perfil_id: int, ttl_segundos: int = 3600) -> str:
    payload = {"uid": int(usuario_id), "pid": int(perfil_id), "exp": int(time.time()) + ttl_segundos}
    corpo = _b64url_encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    assinatura = hmac.new(_obter_segredo_sessao(), corpo.encode("ascii"), hashlib.sha256).digest()
    return f"{corpo}.{_b64url_encode(assinatura)}"


def decodificar_token_sessao(token: str) -> Optional[dict[str, Any]]:
    try:
        corpo, assinatura_b64 = token.strip().split(".", 1)
        esperada = hmac.new(_obter_segredo_sessao(), corpo.encode("ascii"), hashlib.sha256).digest()
        recebida = _b64url_decode(assinatura_b64)
        if not hmac.compare_digest(esperada, recebida):
            return None
        payload = json.loads(_b64url_decode(corpo).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


@dataclass(frozen=True)
class UsuarioDiarioAutenticado:
    usuario_id: int
    login: str
    perfil_id: int
    perfil_nome: str
    status_conta: int
    professor_id: Optional[int] = None


def _autenticar_base(
    credentials: Optional[HTTPAuthorizationCredentials],
    repo: DiarioClasseRepository,
) -> dict[str, Any]:
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autenticação obrigatória ou token inválido.",
        )
    payload = decodificar_token_sessao(credentials.credentials)
    if not payload or "uid" not in payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autenticação obrigatória ou token inválido.",
        )
    usuario = repo.buscar_usuario_por_id(int(payload["uid"]))
    if usuario is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autenticação obrigatória ou token inválido.",
        )
    if int(usuario["statusCONTA"]) != 1:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Conta de usuário inativa ou suspensa.",
        )
    return usuario


def require_docente_ou_operador(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    repo: DiarioClasseRepository = Depends(get_repository),
) -> UsuarioDiarioAutenticado:
    usuario = _autenticar_base(credentials, repo)
    perfil_id = int(usuario["perfil_RBAC"])
    if perfil_id not in PERFIS_DIARIO_AUTORIZADOS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso restrito aos perfis Professor, Secretaria e Admin.",
        )
    professor_id: Optional[int] = None
    if perfil_id == PERFIL_PROFESSOR:
        prof = repo.buscar_professor_por_usuario_id(int(usuario["id_usuario"]))
        if prof is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Usuário com perfil Professor sem registro docente vinculado.",
            )
        professor_id = int(prof["id"])

    return UsuarioDiarioAutenticado(
        usuario_id=int(usuario["id_usuario"]),
        login=str(usuario["login"]),
        perfil_id=perfil_id,
        perfil_nome=str(usuario["nome_perfil"]),
        status_conta=int(usuario["statusCONTA"]),
        professor_id=professor_id,
    )


def require_secretaria_ou_admin(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    repo: DiarioClasseRepository = Depends(get_repository),
) -> UsuarioDiarioAutenticado:
    usuario = _autenticar_base(credentials, repo)
    perfil_id = int(usuario["perfil_RBAC"])
    if perfil_id not in PERFIS_OPERADORES_AUTORIZADOS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso restrito aos perfis Secretaria e Admin.",
        )
    return UsuarioDiarioAutenticado(
        usuario_id=int(usuario["id_usuario"]),
        login=str(usuario["login"]),
        perfil_id=perfil_id,
        perfil_nome=str(usuario["nome_perfil"]),
        status_conta=int(usuario["statusCONTA"]),
        professor_id=None,
    )
