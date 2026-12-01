"""Serviço de trilha de auditoria para requerimentos acadêmicos."""

from datetime import datetime, timezone
from typing import Any, Dict, List


class AuditService:
    """Registra eventos de auditoria em memória para rastreabilidade."""

    def __init__(self) -> None:
        self._events: List[Dict[str, Any]] = []

    def registrar(
        self,
        acao: str,
        usuario_id: str,
        papel: str,
        protocolo: str,
        detalhes: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        """Registra um evento de auditoria com timestamp UTC."""
        evento = {
            "acao": acao,
            "usuario_id": usuario_id,
            "papel": papel,
            "protocolo": protocolo,
            "detalhes": detalhes or {},
            "registrado_em": datetime.now(timezone.utc),
        }
        self._events.append(evento)
        return evento

    def listar_eventos(self, protocolo: str | None = None) -> List[Dict[str, Any]]:
        """Retorna eventos registrados, opcionalmente filtrados por protocolo."""
        if protocolo is None:
            return list(self._events)
        return [e for e in self._events if e["protocolo"] == protocolo]

    def limpar(self) -> None:
        """Limpa os eventos (uso em testes)."""
        self._events.clear()
