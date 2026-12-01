"""Tokens Bearer HMAC-SHA256 e guardiões RBAC para Planos e Materiais (SGA-34)."""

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
    from .repository import PlanosMateriaisRepository, get_repository
    from .schemas import (
        PERFIL_ALUNO,
        PERFIL_PROFESSOR,
        PERFIS_ESCRITA_AUTORIZADOS,
        PERFIS_LEITURA_AUTORIZADOS,
        PERFIS_OPERADORES_AUTORIZADOS,
    )
except ImportError:
    from repository import PlanosMateriaisRepository, get_repository
    from schemas import (
        PERFIL_ALUNO,
        PERFIL_PROFESSOR,
        PERFIS_ESCRITA_AUTORIZADOS,
        PERFIS_LEITURA_AUTORIZADOS,
        PERFIS_OPERADORES_AUTORIZADOS,
    )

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
class UsuarioPlanoAutenticado:
    usuario_id: int
    perfil_id: int
    professor_id: Optional[int] = None
    aluno_matricula: Optional[int] = None


def _autenticar_base(credentials: Optional[HTTPAuthorizationCredentials], repo: PlanosMateriaisRepository) -> dict[str, Any]:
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
    return usuario


def require_leitura_turma(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    repo: PlanosMateriaisRepository = Depends(get_repository),
) -> UsuarioPlanoAutenticado:
    usuario = _autenticar_base(credentials, repo)
    pid = int(usuario["perfil_RBAC"])
    if pid not in PERFIS_LEITURA_AUTORIZADOS:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Perfil sem permissão.")
    prof_id = None
    aluno_mat = None
    if pid == PERFIL_PROFESSOR:
        prof = repo.buscar_professor_por_usuario_id(int(usuario["id_usuario"]))
        prof_id = int(prof["id"]) if prof else None
    elif pid == PERFIL_ALUNO:
        aluno = repo.buscar_aluno_por_usuario_id(int(usuario["id_usuario"]))
        aluno_mat = int(aluno["matricula"]) if aluno else None
    return UsuarioPlanoAutenticado(usuario_id=int(usuario["id_usuario"]), perfil_id=pid, professor_id=prof_id, aluno_matricula=aluno_mat)


def require_escrita_turma(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    repo: PlanosMateriaisRepository = Depends(get_repository),
) -> UsuarioPlanoAutenticado:
    usuario = _autenticar_base(credentials, repo)
    pid = int(usuario["perfil_RBAC"])
    if pid not in PERFIS_ESCRITA_AUTORIZADOS:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acesso restrito a docentes e operadores.")
    prof_id = None
    if pid == PERFIL_PROFESSOR:
        prof = repo.buscar_professor_por_usuario_id(int(usuario["id_usuario"]))
        if prof is None:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Docente sem registro vinculado.")
        prof_id = int(prof["id"])
    return UsuarioPlanoAutenticado(usuario_id=int(usuario["id_usuario"]), perfil_id=pid, professor_id=prof_id)


def require_secretaria_ou_admin(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    repo: PlanosMateriaisRepository = Depends(get_repository),
) -> UsuarioPlanoAutenticado:
    usuario = _autenticar_base(credentials, repo)
    pid = int(usuario["perfil_RBAC"])
    if pid not in PERFIS_OPERADORES_AUTORIZADOS:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acesso restrito aos perfis Secretaria e Admin.")
    return UsuarioPlanoAutenticado(usuario_id=int(usuario["id_usuario"]), perfil_id=pid)
