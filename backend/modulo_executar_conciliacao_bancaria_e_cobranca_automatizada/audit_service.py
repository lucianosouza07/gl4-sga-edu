"""Serviço de trilha de auditoria para operações de conciliação e cobrança."""

from datetime import datetime, timezone
from typing import Any, Dict
from uuid import uuid4

from .repository import ConciliacaoRepository
from .schemas import AuditoriaRegistro


class AuditService:
    """Registra eventos imutáveis de auditoria no repositório."""

    def __init__(self, repository: ConciliacaoRepository) -> None:
        self.repository = repository

    def registrar(
        self,
        acao: str,
        ator: str,
        referencia_id: str,
        detalhes: Dict[str, Any],
    ) -> AuditoriaRegistro:
        registro = AuditoriaRegistro(
            id=f"aud_{uuid4().hex[:12]}",
            acao=acao,
            ator=ator,
            referencia_id=referencia_id,
            detalhes=detalhes,
            timestamp=datetime.now(timezone.utc),
        )
        self.repository.registrar_auditoria(registro)
        return registro
