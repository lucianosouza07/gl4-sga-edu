"""Regras de negócio para conciliação bancária e cobrança automatizada."""

from datetime import datetime, timedelta, timezone
from typing import List
from uuid import uuid4

from .audit_service import AuditService
from .repository import ConciliacaoRepository, default_repository
from .schemas import (
    DivergenciaConciliacao,
    ElegibilidadeRematriculaResponse,
    EventoLiquidacaoRequest,
    ExecutarReguaRequest,
    ExecutarReguaResponse,
    NotificacaoCobranca,
    RelatorioConciliacaoResponse,
    ResultadoConciliacaoItem,
    RetornoLoteRequest,
    RetornoLoteResponse,
    StatusTitulo,
    TipoNotificacao,
)


class ConciliacaoService:
    """Serviço principal de conciliação bancária, divergências e régua de cobrança."""

    def __init__(self, repository: ConciliacaoRepository = default_repository) -> None:
        self.repository = repository
        self.audit = AuditService(repository)

    def processar_evento_liquidacao(
        self,
        evento: EventoLiquidacaoRequest,
        ator: str = "gateway_webhook",
    ) -> ResultadoConciliacaoItem:
        """Processa um evento de liquidação com garantia de idempotência e validação de valor."""
        if self.repository.evento_ja_processado(evento.event_id):
            return ResultadoConciliacaoItem(
                event_id=evento.event_id,
                transaction_id=evento.transaction_id,
                resultado="ignorado_duplicado",
            )

        self.repository.registrar_evento_processado(evento.event_id)
        titulo = self.repository.buscar_por_transaction_id(evento.transaction_id)

        if titulo is None:
            divergencia = DivergenciaConciliacao(
                id=f"div_{uuid4().hex[:10]}",
                transaction_id=evento.transaction_id,
                titulo_id=None,
                motivo="TITULO_NAO_ENCONTRADO",
                valor_esperado=None,
                valor_recebido=evento.valor_pago,
                criado_em=datetime.now(timezone.utc),
            )
            self.repository.registrar_divergencia(divergencia)
            self.audit.registrar(
                acao="CONCILIACAO_DIVERGENCIA",
                ator=ator,
                referencia_id=evento.transaction_id,
                detalhes={"motivo": "TITULO_NAO_ENCONTRADO", "event_id": evento.event_id},
            )
            return ResultadoConciliacaoItem(
                event_id=evento.event_id,
                transaction_id=evento.transaction_id,
                resultado="divergente",
                motivo_divergencia="TITULO_NAO_ENCONTRADO",
            )

        if round(evento.valor_pago, 2) != round(titulo.valor_esperado, 2):
            titulo.status = StatusTitulo.COM_DIVERGENCIA
            self.repository.salvar_titulo(titulo)
            divergencia = DivergenciaConciliacao(
                id=f"div_{uuid4().hex[:10]}",
                transaction_id=evento.transaction_id,
                titulo_id=titulo.id,
                motivo="VALOR_DIVERGENTE",
                valor_esperado=titulo.valor_esperado,
                valor_recebido=evento.valor_pago,
                criado_em=datetime.now(timezone.utc),
            )
            self.repository.registrar_divergencia(divergencia)
            self.audit.registrar(
                acao="CONCILIACAO_DIVERGENCIA",
                ator=ator,
                referencia_id=titulo.id,
                detalhes={
                    "motivo": "VALOR_DIVERGENTE",
                    "valor_esperado": titulo.valor_esperado,
                    "valor_recebido": evento.valor_pago,
                },
            )
            return ResultadoConciliacaoItem(
                event_id=evento.event_id,
                transaction_id=evento.transaction_id,
                resultado="divergente",
                titulo_id=titulo.id,
                motivo_divergencia="VALOR_DIVERGENTE",
            )

        titulo.status = StatusTitulo.CONCILIADO
        titulo.valor_pago = evento.valor_pago
        titulo.data_liquidacao = evento.data_liquidacao
        self.repository.salvar_titulo(titulo)
        self.audit.registrar(
            acao="CONCILIACAO_BAIXA_AUTOMATICA",
            ator=ator,
            referencia_id=titulo.id,
            detalhes={
                "event_id": evento.event_id,
                "origem": evento.origem.value,
                "valor_pago": evento.valor_pago,
            },
        )
        return ResultadoConciliacaoItem(
            event_id=evento.event_id,
            transaction_id=evento.transaction_id,
            resultado="conciliado",
            titulo_id=titulo.id,
        )

    def processar_retorno_lote(
        self,
        lote: RetornoLoteRequest,
        ator: str,
    ) -> RetornoLoteResponse:
        """Processa múltiplos eventos de retorno bancário isolando divergências."""
        resultados: List[ResultadoConciliacaoItem] = []
        conciliados = 0
        divergentes = 0
        duplicados = 0

        for item in lote.itens:
            res = self.processar_evento_liquidacao(item, ator=ator)
            resultados.append(res)
            if res.resultado == "conciliado":
                conciliados += 1
            elif res.resultado == "divergente":
                divergentes += 1
            else:
                duplicados += 1

        return RetornoLoteResponse(
            total_processados=len(lote.itens),
            conciliados=conciliados,
            divergentes=divergentes,
            duplicados_ignorados=duplicados,
            resultados=resultados,
        )

    def executar_regua_cobranca(
        self,
        req: ExecutarReguaRequest,
        ator: str,
    ) -> ExecutarReguaResponse:
        """Executa notificações automatizadas para títulos a vencer ou em atraso."""
        notificacoes: List[NotificacaoCobranca] = []
        enviadas = 0
        falhas = 0
        limite_lembrete = req.data_referencia + timedelta(days=req.dias_lembrete_vencimento)

        for titulo in self.repository.listar_titulos():
            if titulo.status in {StatusTitulo.CONCILIADO, StatusTitulo.PAGO}:
                continue

            tipo: TipoNotificacao | None = None
            if titulo.data_vencimento < req.data_referencia:
                titulo.status = StatusTitulo.VENCIDO
                self.repository.salvar_titulo(titulo)
                tipo = TipoNotificacao.AVISO_ATRASO
            elif titulo.data_vencimento <= limite_lembrete:
                tipo = TipoNotificacao.LEMBRETE_VENCIMENTO

            if tipo is None:
                continue

            status_envio = "FALHA" if req.simular_falha_notificacao else "ENVIADO"
            if status_envio == "ENVIADO":
                enviadas += 1
            else:
                falhas += 1

            notif = NotificacaoCobranca(
                id=f"not_{uuid4().hex[:10]}",
                titulo_id=titulo.id,
                aluno_id=titulo.aluno_id,
                canal=req.canal_padrao,
                tipo=tipo,
                status_envio=status_envio,
                enviado_em=datetime.now(timezone.utc),
            )
            self.repository.registrar_notificacao(notif)
            notificacoes.append(notif)

        self.audit.registrar(
            acao="REGUA_COBRANCA_EXECUTADA",
            ator=ator,
            referencia_id=str(req.data_referencia),
            detalhes={"total": len(notificacoes), "enviadas": enviadas, "falhas": falhas},
        )
        return ExecutarReguaResponse(
            total_notificacoes=len(notificacoes),
            enviadas=enviadas,
            falhas=falhas,
            notificacoes=notificacoes,
        )

    def gerar_relatorio(self) -> RelatorioConciliacaoResponse:
        """Gera relatório consolidado de conciliação e inadimplência."""
        titulos = self.repository.listar_titulos()
        conciliados = [t for t in titulos if t.status in {StatusTitulo.CONCILIADO, StatusTitulo.PAGO}]
        em_aberto = [t for t in titulos if t.status == StatusTitulo.EM_ABERTO]
        vencidos = [t for t in titulos if t.status == StatusTitulo.VENCIDO]
        com_divergencia = [t for t in titulos if t.status == StatusTitulo.COM_DIVERGENCIA]

        return RelatorioConciliacaoResponse(
            total_titulos=len(titulos),
            conciliados=len(conciliados),
            em_aberto=len(em_aberto),
            vencidos=len(vencidos),
            com_divergencia=len(com_divergencia),
            total_divergencias_registradas=len(self.repository.divergencias),
            valor_total_conciliado=round(sum(t.valor_pago or t.valor_esperado for t in conciliados), 2),
            valor_total_inadimplente=round(sum(t.valor_esperado for t in vencidos), 2),
        )

    def consultar_elegibilidade_rematricula(
        self,
        aluno_id: str,
    ) -> ElegibilidadeRematriculaResponse:
        """Verifica se o aluno está financeiramente regularizado para rematrícula."""
        titulos = self.repository.listar_titulos_por_aluno(aluno_id)
        pendentes = [
            t
            for t in titulos
            if t.status in {StatusTitulo.EM_ABERTO, StatusTitulo.VENCIDO, StatusTitulo.COM_DIVERGENCIA}
        ]
        return ElegibilidadeRematriculaResponse(
            aluno_id=aluno_id,
            regularizado=len(pendentes) == 0,
            titulos_pendentes=len(pendentes),
        )
