"""Serviços de domínio para capacitação, checklist de Go-Live e operação assistida."""

from typing import Dict, List, Optional

from .models import (
    CategoriaChecklist,
    EventoGoLive,
    IncidenteOperacaoAssistida,
    ItemChecklistGoLive,
    PerfilOperacional,
    ProntidaoPerfil,
    RegistroCapacitacao,
    RelatorioEstabilizacao,
    SeveridadeIncidente,
    StatusCapacitacao,
    StatusChecklist,
    StatusGoLive,
    StatusIncidente,
    TrilhaTreinamento,
    _utcnow,
)


class GoLiveBlockedError(Exception):
    """Erro lançado quando uma operação de Go-Live ou encerramento está bloqueada."""


class TrainingService:
    """Gerencia trilhas de treinamento e aptidão por perfil operacional."""

    def __init__(self) -> None:
        self._trilhas: Dict[str, TrilhaTreinamento] = {}
        self._registros: Dict[str, RegistroCapacitacao] = {}

    def criar_trilha(
        self,
        titulo: str,
        perfil: PerfilOperacional,
        obrigatoria: bool = True,
        carga_horaria_minutos: int = 60,
    ) -> TrilhaTreinamento:
        trilha = TrilhaTreinamento(
            titulo=titulo,
            perfil=perfil,
            obrigatoria=obrigatoria,
            carga_horaria_minutos=carga_horaria_minutos,
        )
        self._trilhas[trilha.id] = trilha
        return trilha

    def registrar_participacao(
        self,
        trilha_id: str,
        usuario_id: str,
        perfil: PerfilOperacional,
        status: StatusCapacitacao,
    ) -> RegistroCapacitacao:
        if trilha_id not in self._trilhas:
            raise ValueError(f"Trilha '{trilha_id}' não encontrada.")

        concluido_em = _utcnow() if status == StatusCapacitacao.CONCLUIDO else None
        registro = RegistroCapacitacao(
            trilha_id=trilha_id,
            usuario_id=usuario_id,
            perfil=perfil,
            status=status,
            concluido_em=concluido_em,
        )
        self._registros[registro.id] = registro
        return registro

    def obter_prontidao_perfil(self, perfil: PerfilOperacional) -> ProntidaoPerfil:
        registros_perfil = [
            r
            for r in self._registros.values()
            if r.perfil == perfil and self._trilhas[r.trilha_id].obrigatoria
        ]
        total = len(registros_perfil)
        concluidos = sum(
            1 for r in registros_perfil if r.status == StatusCapacitacao.CONCLUIDO
        )
        percentual = round((concluidos / total) * 100.0, 2) if total > 0 else 0.0
        apto = total > 0 and concluidos == total
        return ProntidaoPerfil(
            perfil=perfil,
            total=total,
            concluidos=concluidos,
            percentual=percentual,
            apto=apto,
        )


