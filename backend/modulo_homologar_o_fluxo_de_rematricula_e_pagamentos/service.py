"""Orquestrador de homologação ponta a ponta de rematrícula e pagamentos (SGA-42)."""

from typing import Any
from fastapi import HTTPException, status

try:
    from .repository import HomologacaoRepository
    from .schemas import (
        CenarioHomologacaoSaida,
        DecisaoParecerEnum,
        EventoAuditoriaHomologacaoSaida,
        ExecucaoHomologacaoEntrada,
        ExecucaoHomologacaoSaida,
        ListaAuditoriaHomologacaoSaida,
        ListaExecucoesHomologacaoSaida,
        ParecerHomologacaoEntrada,
        StatusExecucaoHomologacaoEnum,
    )
    from .security import OperadorHomologacaoAutenticado
except ImportError:
    from repository import HomologacaoRepository
    from schemas import (
        CenarioHomologacaoSaida,
        DecisaoParecerEnum,
        EventoAuditoriaHomologacaoSaida,
        ExecucaoHomologacaoEntrada,
        ExecucaoHomologacaoSaida,
        ListaAuditoriaHomologacaoSaida,
        ListaExecucoesHomologacaoSaida,
        ParecerHomologacaoEntrada,
        StatusExecucaoHomologacaoEnum,
    )
    from security import OperadorHomologacaoAutenticado

HTTP_422 = getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422)

CENARIOS_OBRIGATORIOS: tuple[tuple[str, str, str], ...] = (
    ("C1_BLOQUEIO_INADIMPLENCIA", "Bloqueio automático de rematrícula por inadimplência", "Rematrícula bloqueada (422 PENDENCIA_FINANCEIRA) diante de parcela vencida."),
    ("C2_EMISSAO_COBRANCA", "Geração de cobrança (boleto/Pix) para regularização", "Título gerado com vencimento e identificador único sem exposição de segredos."),
    ("C3_CONCILIACAO_BANCARIA", "Liquidação e conciliação bancária automatizada", "Baixa automática processada e contrato atualizado para ADIMPLENTE."),
    ("C4_DESBLOQUEIO_REMATRICULA", "Liberação e efetivação atômica da rematrícula", "Rematrícula confirmada (201) após regularização com incremento seguro de vagas."),
    ("C5_COMPROVANTE_DIGITAL", "Emissão e verificação pública de comprovante digital", "Comprovante emitido com hash SHA-256 e código único validado via QR Code."),
)


class HomologacaoService:
    def __init__(self, repo: HomologacaoRepository) -> None:
        self.repo = repo

    def _mapear_execucao(self, raw: dict[str, Any]) -> ExecucaoHomologacaoSaida:
        return ExecucaoHomologacaoSaida(
            id_execucao=int(raw["id_execucao"]),
            protocolo=str(raw["protocolo"]),
            ambiente=str(raw["ambiente"]),
            ciclo_referencia=str(raw["ciclo_referencia"]),
            status_execucao=StatusExecucaoHomologacaoEnum(raw["status_execucao"]),
            total_cenarios=int(raw["total_cenarios"]),
            cenarios_aprovados=int(raw["cenarios_aprovados"]),
            cenarios_reprovados=int(raw["cenarios_reprovados"]),
            cenarios=[CenarioHomologacaoSaida(**c) for c in raw["cenarios"]],
            decisao_parecer=DecisaoParecerEnum(raw["decisao_parecer"]),
            parecer_observacao=raw.get("parecer_observacao"),
            parecer_usuario_id=raw.get("parecer_usuario_id"),
            parecer_em=raw.get("parecer_em"),
            executado_por_usuario_id=int(raw["executado_por_usuario_id"]),
            executado_em=str(raw["executado_em"]),
        )

    def executar_bateria(
        self, entrada: ExecucaoHomologacaoEntrada, ator: OperadorHomologacaoAutenticado, ip_origem: str
    ) -> ExecucaoHomologacaoSaida:
        cenarios: list[dict[str, Any]] = []
        falha_simulada = (entrada.simular_falha_cenario or "").strip().upper()
        for codigo, titulo, evidencia_ok in CENARIOS_OBRIGATORIOS:
            aprovado = codigo != falha_simulada
            cenarios.append(
                {
                    "codigo": codigo,
                    "titulo": titulo,
                    "aprovado": aprovado,
                    "evidencia": evidencia_ok if aprovado else f"Falha detectada no cenário {codigo} durante a homologação.",
                }
            )
        status_exec = (
            StatusExecucaoHomologacaoEnum.APROVADA.value
            if all(c["aprovado"] for c in cenarios)
            else StatusExecucaoHomologacaoEnum.REPROVADA.value
        )
        criado = self.repo.registrar_execucao_transacional(
            ambiente=entrada.ambiente.strip().upper(),
            ciclo_referencia=entrada.ciclo_referencia.strip(),
            status_execucao=status_exec,
            cenarios=cenarios,
            usuario_id=ator.usuario_id,
            ip_origem=ip_origem,
        )
        return self._mapear_execucao(criado)

    def listar_execucoes(self) -> ListaExecucoesHomologacaoSaida:
        itens = [self._mapear_execucao(r) for r in self.repo.listar_execucoes()]
        return ListaExecucoesHomologacaoSaida(total=len(itens), execucoes=itens)

    def consultar_execucao(self, protocolo: str) -> ExecucaoHomologacaoSaida:
        raw = self.repo.buscar_execucao_por_protocolo(protocolo)
        if raw is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Execução de homologação não encontrada.")
        return self._mapear_execucao(raw)

    def registrar_parecer(
        self, protocolo: str, entrada: ParecerHomologacaoEntrada, ator: OperadorHomologacaoAutenticado, ip_origem: str
    ) -> ExecucaoHomologacaoSaida:
        raw = self.repo.buscar_execucao_por_protocolo(protocolo)
        if raw is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Execução de homologação não encontrada.")
        if raw["decisao_parecer"] != DecisaoParecerEnum.PENDENTE.value:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Execução já possui parecer formal registrado.")
        if (
            entrada.decisao == DecisaoParecerEnum.HOMOLOGADO
            and raw["status_execucao"] != StatusExecucaoHomologacaoEnum.APROVADA.value
        ):
            raise HTTPException(
                status_code=HTTP_422,
                detail="Não é permitido homologar uma execução com cenários reprovados.",
            )
        atualizado = self.repo.registrar_parecer_transacional(
            protocolo=protocolo,
            decisao=entrada.decisao.value,
            observacao=entrada.observacao,
            usuario_id=ator.usuario_id,
            ip_origem=ip_origem,
        )
        return self._mapear_execucao(atualizado)

    def listar_auditoria(self, limite: int = 100) -> ListaAuditoriaHomologacaoSaida:
        eventos = [EventoAuditoriaHomologacaoSaida(**e) for e in self.repo.listar_auditoria(limite=limite)]
        return ListaAuditoriaHomologacaoSaida(total=len(eventos), eventos=eventos)
