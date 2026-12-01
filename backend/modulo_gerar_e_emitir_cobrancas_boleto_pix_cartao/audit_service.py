"""Serviço de auditoria para operações de cobrança."""

from datetime import datetime, timezone
from typing import Any, Dict, List
import uuid


class AuditService:
    """Registra eventos de auditoria de emissão, falha e cancelamento."""

    def __init__(self) -> None:
        self._eventos: List[Dict[str, Any]] = []

    def registrar(
        self,
        acao: str,
        cobranca_id: str,
        usuario_id: str,
        perfil: str,
        detalhes: str = "",
    ) -> Dict[str, Any]:
        evento = {
            "id": str(uuid.uuid4()),
            "acao": acao,
            "cobranca_id": cobranca_id,
            "usuario_id": usuario_id,
            "perfil": perfil,
            "detalhes": detalhes,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        self._eventos.append(evento)
        return evento

    def listar(self) -> List[Dict[str, Any]]:
        return list(self._eventos)

    def limpar(self) -> None:
        self._eventos.clear()