class GoLiveService:
    """Gerencia o checklist de prontidão e a execução controlada do Go-Live."""

    def __init__(self) -> None:
        self._itens: Dict[str, ItemChecklistGoLive] = {}
        self._evento: EventoGoLive = EventoGoLive()

    def adicionar_item_checklist(
        self,
        categoria: CategoriaChecklist,
        descricao: str,
        obrigatorio: bool = True,
    ) -> ItemChecklistGoLive:
        item = ItemChecklistGoLive(
            categoria=categoria,
            descricao=descricao,
            obrigatorio=obrigatorio,
        )
        self._itens[item.id] = item
        return item

    def atualizar_item_checklist(
        self,
        item_id: str,
        status: StatusChecklist,
        evidencia: Optional[str] = None,
        validado_por: Optional[str] = None,
    ) -> ItemChecklistGoLive:
        if item_id not in self._itens:
            raise ValueError(f"Item de checklist '{item_id}' não encontrado.")

        item = self._itens[item_id]
        atualizado = item.model_copy(
            update={
                "status": status,
                "evidencia": evidencia,
                "validado_por": validado_por,
                "validado_em": _utcnow() if status != StatusChecklist.PENDENTE else None,
            }
        )
        self._itens[item_id] = atualizado

        if atualizado.obrigatorio and atualizado.status != StatusChecklist.APROVADO:
            if self._evento.status == StatusGoLive.AUTORIZADO:
                self._evento = self._evento.model_copy(
                    update={"status": StatusGoLive.BLOQUEADO}
                )
        return atualizado

    def verificar_prontidao_golive(self) -> tuple[bool, List[str]]:
        bloqueios = [
            f"{item.categoria.value}: {item.descricao} ({item.status.value})"
            for item in self._itens.values()
            if item.obrigatorio and item.status != StatusChecklist.APROVADO
        ]
        if not self._itens:
            bloqueios.append("Nenhum item de checklist cadastrado.")
        return (len(bloqueios) == 0, bloqueios)

    def executar_golive(
        self,
        responsavel_autorizacao: str,
        emitir_comunicado: bool = True,
    ) -> EventoGoLive:
        pronto, bloqueios = self.verificar_prontidao_golive()
        if not pronto:
            self._evento = self._evento.model_copy(
                update={"status": StatusGoLive.BLOQUEADO}
            )
            raise GoLiveBlockedError(
                "Go-Live bloqueado por pendências obrigatórias: "
                + "; ".join(bloqueios)
            )

        self._evento = self._evento.model_copy(
            update={
                "status": StatusGoLive.EXECUTADO,
                "responsavel_autorizacao": responsavel_autorizacao,
                "comunicado_emitido": emitir_comunicado,
                "executado_em": _utcnow(),
            }
        )
        return self._evento


class AssistedOperationService:
    """Gerencia incidentes e estabilização durante a operação assistida pós-virada."""

    def __init__(self) -> None:
        self._incidentes: Dict[str, IncidenteOperacaoAssistida] = {}

    def registrar_incidente(
        self,
        titulo: str,
        descricao: str,
        severidade: SeveridadeIncidente,
        perfil_afetado: PerfilOperacional,
        responsavel: Optional[str] = None,
    ) -> IncidenteOperacaoAssistida:
        incidente = IncidenteOperacaoAssistida(
            titulo=titulo,
            descricao=descricao,
            severidade=severidade,
            perfil_afetado=perfil_afetado,
            responsavel=responsavel,
        )
        self._incidentes[incidente.id] = incidente
        return incidente

    def atualizar_incidente(
        self,
        incidente_id: str,
        status: StatusIncidente,
        responsavel: Optional[str] = None,
    ) -> IncidenteOperacaoAssistida:
        if incidente_id not in self._incidentes:
            raise ValueError(f"Incidente '{incidente_id}' não encontrado.")

        incidente = self._incidentes[incidente_id]
        atualizado = incidente.model_copy(
            update={
                "status": status,
                "responsavel": responsavel or incidente.responsavel,
                "resolvido_em": _utcnow() if status == StatusIncidente.RESOLVIDO else None,
            }
        )
        self._incidentes[incidente_id] = atualizado
        return atualizado

    def encerrar_operacao_assistida(self) -> RelatorioEstabilizacao:
        pendentes_criticos = sum(
            1
            for inc in self._incidentes.values()
            if inc.severidade == SeveridadeIncidente.CRITICA
            and inc.status != StatusIncidente.RESOLVIDO
        )
        if pendentes_criticos > 0:
            raise GoLiveBlockedError(
                f"Não é possível encerrar a operação assistida: {pendentes_criticos} incidente(s) crítico(s) em aberto."
            )

        total = len(self._incidentes)
        resolvidos = sum(
            1 for inc in self._incidentes.values() if inc.status == StatusIncidente.RESOLVIDO
        )
        return RelatorioEstabilizacao(
            total_incidentes=total,
            resolvidos=resolvidos,
            pendentes_criticos=0,
            estabilizado=True,
        )
