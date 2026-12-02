"""Controle de acesso RBAC para o módulo de migração de dados legados."""

from fastapi import Header, HTTPException, status

ALLOWED_ROLES = {"ADMIN", "TI"}


def require_migration_role(
    x_user_role: str = Header(default="", alias="X-User-Role"),
    x_user_id: str = Header(default="system-operator", alias="X-User-Id"),
) -> str:
    """Valida se o operador possui perfil ADMIN ou TI e retorna seu identificador."""
    role = x_user_role.strip().upper()
    if role not in ALLOWED_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso negado: perfil ADMIN ou TI exigido para migração de dados legados.",
        )
    return x_user_id.strip() or "system-operator"
