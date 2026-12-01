"""Regras de negócio para Adimplência, Bolsas, Descontos e Convênios (SGA-37)."""

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Optional

try:
    from .repository import AdimplenciaBeneficiosRepository
    from .schemas import (
        AcaoAuditoriaFinanceiraEnum,
        BeneficioAtualizarEntrada,
        BeneficioCriarEntrada,
        BeneficioMudancaEstadoEntrada,
        BeneficioSaida,
        ContratoAtualizarEntrada,
        ContratoCriarEntrada,
        ContratoDetalheSaida,
        ContratoResumoSaida,
        DesbloqueioFinanceiroEntrada,
        DiagnosticoElegibilidadeSaida,
        DistribuicaoCategoriaBeneficioSaida,
        PERIODO_CODIGO_REGEX,
        PERCENTUAL_MAX,
        PERCENTUAL_MIN,
        PendenciaFinanceiraItemSaida,
        RecalculoAdimplenciaEntrada,
        RecorteRelatorioFinanceiroSaida,
        RegistroAuditoriaSaida,
        RelatorioConsolidadoFinanceiroSaida,
        ResumoCalculoFinanceiroSaida,
        ReversaoDesbloqueioEntrada,
        SITUACOES_ADIMPLENCIA_IMPEDITIVAS,
        SITUACOES_ADIMPLENCIA_LIBERADAS,
        STATUS_COBRANCA_IMPEDITIVOS,
        STATUS_COBRANCA_LIQUIDADOS,
        SituacaoAdimplenciaEnum,
        StatusElegibilidadeEnum,
        StatusReversaoDestinoEnum,
        TipoBeneficioEnum,
        TipoOperacaoMatriculaEnum,
        formatar_decimal,
        quantizar_decimal,
    )
    from .security import (
        UsuarioAutenticado,
        verificar_consulta_elegibilidade,
        verificar_leitura_contrato_ou_proprio,
    )
except ImportError:
    from repository import AdimplenciaBeneficiosRepository
    from schemas import (
        AcaoAuditoriaFinanceiraEnum,
        BeneficioAtualizarEntrada,
        BeneficioCriarEntrada,
        BeneficioMudancaEstadoEntrada,
        BeneficioSaida,
        ContratoAtualizarEntrada,
        ContratoCriarEntrada,
        ContratoDetalheSaida,
        ContratoResumoSaida,
        DesbloqueioFinanceiroEntrada,
        DiagnosticoElegibilidadeSaida,
        DistribuicaoCategoriaBeneficioSaida,
        PERIODO_CODIGO_REGEX,
        PERCENTUAL_MAX,
        PERCENTUAL_MIN,
        PendenciaFinanceiraItemSaida,
        RecalculoAdimplenciaEntrada,
        RecorteRelatorioFinanceiroSaida,
        RegistroAuditoriaSaida,
        RelatorioConsolidadoFinanceiroSaida,
        ResumoCalculoFinanceiroSaida,
        ReversaoDesbloqueioEntrada,
        SITUACOES_ADIMPLENCIA_IMPEDITIVAS,
        SITUACOES_ADIMPLENCIA_LIBERADAS,
        STATUS_COBRANCA_IMPEDITIVOS,
        STATUS_COBRANCA_LIQUIDADOS,
        SituacaoAdimplenciaEnum,
        StatusElegibilidadeEnum,
        StatusReversaoDestinoEnum,
        TipoBeneficioEnum,
        TipoOperacaoMatriculaEnum,
        formatar_decimal,
        quantizar_decimal,
    )
    from security import (
        UsuarioAutenticado,
        verificar_consulta_elegibilidade,
        verificar_leitura_contrato_ou_proprio,
    )


