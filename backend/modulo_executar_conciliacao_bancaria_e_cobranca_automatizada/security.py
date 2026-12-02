"""Controle de acesso RBAC e validação de webhook para conciliação bancária."""

import os
from typing import Optional

from fastapi import Header, HTTPException, status

PERFIS_AUTORIZADOS = {"financeiro", "admin", "coordenacao"}
WEBHOOK_SECRET_PADRAO = os.getenv("CONCILIACAO_WEBHOOK_SECRET", "sga-webhook-secret")


def exigir_perfil_financeiro(
    x_user_role: Optional[str] = Header(default=None, alias="X-User-Role"),
    x_user_id: Optional[str] = Header(default="sistema", alias="X-User-Id"),
) -> str:
    """Valida se o chamador possui perfil autorizado para operações financeiras."""
    if not x_user_role or x_user_role.lower() not in PERFIS_AUTORIZADOS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso negado: perfil sem permissão financeira.",
        )
    return x_user_id or "sistema"


def validar_webhook_secret(
    x_webhook_secret: Optional[str] = Header(default=None, alias="X-Webhook-Secret"),
) -> None:
    """Valida o segredo compartilhado do gateway financeiro no webhook."""
    if x_webhook_secret != WEBHOOK_SECRET_PADRAO:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Assinatura de webhook inválida.",
        )
