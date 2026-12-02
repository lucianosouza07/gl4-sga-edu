"""Repositório em memória para conciliação bancária e cobrança automatizada."""

from typing import Dict, List, Optional, Set

from .schemas import (
    AuditoriaRegistro,
    DivergenciaConciliacao,
    NotificacaoCobranca,
    TituloCobranca,
)


class ConciliacaoRepository:
    """Armazena títulos, eventos idempotentes, divergências, notificações e auditoria."""

    def __init__(self) -> None:
        self.titulos: Dict[str, TituloCobranca] = {}
        self.titulos_por_transacao: Dict[str, str] = {}
        self.eventos_processados: Set[str] = set()
        self.divergencias: List[DivergenciaConciliacao] = []
        self.notificacoes: List[NotificacaoCobranca] = []
        self.auditorias: List[AuditoriaRegistro] = []

    def limpar(self) -> None:
        self.titulos.clear()
        self.titulos_por_transacao.clear()
        self.eventos_processados.clear()
        self.divergencias.clear()
        self.notificacoes.clear()
        self.auditorias.clear()

    def salvar_titulo(self, titulo: TituloCobranca) -> TituloCobranca:
        self.titulos[titulo.id] = titulo
        self.titulos_por_transacao[titulo.transaction_id] = titulo.id
        return titulo

    def buscar_por_transaction_id(self, transaction_id: str) -> Optional[TituloCobranca]:
        titulo_id = self.titulos_por_transacao.get(transaction_id)
        if not titulo_id:
            return None
        return self.titulos.get(titulo_id)

    def listar_titulos(self) -> List[TituloCobranca]:
        return list(self.titulos.values())

    def listar_titulos_por_aluno(self, aluno_id: str) -> List[TituloCobranca]:
        return [t for t in self.titulos.values() if t.aluno_id == aluno_id]

    def evento_ja_processado(self, event_id: str) -> bool:
        return event_id in self.eventos_processados

    def registrar_evento_processado(self, event_id: str) -> None:
        self.eventos_processados.add(event_id)

    def registrar_divergencia(self, divergencia: DivergenciaConciliacao) -> None:
        self.divergencias.append(divergencia)

    def registrar_notificacao(self, notificacao: NotificacaoCobranca) -> None:
        self.notificacoes.append(notificacao)

    def registrar_auditoria(self, registro: AuditoriaRegistro) -> None:
        self.auditorias.append(registro)


default_repository = ConciliacaoRepository()
