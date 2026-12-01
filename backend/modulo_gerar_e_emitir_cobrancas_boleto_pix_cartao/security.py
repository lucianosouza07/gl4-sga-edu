"""Autenticação e controle de acesso RBAC para o módulo de cobranças."""

from dataclasses import dataclass
from fastapi import Header, HTTPException, status


PERFIS_AUTORIZADOS = {"financeiro", "admin"}


@dataclass(frozen=True)
class UsuarioAutenticado:
    usuario_id: str
    perfil: str


def exigir_perfil_financeiro(
    x_user_id: str = Header(default=""),
    x_user_role: str = Header(default=""),
) -> UsuarioAutenticado:
    """Valida se o usuário possui perfil financeiro ou admin."""
    if not x_user_id or not x_user_role:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciais de autenticação ausentes.",
        )
    perfil_normalizado = x_user_role.strip().lower()
    if perfil_normalizado not in PERFIS_AUTORIZADOS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso negado: perfil sem permissão para operações de cobrança.",
        )
    return UsuarioAutenticado(usuario_id=x_user_id.strip(), perfil=perfil_normalizado)