class ErroNegocioFinanceiro(Exception):
    """Erro padronizado de regra de negócio convertido em HTTPException pelo roteador."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _agora_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _hoje_iso(data_referencia: Optional[date]) -> str:
    return (data_referencia or datetime.now(timezone.utc).date()).isoformat()


def _cobranca_eh_impeditiva(cobranca: dict[str, Any], data_ref_iso: str) -> bool:
    """Determina se uma cobrança constitui pendência financeira impeditiva na data de referência."""
    status_cob = str(cobranca["status_cobranca"]).upper()
    if status_cob in STATUS_COBRANCA_LIQUIDADOS:
        return False

    valor_final = quantizar_decimal(cobranca["valor_final"])
    total_pago = quantizar_decimal(cobranca.get("total_pago", 0))
    if valor_final <= Decimal("0.00") or total_pago >= valor_final:
        return False

    if status_cob in STATUS_COBRANCA_IMPEDITIVOS:
        return True

    vencimento = str(cobranca["data_vencimento"])
    if status_cob == "PENDENTE" and vencimento < data_ref_iso:
        return True

    return False


class AdimplenciaBeneficiosService:
    """Orquestra contratos financeiros, bolsas/descontos/convênios, elegibilidade, relatórios e auditoria."""

    def __init__(self, repo: AdimplenciaBeneficiosRepository) -> None:
        self.repo = repo

    # -----------------------------------------------------------------------
    # Helpers internos de cálculo, mapeamento e validação
    # -----------------------------------------------------------------------

    def _calcular_resumo_financeiro(
        self,
        contrato: dict[str, Any],
        beneficios: list[dict[str, Any]],
        *,
        valor_nominal: Optional[Decimal] = None,
    ) -> ResumoCalculoFinanceiroSaida:
        valor_bruto = quantizar_decimal(contrato["valor_semestral_bruto"])
        qtd_parcelas = int(contrato["quantidade_parcelas"])
        ativos = [b for b in beneficios if bool(b["ativo"])]
        inativos = [b for b in beneficios if not bool(b["ativo"])]

        percentual_total = sum(
            (quantizar_decimal(b["percentual_desconto"]) for b in ativos),
            Decimal("0.00"),
        )
        percentual_total = min(
            PERCENTUAL_MAX, max(PERCENTUAL_MIN, quantizar_decimal(percentual_total))
        )

        valor_parcela_bruto = (
            quantizar_decimal(valor_nominal)
            if valor_nominal is not None
            else quantizar_decimal(valor_bruto / Decimal(qtd_parcelas))
        )

        desconto_semestral = quantizar_decimal(
            valor_bruto * percentual_total / Decimal("100")
        )
        liquido_semestral = max(
            Decimal("0.00"), quantizar_decimal(valor_bruto - desconto_semestral)
        )

        desconto_parcela = quantizar_decimal(
            valor_parcela_bruto * percentual_total / Decimal("100")
        )
        liquido_parcela = max(
            Decimal("0.00"), quantizar_decimal(valor_parcela_bruto - desconto_parcela)
        )

        return ResumoCalculoFinanceiroSaida(
            valor_semestral_bruto=formatar_decimal(valor_bruto),
            quantidade_parcelas=qtd_parcelas,
            valor_parcela_bruto=formatar_decimal(valor_parcela_bruto),
            percentual_desconto_total=formatar_decimal(percentual_total),
            valor_desconto_semestral=formatar_decimal(desconto_semestral),
            valor_liquido_semestral=formatar_decimal(liquido_semestral),
            valor_desconto_parcela=formatar_decimal(desconto_parcela),
            valor_liquido_parcela=formatar_decimal(liquido_parcela),
            quantidade_beneficios_ativos=len(ativos),
            quantidade_beneficios_inativos=len(inativos),
        )

    def _mapear_beneficio(self, row: dict[str, Any]) -> BeneficioSaida:
        return BeneficioSaida(
            id_beneficio=int(row["id_beneficio"]),
            contrato_id=int(row["contrato_id"]),
            tipo_beneficio=TipoBeneficioEnum(str(row["tipo_beneficio"]).upper()),
            descricao=row.get("descricao"),
            percentual_desconto=formatar_decimal(row["percentual_desconto"]),
            ativo=bool(row["ativo"]),
            justificativa=row.get("justificativa"),
            criado_em=row.get("criado_em"),
            atualizado_em=row.get("atualizado_em"),
            desativado_em=row.get("desativado_em"),
        )

    def _mapear_contrato_resumo(
        self, contrato: dict[str, Any], beneficios: list[dict[str, Any]]
    ) -> ContratoResumoSaida:
        return ContratoResumoSaida(
            id_contrato=int(contrato["id_contrato"]),
            numero_contrato=str(contrato["numero_contrato"]),
            aluno_matricula=int(contrato["aluno_matricula"]),
            aluno_nome=contrato.get("aluno_nome"),
            periodo_letivo_id=int(contrato["periodo_letivo_id"]),
            periodo_letivo_codigo=str(contrato["periodo_letivo_codigo"]),
            valor_semestral_bruto=formatar_decimal(contrato["valor_semestral_bruto"]),
            quantidade_parcelas=int(contrato["quantidade_parcelas"]),
            situacao_adimplencia=SituacaoAdimplenciaEnum(
                str(contrato["situacao_adimplencia"]).upper()
            ),
            assinado_em=str(contrato["assinado_em"]),
            justificativa_adimplencia=contrato.get("justificativa_adimplencia"),
            atualizado_em=contrato.get("atualizado_em"),
            resumo_calculo=self._calcular_resumo_financeiro(contrato, beneficios),
        )

    def _mapear_contrato_detalhe(
        self, contrato: dict[str, Any], beneficios: list[dict[str, Any]]
    ) -> ContratoDetalheSaida:
        resumo = self._mapear_contrato_resumo(contrato, beneficios)
        return ContratoDetalheSaida(
            **resumo.model_dump(),
            beneficios=[self._mapear_beneficio(b) for b in beneficios],
        )

    def _validar_filtros_periodo(
        self,
        *,
        periodo_letivo_id: Optional[int],
        periodo_letivo_codigo: Optional[str],
        exigir_existencia: bool = False,
    ) -> Optional[dict[str, Any]]:
        if periodo_letivo_codigo is not None:
            codigo = periodo_letivo_codigo.strip()
            if not PERIODO_CODIGO_REGEX.match(codigo):
                raise ErroNegocioFinanceiro(
                    422,
                    "periodo_letivo_codigo inválido. Use o formato AAAA.1 ou AAAA.2.",
                )
            periodo_letivo_codigo = codigo

        if periodo_letivo_id is None and periodo_letivo_codigo is None:
            return None

        if periodo_letivo_id is not None and periodo_letivo_codigo is not None:
            por_id = self.repo.buscar_periodo_letivo(periodo_letivo_id=periodo_letivo_id)
            por_cod = self.repo.buscar_periodo_letivo(
                periodo_letivo_codigo=periodo_letivo_codigo
            )
            if por_id is None or por_cod is None:
                if exigir_existencia:
                    raise ErroNegocioFinanceiro(404, "Período letivo não encontrado.")
                return None
            if int(por_id["id_periodo"]) != int(por_cod["id_periodo"]):
                raise ErroNegocioFinanceiro(
                    422,
                    "periodo_letivo_id e periodo_letivo_codigo referem-se a períodos distintos.",
                )
            return por_id

        periodo = self.repo.buscar_periodo_letivo(
            periodo_letivo_id=periodo_letivo_id,
            periodo_letivo_codigo=periodo_letivo_codigo,
        )
        if periodo is None and exigir_existencia:
            raise ErroNegocioFinanceiro(404, "Período letivo não encontrado.")
        return periodo

    # -----------------------------------------------------------------------
    # US1: Contratos financeiros e apuração/recálculo de adimplência
    # -----------------------------------------------------------------------

    def criar_contrato(
        self,
        *,
        payload: ContratoCriarEntrada,
        usuario: UsuarioAutenticado,
        ip_origem: str,
    ) -> ContratoDetalheSaida:
        if self.repo.buscar_aluno_por_matricula(payload.aluno_matricula) is None:
            raise ErroNegocioFinanceiro(404, "Discente não encontrado.")
        if (
            self.repo.buscar_periodo_letivo(periodo_letivo_id=payload.periodo_letivo_id)
            is None
        ):
            raise ErroNegocioFinanceiro(404, "Período letivo não encontrado.")
        if self.repo.buscar_contrato_por_numero(payload.numero_contrato) is not None:
            raise ErroNegocioFinanceiro(
                409,
                f"Já existe um contrato financeiro cadastrado com o número '{payload.numero_contrato}'.",
            )
        if (
            self.repo.buscar_contrato_por_aluno_periodo(
                payload.aluno_matricula, payload.periodo_letivo_id
            )
            is not None
        ):
            raise ErroNegocioFinanceiro(
                409,
                "Este discente já possui um contrato financeiro cadastrado para o período letivo informado.",
            )

        criado = self.repo.criar_contrato(
            numero_contrato=payload.numero_contrato,
            aluno_matricula=payload.aluno_matricula,
            periodo_letivo_id=payload.periodo_letivo_id,
            valor_semestral_bruto=payload.valor_semestral_bruto,
            quantidade_parcelas=payload.quantidade_parcelas,
            situacao_adimplencia=payload.situacao_adimplencia.value,
        )
        self.repo.registrar_auditoria(
            usuario_id=usuario.usuario_id,
            acao=AcaoAuditoriaFinanceiraEnum.CONTRATO_CRIADO.value,
            ip_origem=ip_origem,
            id_registro_afetado=f"contrato:{criado['id_contrato']}",
            dados_novos={
                "numero_contrato": criado["numero_contrato"],
                "aluno_matricula": criado["aluno_matricula"],
                "periodo_letivo_id": criado["periodo_letivo_id"],
                "valor_semestral_bruto": formatar_decimal(criado["valor_semestral_bruto"]),
                "quantidade_parcelas": criado["quantidade_parcelas"],
                "situacao_adimplencia": criado["situacao_adimplencia"],
            },
        )
        return self._mapear_contrato_detalhe(criado, [])

    def listar_contratos(
        self,
        *,
        aluno_matricula: Optional[int] = None,
        periodo_letivo_id: Optional[int] = None,
        periodo_letivo_codigo: Optional[str] = None,
        situacao_adimplencia: Optional[SituacaoAdimplenciaEnum] = None,
    ) -> list[ContratoResumoSaida]:
        self._validar_filtros_periodo(
            periodo_letivo_id=periodo_letivo_id,
            periodo_letivo_codigo=periodo_letivo_codigo,
            exigir_existencia=False,
        )
        contratos = self.repo.listar_contratos(
            aluno_matricula=aluno_matricula,
            periodo_letivo_id=periodo_letivo_id,
            periodo_letivo_codigo=periodo_letivo_codigo.strip()
            if periodo_letivo_codigo
            else None,
            situacao_adimplencia=situacao_adimplencia.value
            if situacao_adimplencia
            else None,
        )
        beneficios_por_contrato = self.repo.listar_beneficios_por_contratos(
            [int(c["id_contrato"]) for c in contratos]
        )
        return [
            self._mapear_contrato_resumo(
                c, beneficios_por_contrato.get(int(c["id_contrato"]), [])
            )
            for c in contratos
        ]

    def detalhar_contrato(
        self,
        *,
        id_contrato: int,
        usuario: UsuarioAutenticado,
        ip_origem: str,
        recurso: str,
    ) -> ContratoDetalheSaida:
        contrato_raw = self.repo.buscar_contrato_por_id(id_contrato)
        contrato = verificar_leitura_contrato_ou_proprio(
            usuario=usuario,
            repo=self.repo,
            contrato=contrato_raw,
            id_contrato=id_contrato,
            ip_origem=ip_origem,
            recurso=recurso,
        )
        beneficios = self.repo.listar_beneficios_por_contrato(id_contrato)
        return self._mapear_contrato_detalhe(contrato, beneficios)

    def atualizar_contrato(
        self,
        *,
        id_contrato: int,
        payload: ContratoAtualizarEntrada,
        usuario: UsuarioAutenticado,
        ip_origem: str,
    ) -> ContratoDetalheSaida:
        atual = self.repo.buscar_contrato_por_id(id_contrato)
        if atual is None:
            raise ErroNegocioFinanceiro(404, "Contrato financeiro não encontrado.")

        atualizado = self.repo.atualizar_contrato(
            id_contrato,
            valor_semestral_bruto=payload.valor_semestral_bruto,
            quantidade_parcelas=payload.quantidade_parcelas,
            situacao_adimplencia=payload.situacao_adimplencia.value
            if payload.situacao_adimplencia
            else None,
            justificativa_adimplencia=payload.justificativa,
            atualizar_justificativa=payload.justificativa is not None,
        )
        self.repo.registrar_auditoria(
            usuario_id=usuario.usuario_id,
            acao=AcaoAuditoriaFinanceiraEnum.CONTRATO_ATUALIZADO.value,
            ip_origem=ip_origem,
            id_registro_afetado=f"contrato:{id_contrato}",
            dados_anteriores={
                "valor_semestral_bruto": formatar_decimal(atual["valor_semestral_bruto"]),
                "quantidade_parcelas": atual["quantidade_parcelas"],
                "situacao_adimplencia": atual["situacao_adimplencia"],
                "justificativa_adimplencia": atual.get("justificativa_adimplencia"),
            },
            dados_novos={
                "valor_semestral_bruto": formatar_decimal(
                    atualizado["valor_semestral_bruto"]
                ),
                "quantidade_parcelas": atualizado["quantidade_parcelas"],
                "situacao_adimplencia": atualizado["situacao_adimplencia"],
                "justificativa_adimplencia": atualizado.get("justificativa_adimplencia"),
            },
        )
        beneficios = self.repo.listar_beneficios_por_contrato(id_contrato)
        return self._mapear_contrato_detalhe(atualizado, beneficios)

    def recalcular_adimplencia_contrato(
        self,
        *,
        id_contrato: int,
        payload: RecalculoAdimplenciaEntrada,
        usuario: UsuarioAutenticado,
        ip_origem: str,
    ) -> ContratoDetalheSaida:
        atual = self.repo.buscar_contrato_por_id(id_contrato)
        if atual is None:
            raise ErroNegocioFinanceiro(404, "Contrato financeiro não encontrado.")

        data_ref_iso = _hoje_iso(payload.data_referencia)
        situacao_anterior = str(atual["situacao_adimplencia"]).upper()
        preservado_desbloqueio = (
            situacao_anterior in SITUACOES_ADIMPLENCIA_LIBERADAS
            and not payload.forcar_reavaliacao
        )

        if preservado_desbloqueio:
            nova_situacao = situacao_anterior
            atualizado = atual
        else:
            cobrancas = self.repo.listar_cobrancas_com_pagamentos_por_contrato(
                id_contrato
            )
            possui_pendencia = any(
                _cobranca_eh_impeditiva(c, data_ref_iso) for c in cobrancas
            )
            nova_situacao = "INADIMPLENTE" if possui_pendencia else "ADIMPLENTE"
            atualizado = self.repo.atualizar_contrato(
                id_contrato,
                situacao_adimplencia=nova_situacao,
                justificativa_adimplencia=payload.justificativa,
                atualizar_justificativa=payload.justificativa is not None,
            )

        self.repo.registrar_auditoria(
            usuario_id=usuario.usuario_id,
            acao=AcaoAuditoriaFinanceiraEnum.ADIMPLENCIA_RECALCULADA.value,
            ip_origem=ip_origem,
            id_registro_afetado=f"contrato:{id_contrato}",
            dados_anteriores={"situacao_adimplencia": situacao_anterior},
            dados_novos={
                "situacao_adimplencia": nova_situacao,
                "data_referencia": data_ref_iso,
                "forcar_reavaliacao": payload.forcar_reavaliacao,
                "preservado_desbloqueio": preservado_desbloqueio,
                "justificativa": payload.justificativa,
            },
        )
        beneficios = self.repo.listar_beneficios_por_contrato(id_contrato)
        return self._mapear_contrato_detalhe(atualizado, beneficios)

    # -----------------------------------------------------------------------
    # US2: Bolsas, descontos, convênios e cálculo de valor líquido
    # -----------------------------------------------------------------------

    def _garantir_teto_desconto(
        self,
        *,
        contrato_id: int,
        novo_percentual: Decimal,
        ignorar_beneficio_id: Optional[int] = None,
    ) -> None:
        ativos = self.repo.listar_beneficios_por_contrato(contrato_id, apenas_ativos=True)
        soma_outros = sum(
            (
                quantizar_decimal(b["percentual_desconto"])
                for b in ativos
                if ignorar_beneficio_id is None
                or int(b["id_beneficio"]) != ignorar_beneficio_id
            ),
            Decimal("0.00"),
        )
        soma_resultante = quantizar_decimal(soma_outros + novo_percentual)
        if soma_resultante > PERCENTUAL_MAX:
            raise ErroNegocioFinanceiro(
                409,
                f"A soma dos benefícios ativos ({formatar_decimal(soma_resultante)}%) "
                "ultrapassa o limite máximo permitido de 100.00%.",
            )

    def conceder_beneficio(
        self,
        *,
        id_contrato: int,
        payload: BeneficioCriarEntrada,
        usuario: UsuarioAutenticado,
        ip_origem: str,
    ) -> BeneficioSaida:
        if self.repo.buscar_contrato_por_id(id_contrato) is None:
            raise ErroNegocioFinanceiro(404, "Contrato financeiro não encontrado.")

        self._garantir_teto_desconto(
            contrato_id=id_contrato, novo_percentual=payload.percentual_desconto
        )

        criado = self.repo.criar_beneficio(
            contrato_id=id_contrato,
            tipo_beneficio=payload.tipo_beneficio.value,
            descricao=payload.descricao,
            percentual_desconto=payload.percentual_desconto,
            justificativa=payload.justificativa,
        )
        self.repo.registrar_auditoria(
            usuario_id=usuario.usuario_id,
            acao=AcaoAuditoriaFinanceiraEnum.BENEFICIO_CONCEDIDO.value,
            ip_origem=ip_origem,
            id_registro_afetado=f"beneficio:{criado['id_beneficio']}",
            dados_novos={
                "contrato_id": id_contrato,
                "tipo_beneficio": criado["tipo_beneficio"],
                "descricao": criado["descricao"],
                "percentual_desconto": formatar_decimal(criado["percentual_desconto"]),
                "justificativa": criado["justificativa"],
            },
        )
        return self._mapear_beneficio(criado)

    def listar_beneficios_contrato(
        self,
        *,
        id_contrato: int,
        usuario: UsuarioAutenticado,
        ip_origem: str,
        recurso: str,
        apenas_ativos: bool = False,
        tipo_beneficio: Optional[TipoBeneficioEnum] = None,
    ) -> list[BeneficioSaida]:
        contrato_raw = self.repo.buscar_contrato_por_id(id_contrato)
        verificar_leitura_contrato_ou_proprio(
            usuario=usuario,
            repo=self.repo,
            contrato=contrato_raw,
            id_contrato=id_contrato,
            ip_origem=ip_origem,
            recurso=recurso,
        )
        beneficios = self.repo.listar_beneficios_por_contrato(
            id_contrato,
            apenas_ativos=apenas_ativos,
            tipo_beneficio=tipo_beneficio.value if tipo_beneficio else None,
        )
        return [self._mapear_beneficio(b) for b in beneficios]

    def atualizar_beneficio(
        self,
        *,
        id_beneficio: int,
        payload: BeneficioAtualizarEntrada,
        usuario: UsuarioAutenticado,
        ip_origem: str,
    ) -> BeneficioSaida:
        atual = self.repo.buscar_beneficio_por_id(id_beneficio)
        if atual is None:
            raise ErroNegocioFinanceiro(404, "Benefício financeiro não encontrado.")

        if bool(atual["ativo"]) and payload.percentual_desconto is not None:
            self._garantir_teto_desconto(
                contrato_id=int(atual["contrato_id"]),
                novo_percentual=payload.percentual_desconto,
                ignorar_beneficio_id=id_beneficio,
            )

        atualizado = self.repo.atualizar_beneficio(
            id_beneficio,
            tipo_beneficio=payload.tipo_beneficio.value if payload.tipo_beneficio else None,
            descricao=payload.descricao,
            percentual_desconto=payload.percentual_desconto,
            justificativa=payload.justificativa,
        )
        self.repo.registrar_auditoria(
            usuario_id=usuario.usuario_id,
            acao=AcaoAuditoriaFinanceiraEnum.BENEFICIO_ATUALIZADO.value,
            ip_origem=ip_origem,
            id_registro_afetado=f"beneficio:{id_beneficio}",
            dados_anteriores={
                "tipo_beneficio": atual["tipo_beneficio"],
                "descricao": atual.get("descricao"),
                "percentual_desconto": formatar_decimal(atual["percentual_desconto"]),
                "ativo": bool(atual["ativo"]),
            },
            dados_novos={
                "tipo_beneficio": atualizado["tipo_beneficio"],
                "descricao": atualizado.get("descricao"),
                "percentual_desconto": formatar_decimal(
                    atualizado["percentual_desconto"]
                ),
                "justificativa": atualizado.get("justificativa"),
            },
        )
        return self._mapear_beneficio(atualizado)

    def desativar_beneficio(
        self,
        *,
        id_beneficio: int,
        payload: BeneficioMudancaEstadoEntrada,
        usuario: UsuarioAutenticado,
        ip_origem: str,
    ) -> BeneficioSaida:
        atual = self.repo.buscar_beneficio_por_id(id_beneficio)
        if atual is None:
            raise ErroNegocioFinanceiro(404, "Benefício financeiro não encontrado.")
        if not bool(atual["ativo"]):
            raise ErroNegocioFinanceiro(409, "Benefício já se encontra desativado.")

        atualizado = self.repo.desativar_beneficio(
            id_beneficio, justificativa=payload.justificativa
        )
        self.repo.registrar_auditoria(
            usuario_id=usuario.usuario_id,
            acao=AcaoAuditoriaFinanceiraEnum.BENEFICIO_DESATIVADO.value,
            ip_origem=ip_origem,
            id_registro_afetado=f"beneficio:{id_beneficio}",
            dados_anteriores={"ativo": True, "contrato_id": atual["contrato_id"]},
            dados_novos={
                "ativo": False,
                "desativado_em": atualizado.get("desativado_em"),
                "justificativa": payload.justificativa,
            },
        )
        return self._mapear_beneficio(atualizado)

    def reativar_beneficio(
        self,
        *,
        id_beneficio: int,
        payload: BeneficioMudancaEstadoEntrada,
        usuario: UsuarioAutenticado,
        ip_origem: str,
    ) -> BeneficioSaida:
        atual = self.repo.buscar_beneficio_por_id(id_beneficio)
        if atual is None:
            raise ErroNegocioFinanceiro(404, "Benefício financeiro não encontrado.")
        if bool(atual["ativo"]):
            raise ErroNegocioFinanceiro(409, "Benefício já se encontra ativo.")

        self._garantir_teto_desconto(
            contrato_id=int(atual["contrato_id"]),
            novo_percentual=quantizar_decimal(atual["percentual_desconto"]),
            ignorar_beneficio_id=id_beneficio,
        )

        atualizado = self.repo.reativar_beneficio(
            id_beneficio, justificativa=payload.justificativa
        )
        self.repo.registrar_auditoria(
            usuario_id=usuario.usuario_id,
            acao=AcaoAuditoriaFinanceiraEnum.BENEFICIO_REATIVADO.value,
            ip_origem=ip_origem,
            id_registro_afetado=f"beneficio:{id_beneficio}",
            dados_anteriores={"ativo": False, "contrato_id": atual["contrato_id"]},
            dados_novos={
                "ativo": True,
                "percentual_desconto": formatar_decimal(
                    atualizado["percentual_desconto"]
                ),
                "justificativa": payload.justificativa,
            },
        )
        return self._mapear_beneficio(atualizado)

    def calcular_resumo_liquido_contrato(
        self,
        *,
        id_contrato: int,
        usuario: UsuarioAutenticado,
        ip_origem: str,
        recurso: str,
        valor_nominal: Optional[Decimal] = None,
    ) -> ResumoCalculoFinanceiroSaida:
        contrato_raw = self.repo.buscar_contrato_por_id(id_contrato)
        contrato = verificar_leitura_contrato_ou_proprio(
            usuario=usuario,
            repo=self.repo,
            contrato=contrato_raw,
            id_contrato=id_contrato,
            ip_origem=ip_origem,
            recurso=recurso,
        )
        beneficios = self.repo.listar_beneficios_por_contrato(id_contrato)
        return self._calcular_resumo_financeiro(
            contrato, beneficios, valor_nominal=valor_nominal
        )

    # -----------------------------------------------------------------------
    # US3: Elegibilidade financeira e desbloqueio para matrícula/rematrícula
    # -----------------------------------------------------------------------

    def diagnosticar_elegibilidade_financeira(
        self,
        *,
        aluno_matricula: int,
        tipo_operacao: TipoOperacaoMatriculaEnum,
        data_referencia: Optional[date],
        usuario: UsuarioAutenticado,
        ip_origem: str,
        recurso: str,
    ) -> DiagnosticoElegibilidadeSaida:
        verificar_consulta_elegibilidade(
            usuario=usuario,
            repo=self.repo,
            aluno_matricula=aluno_matricula,
            ip_origem=ip_origem,
            recurso=recurso,
        )

        if self.repo.buscar_aluno_por_matricula(aluno_matricula) is None:
            raise ErroNegocioFinanceiro(404, "Discente não encontrado.")

        data_ref_iso = _hoje_iso(data_referencia)
        contratos, cobrancas = self.repo.listar_contratos_e_cobrancas_por_aluno(
            aluno_matricula
        )

        if not contratos:
            status_sem = (
                StatusElegibilidadeEnum.SEM_CONTRATO_ANTERIOR
                if tipo_operacao == TipoOperacaoMatriculaEnum.MATRICULA_INICIAL
                else StatusElegibilidadeEnum.ADIMPLENTE
            )
            return DiagnosticoElegibilidadeSaida(
                aluno_matricula=aluno_matricula,
                tipo_operacao=tipo_operacao,
                data_referencia=data_ref_iso,
                elegivel=True,
                status=status_sem,
                total_contratos=0,
                pendencias=[],
            )

        pendencias: list[PendenciaFinanceiraItemSaida] = []
        existe_desbloqueio = False

        for contrato in contratos:
            situacao = str(contrato["situacao_adimplencia"]).upper()
            if situacao in SITUACOES_ADIMPLENCIA_LIBERADAS:
                existe_desbloqueio = True
            if situacao in SITUACOES_ADIMPLENCIA_IMPEDITIVAS:
                pendencias.append(
                    PendenciaFinanceiraItemSaida(
                        numero_contrato=str(contrato["numero_contrato"]),
                        situacao_adimplencia=situacao,
                        motivo=(
                            f"Contrato {contrato['numero_contrato']} encontra-se em situação "
                            f"{situacao}, impedindo a efetivação até regularização ou desbloqueio."
                        ),
                    )
                )

        if tipo_operacao == TipoOperacaoMatriculaEnum.REMATRICULA:
            for cobranca in cobrancas:
                sit_contrato = str(cobranca["situacao_adimplencia"]).upper()
                if sit_contrato in SITUACOES_ADIMPLENCIA_LIBERADAS:
                    continue
                if _cobranca_eh_impeditiva(cobranca, data_ref_iso):
                    pendencias.append(
                        PendenciaFinanceiraItemSaida(
                            numero_contrato=str(cobranca["numero_contrato"]),
                            situacao_adimplencia=sit_contrato,
                            competencia=str(cobranca["competencia"]),
                            numero_parcela=int(cobranca["numero_parcela"]),
                            data_vencimento=str(cobranca["data_vencimento"]),
                            status_cobranca=str(cobranca["status_cobranca"]).upper(),
                            motivo=(
                                f"Parcela {cobranca['numero_parcela']} ({cobranca['competencia']}) "
                                f"com vencimento em {cobranca['data_vencimento']} encontra-se "
                                f"em situação {str(cobranca['status_cobranca']).upper()}."
                            ),
                        )
                    )

        if pendencias:
            return DiagnosticoElegibilidadeSaida(
                aluno_matricula=aluno_matricula,
                tipo_operacao=tipo_operacao,
                data_referencia=data_ref_iso,
                elegivel=False,
                status=StatusElegibilidadeEnum.INADIMPLENTE,
                total_contratos=len(contratos),
                pendencias=pendencias,
            )

        return DiagnosticoElegibilidadeSaida(
            aluno_matricula=aluno_matricula,
            tipo_operacao=tipo_operacao,
            data_referencia=data_ref_iso,
            elegivel=True,
            status=(
                StatusElegibilidadeEnum.DESBLOQUEADO
                if existe_desbloqueio
                else StatusElegibilidadeEnum.ADIMPLENTE
            ),
            total_contratos=len(contratos),
            pendencias=[],
        )

    def registrar_desbloqueio_financeiro(
        self,
        *,
        id_contrato: int,
        payload: DesbloqueioFinanceiroEntrada,
        usuario: UsuarioAutenticado,
        ip_origem: str,
    ) -> ContratoDetalheSaida:
        atual = self.repo.buscar_contrato_por_id(id_contrato)
        if atual is None:
            raise ErroNegocioFinanceiro(404, "Contrato financeiro não encontrado.")

        atualizado = self.repo.atualizar_contrato(
            id_contrato,
            situacao_adimplencia=payload.status_destino.value,
            justificativa_adimplencia=payload.justificativa,
            atualizar_justificativa=True,
        )
        self.repo.registrar_auditoria(
            usuario_id=usuario.usuario_id,
            acao=AcaoAuditoriaFinanceiraEnum.DESBLOQUEIO_FINANCEIRO_REGISTRADO.value,
            ip_origem=ip_origem,
            id_registro_afetado=f"contrato:{id_contrato}",
            dados_anteriores={
                "situacao_adimplencia": atual["situacao_adimplencia"],
                "justificativa_adimplencia": atual.get("justificativa_adimplencia"),
            },
            dados_novos={
                "situacao_adimplencia": atualizado["situacao_adimplencia"],
                "justificativa_adimplencia": payload.justificativa,
                "aluno_matricula": atual["aluno_matricula"],
            },
        )
        beneficios = self.repo.listar_beneficios_por_contrato(id_contrato)
        return self._mapear_contrato_detalhe(atualizado, beneficios)

    def reverter_desbloqueio_financeiro(
        self,
        *,
        id_contrato: int,
        payload: ReversaoDesbloqueioEntrada,
        usuario: UsuarioAutenticado,
        ip_origem: str,
    ) -> ContratoDetalheSaida:
        atual = self.repo.buscar_contrato_por_id(id_contrato)
        if atual is None:
            raise ErroNegocioFinanceiro(404, "Contrato financeiro não encontrado.")

        if payload.status_destino == StatusReversaoDestinoEnum.RECALCULAR:
            data_ref_iso = _hoje_iso(payload.data_referencia)
            cobrancas = self.repo.listar_cobrancas_com_pagamentos_por_contrato(
                id_contrato
            )
            possui_pendencia = any(
                _cobranca_eh_impeditiva(c, data_ref_iso) for c in cobrancas
            )
            novo_status = "INADIMPLENTE" if possui_pendencia else "ADIMPLENTE"
        else:
            novo_status = payload.status_destino.value

        atualizado = self.repo.atualizar_contrato(
            id_contrato,
            situacao_adimplencia=novo_status,
            justificativa_adimplencia=payload.justificativa,
            atualizar_justificativa=True,
        )
        self.repo.registrar_auditoria(
            usuario_id=usuario.usuario_id,
            acao=AcaoAuditoriaFinanceiraEnum.DESBLOQUEIO_FINANCEIRO_REVERTIDO.value,
            ip_origem=ip_origem,
            id_registro_afetado=f"contrato:{id_contrato}",
            dados_anteriores={
                "situacao_adimplencia": atual["situacao_adimplencia"],
                "justificativa_adimplencia": atual.get("justificativa_adimplencia"),
            },
            dados_novos={
                "situacao_adimplencia": atualizado["situacao_adimplencia"],
                "justificativa_adimplencia": payload.justificativa,
                "aluno_matricula": atual["aluno_matricula"],
            },
        )
        beneficios = self.repo.listar_beneficios_por_contrato(id_contrato)
        return self._mapear_contrato_detalhe(atualizado, beneficios)

    # -----------------------------------------------------------------------
    # US4: Consulta discente, relatórios gerenciais e auditoria
    # -----------------------------------------------------------------------

    def listar_meus_contratos_discente(
        self,
        *,
        usuario: UsuarioAutenticado,
        periodo_letivo_id: Optional[int] = None,
        periodo_letivo_codigo: Optional[str] = None,
    ) -> list[ContratoDetalheSaida]:
        assert usuario.aluno_matricula is not None
        self._validar_filtros_periodo(
            periodo_letivo_id=periodo_letivo_id,
            periodo_letivo_codigo=periodo_letivo_codigo,
            exigir_existencia=False,
        )
        contratos = self.repo.listar_contratos(
            aluno_matricula=usuario.aluno_matricula,
            periodo_letivo_id=periodo_letivo_id,
            periodo_letivo_codigo=periodo_letivo_codigo.strip()
            if periodo_letivo_codigo
            else None,
        )
        beneficios_por_contrato = self.repo.listar_beneficios_por_contratos(
            [int(c["id_contrato"]) for c in contratos]
        )
        return [
            self._mapear_contrato_detalhe(
                c, beneficios_por_contrato.get(int(c["id_contrato"]), [])
            )
            for c in contratos
        ]

    def gerar_relatorio_consolidado(
        self,
        *,
        periodo_letivo_id: Optional[int] = None,
        periodo_letivo_codigo: Optional[str] = None,
        situacao_adimplencia: Optional[SituacaoAdimplenciaEnum] = None,
        tipo_beneficio: Optional[TipoBeneficioEnum] = None,
    ) -> RelatorioConsolidadoFinanceiroSaida:
        periodo = self._validar_filtros_periodo(
            periodo_letivo_id=periodo_letivo_id,
            periodo_letivo_codigo=periodo_letivo_codigo,
            exigir_existencia=True,
        )
        contratos = self.repo.listar_contratos(
            periodo_letivo_id=int(periodo["id_periodo"]) if periodo else None,
            situacao_adimplencia=situacao_adimplencia.value
            if situacao_adimplencia
            else None,
        )
        todos_beneficios_por_contrato = self.repo.listar_beneficios_por_contratos(
            [int(c["id_contrato"]) for c in contratos]
        )

        if tipo_beneficio is not None:
            contratos = [
                c
                for c in contratos
                if any(
                    str(b["tipo_beneficio"]).upper() == tipo_beneficio.value
                    for b in todos_beneficios_por_contrato.get(int(c["id_contrato"]), [])
                )
            ]

        contratos_por_situacao: dict[str, int] = {
            st.value: 0 for st in SituacaoAdimplenciaEnum
        }
        valor_bruto_total = Decimal("0.00")
        valor_descontos_total = Decimal("0.00")
        valor_liquido_total = Decimal("0.00")

        stats_categoria: dict[TipoBeneficioEnum, dict[str, Any]] = {
            cat: {
                "ativos": 0,
                "inativos": 0,
                "soma_percentual_ativo": Decimal("0.00"),
                "valor_desconto_estimado": Decimal("0.00"),
            }
            for cat in TipoBeneficioEnum
        }

        for contrato in contratos:
            cid = int(contrato["id_contrato"])
            sit = str(contrato["situacao_adimplencia"]).upper()
            contratos_por_situacao[sit] = contratos_por_situacao.get(sit, 0) + 1

            beneficios_contrato = todos_beneficios_por_contrato.get(cid, [])
            resumo = self._calcular_resumo_financeiro(contrato, beneficios_contrato)
            bruto_contrato = quantizar_decimal(contrato["valor_semestral_bruto"])
            valor_bruto_total += bruto_contrato
            valor_descontos_total += quantizar_decimal(resumo.valor_desconto_semestral)
            valor_liquido_total += quantizar_decimal(resumo.valor_liquido_semestral)

            for b in beneficios_contrato:
                cat = TipoBeneficioEnum(str(b["tipo_beneficio"]).upper())
                if tipo_beneficio is not None and cat != tipo_beneficio:
                    continue
                if bool(b["ativo"]):
                    pct = quantizar_decimal(b["percentual_desconto"])
                    stats_categoria[cat]["ativos"] += 1
                    stats_categoria[cat]["soma_percentual_ativo"] += pct
                    stats_categoria[cat]["valor_desconto_estimado"] += quantizar_decimal(
                        bruto_contrato * pct / Decimal("100")
                    )
                else:
                    stats_categoria[cat]["inativos"] += 1

        total_contratos = len(contratos)
        if total_contratos > 0:
            qtd_inadimplentes = (
                contratos_por_situacao[SituacaoAdimplenciaEnum.INADIMPLENTE.value]
                + contratos_por_situacao[SituacaoAdimplenciaEnum.BLOQUEADO.value]
            )
            qtd_adimplentes = total_contratos - qtd_inadimplentes
            pct_adimplencia: Optional[str] = formatar_decimal(
                Decimal(qtd_adimplentes) * Decimal("100") / Decimal(total_contratos)
            )
            pct_inadimplencia: Optional[str] = formatar_decimal(
                Decimal(qtd_inadimplentes) * Decimal("100") / Decimal(total_contratos)
            )
        else:
            pct_adimplencia = None
            pct_inadimplencia = None

        categorias_saida: list[DistribuicaoCategoriaBeneficioSaida] = []
        total_ativos = 0
        total_inativos = 0
        for cat in TipoBeneficioEnum:
            if tipo_beneficio is not None and cat != tipo_beneficio:
                continue
            st = stats_categoria[cat]
            qtd_at = int(st["ativos"])
            qtd_in = int(st["inativos"])
            total_ativos += qtd_at
            total_inativos += qtd_in
            media_pct = (
                formatar_decimal(st["soma_percentual_ativo"] / Decimal(qtd_at))
                if qtd_at > 0
                else None
            )
            categorias_saida.append(
                DistribuicaoCategoriaBeneficioSaida(
                    tipo_beneficio=cat,
                    quantidade_ativos=qtd_at,
                    quantidade_inativos=qtd_in,
                    percentual_medio_ativo=media_pct,
                    valor_desconto_semestral_estimado=formatar_decimal(
                        st["valor_desconto_estimado"]
                    ),
                )
            )

        return RelatorioConsolidadoFinanceiroSaida(
            recorte=RecorteRelatorioFinanceiroSaida(
                periodo_letivo_id=int(periodo["id_periodo"]) if periodo else None,
                periodo_letivo_codigo=str(periodo["codigo"]) if periodo else None,
                situacao_adimplencia=situacao_adimplencia,
                tipo_beneficio=tipo_beneficio,
                gerado_em=_agora_iso(),
            ),
            total_contratos=total_contratos,
            contratos_por_situacao=contratos_por_situacao,
            percentual_adimplencia=pct_adimplencia,
            percentual_inadimplencia=pct_inadimplencia,
            total_beneficios_ativos=total_ativos,
            total_beneficios_inativos=total_inativos,
            beneficios_por_categoria=categorias_saida,
            valor_bruto_total=formatar_decimal(valor_bruto_total),
            valor_descontos_total=formatar_decimal(valor_descontos_total),
            valor_liquido_total=formatar_decimal(valor_liquido_total),
        )

    def listar_auditoria(
        self,
        *,
        acao: Optional[str] = None,
        usuario_id: Optional[int] = None,
        limite: int = 50,
    ) -> list[RegistroAuditoriaSaida]:
        registros = self.repo.listar_auditoria(
            acao=acao, usuario_id=usuario_id, limite=limite
        )
        return [RegistroAuditoriaSaida(**r) for r in registros]
