"""Tokens Bearer HMAC-SHA256 e guardiões RBAC dual (Aluno/Secretaria/Admin) para SGA-28."""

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
    from .repository import MatriculaOnlineRepository, get_repository
    from .schemas import (
        PERFIL_ALUNO,
        PERFIS_MATRICULA_AUTORIZADOS,
        PERFIS_OPERADORES_AUTORIZADOS,
    )
except ImportError:
    from repository import MatriculaOnlineRepository, get_repository
    from schemas import (
        PERFIL_ALUNO,
        PERFIS_MATRICULA_AUTORIZADOS,
        PERFIS_OPERADORES_AUTORIZADOS,
    )

HTTP_422 = getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422)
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
    """Emite token Bearer assinado via HMAC-SHA256 com validade explícita."""
    payload = {
        "uid": int(usuario_id),
        "pid": int(perfil_id),
        "exp": int(time.time()) + ttl_segundos,
    }
    corpo = _b64url_encode(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    assinatura = hmac.new(
        _obter_segredo_sessao(), corpo.encode("ascii"), hashlib.sha256
    ).digest()
    return f"{corpo}.{_b64url_encode(assinatura)}"


def decodificar_token_sessao(token: str) -> Optional[dict[str, Any]]:
    """Valida assinatura HMAC-SHA256 e expiração do token, retornando o payload ou None."""
    try:
        corpo, assinatura_b64 = token.strip().split(".", 1)
        esperada = hmac.new(
            _obter_segredo_sessao(), corpo.encode("ascii"), hashlib.sha256
        ).digest()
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
class UsuarioAutenticado:
    """Identidade autenticada e verificada para operações de matrícula/rematrícula."""

    usuario_id: int
    login: str
    perfil_id: int
    perfil_nome: str
    status_conta: int
    aluno_matricula: Optional[int] = None


def _autenticar_usuario_base(
    credentials: Optional[HTTPAuthorizationCredentials],
    repo: MatriculaOnlineRepository,
) -> dict[str, Any]:
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials
    ):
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


def require_aluno_ou_operador(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    repo: MatriculaOnlineRepository = Depends(get_repository),
) -> UsuarioAutenticado:
    """Permite acesso a Aluno ativo (própria matrícula) ou Secretaria/Admin ativos."""
    usuario = _autenticar_usuario_base(credentials, repo)
    perfil_id = int(usuario["perfil_RBAC"])
    if perfil_id not in PERFIS_MATRICULA_AUTORIZADOS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso restrito aos perfis Aluno, Secretaria e Admin.",
        )

    aluno_matricula: Optional[int] = None
    if perfil_id == PERFIL_ALUNO:
        aluno = repo.buscar_aluno_por_usuario_id(int(usuario["id_usuario"]))
        if aluno is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Usuário com perfil Aluno sem registro discente vinculado.",
            )
        aluno_matricula = int(aluno["matricula"])

    return UsuarioAutenticado(
        usuario_id=int(usuario["id_usuario"]),
        login=str(usuario["login"]),
        perfil_id=perfil_id,
        perfil_nome=str(usuario["nome_perfil"]),
        status_conta=int(usuario["statusCONTA"]),
        aluno_matricula=aluno_matricula,
    )


def require_secretaria_ou_admin(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    repo: MatriculaOnlineRepository = Depends(get_repository),
) -> UsuarioAutenticado:
    """Restringe acesso exclusivamente a operadores ativos de Secretaria ou Admin."""
    usuario = _autenticar_usuario_base(credentials, repo)
    perfil_id = int(usuario["perfil_RBAC"])
    if perfil_id not in PERFIS_OPERADORES_AUTORIZADOS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso restrito aos perfis Secretaria e Admin.",
        )

    return UsuarioAutenticado(
        usuario_id=int(usuario["id_usuario"]),
        login=str(usuario["login"]),
        perfil_id=perfil_id,
        perfil_nome=str(usuario["nome_perfil"]),
        status_conta=int(usuario["statusCONTA"]),
        aluno_matricula=None,
    )


def resolver_matricula_autorizada(
    ator: UsuarioAutenticado, aluno_matricula_solicitada: Optional[int]
) -> int:
    """Garante isolamento discente: Aluno opera só sobre si; Secretaria/Admin escolhem o aluno."""
    if ator.perfil_id == PERFIL_ALUNO:
        assert ator.aluno_matricula is not None
        if (
            aluno_matricula_solicitada is not None
            and int(aluno_matricula_solicitada) != ator.aluno_matricula
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Estudantes não têm permissão para consultar ou operar sobre a matrícula de terceiros.",
            )
        return ator.aluno_matricula

    if aluno_matricula_solicitada is None:
        raise HTTPException(
            status_code=HTTP_422,
            detail="Operadores administrativos devem informar o parâmetro aluno_matricula.",
        )
    return int(aluno_matricula_solicitada)
