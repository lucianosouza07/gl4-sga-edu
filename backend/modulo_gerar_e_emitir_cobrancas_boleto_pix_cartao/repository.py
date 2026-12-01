"""Repositório em memória para cobranças emitidas."""

from typing import Dict, List, Optional
from .schemas import CobrancaResponse, ModalidadeCobranca, StatusCobranca


class CobrancaRepository:
    """Armazena e consulta cobranças com suporte a filtros."""

    def __init__(self) -> None:
        self._cobrancas: Dict[str, CobrancaResponse] = {}

    def salvar(self, cobranca: CobrancaResponse) -> CobrancaResponse:
        self._cobrancas[cobranca.id] = cobranca
        return cobranca

    def buscar_por_id(self, cobranca_id: str) -> Optional[CobrancaResponse]:
        return self._cobrancas.get(cobranca_id)

    def buscar_por_referencia(self, referencia_id: str) -> List[CobrancaResponse]:
        return [c for c in self._cobrancas.values() if c.referencia_id == referencia_id]

    def listar(
        self,
        aluno_id: Optional[str] = None,
        referencia_id: Optional[str] = None,
        status: Optional[StatusCobranca] = None,
        modalidade: Optional[ModalidadeCobranca] = None,
    ) -> List[CobrancaResponse]:
        resultado = list(self._cobrancas.values())
        if aluno_id:
            resultado = [c for c in resultado if c.aluno_id == aluno_id]
        if referencia_id:
            resultado = [c for c in resultado if c.referencia_id == referencia_id]
        if status:
            resultado = [c for c in resultado if c.status == status]
        if modalidade:
            resultado = [c for c in resultado if c.modalidade == modalidade]
        return resultado

    def limpar(self) -> None:
        self._cobrancas.clear()
