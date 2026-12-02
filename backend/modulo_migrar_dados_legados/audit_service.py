"""Serviço de auditoria e trilha LGPD para operações de migração."""

from datetime import datetime, timezone
from typing import Any


class MigrationAuditService:
    """Registra eventos de execução e consulta de lotes sem expor dados sensíveis."""

    def __init__(self) -> None:
        self._events: list[dict[str, Any]] = []

    def log_event(self, action: str, actor: str, batch_id: str, details: dict[str, Any]) -> None:
        """Registra um evento de auditoria com timestamp UTC."""
        self._events.append(
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "action": action,
                "actor": actor,
                "batch_id": batch_id,
                "details": details,
            }
        )

    def list_events(self) -> list[dict[str, Any]]:
        """Retorna cópia dos eventos registrados."""
        return list(self._events)

    def clear(self) -> None:
        """Limpa os eventos em memória (uso em testes)."""
        self._events.clear()


audit_service = MigrationAuditService()
