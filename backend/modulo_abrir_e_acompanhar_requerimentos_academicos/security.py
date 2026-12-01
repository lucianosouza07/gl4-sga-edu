"""Autenticação e controle de acesso baseado em papéis (RBAC)."""

from dataclasses import dataclass
from fastapi import Header, HTTPException, status

PAPEIS_ANALISE = {"secretaria", "coordenacao"}
PAPEIS_VALIDOS = {"discente", "secretaria", "coordenacao"}


@dataclass(frozen=True)
class UsuarioAutenticado:
    """Representa o usuário autenticado extraído do contexto da requisição."""

    id: str
    papel: str


def get_current_user(
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
    x_user_role: str | None = Header(default=None, alias="X-User-Role"),
) -> UsuarioAutenticado:
    """Extrai e valida o usuário autenticado a partir dos cabeçalhos da requisição."""
    if not x_user_id or not x_user_role:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciais de autenticação ausentes.",
        )
    papel = x_user_role.strip().lower()
    if papel not in PAPEIS_VALIDOS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Papel de usuário inválido.",
        )
    return UsuarioAutenticado(id=x_user_id.strip(), papel=papel)


def exigir_papel_analise(usuario: UsuarioAutenticado) -> None:
    """Garante que o usuário possui papel autorizado para despachar requerimentos."""
    if usuario.papel not in PAPEIS_ANALISE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Apenas secretaria ou coordenação podem despachar requerimentos.",
        )
