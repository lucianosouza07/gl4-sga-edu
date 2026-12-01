"""Repositório em memória para requerimentos acadêmicos."""

from datetime import datetime, timezone
from typing import Dict, List, Optional
from uuid import uuid4

from .schemas import RequerimentoResponse, StatusRequerimento


class RequerimentoRepository:
    """Gerencia persistência em memória e geração de protocolo único."""

    def __init__(self) -> None:
        self._por_protocolo: Dict[str, RequerimentoResponse] = {}
        self._sequencial: int = 0

    def gerar_protocolo(self) -> str:
        """Gera um número de protocolo único no formato REQ-YYYYMMDD-XXXXXX."""
        self._sequencial += 1
        data_str = datetime.now(timezone.utc).strftime("%Y%m%d")
        return f"REQ-{data_str}-{self._sequencial:06d}"

    @staticmethod
    def novo_id() -> str:
        """Gera identificador único."""
        return str(uuid4())

    def salvar(self, requerimento: RequerimentoResponse) -> RequerimentoResponse:
        """Persiste ou atualiza um requerimento indexado pelo protocolo."""
        self._por_protocolo[requerimento.protocolo] = requerimento
        return requerimento

    def buscar_por_protocolo(self, protocolo: str) -> Optional[RequerimentoResponse]:
        """Busca um requerimento pelo número de protocolo."""
        return self._por_protocolo.get(protocolo)

    def listar(
        self,
        discente_id: Optional[str] = None,
        status_filtro: Optional[StatusRequerimento] = None,
    ) -> List[RequerimentoResponse]:
        """Lista requerimentos com filtros opcionais de discente e status."""
        itens = list(self._por_protocolo.values())
        if discente_id is not None:
            itens = [r for r in itens if r.discente_id == discente_id]
        if status_filtro is not None:
            itens = [r for r in itens if r.status == status_filtro]
        return sorted(itens, key=lambda r: r.criado_em, reverse=True)

    def limpar(self) -> None:
        """Limpa o repositório (uso em testes)."""
        self._por_protocolo.clear()
        self._sequencial = 0
