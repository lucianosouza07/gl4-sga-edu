"""Constantes de domínio, helpers Decimal, enums e schemas Pydantic v2 (SGA-37)."""

from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from enum import Enum
import re
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

PERFIL_ALUNO_ID = 1
PERFIL_PROFESSOR_ID = 2
PERFIL_SECRETARIA_ID = 3
PERFIL_FINANCEIRO_ID = 4
PERFIL_ADMIN_ID = 5

PERFIS_GESTAO_FINANCEIRA: frozenset[int] = frozenset({
    PERFIL_FINANCEIRO_ID,
    PERFIL_ADMIN_ID,
})
PERFIS_CONSULTA_ELEGIBILIDADE: frozenset[int] = frozenset({
    PERFIL_FINANCEIRO_ID,
    PERFIL_ADMIN_ID,
    PERFIL_SECRETARIA_ID,
})

SITUACOES_ADIMPLENCIA_IMPEDITIVAS: frozenset[str] = frozenset({
    "INADIMPLENTE",
    "BLOQUEADO",
})
SITUACOES_ADIMPLENCIA_LIBERADAS: frozenset[str] = frozenset({
    "LIBERADO",
    "DESBLOQUEADO",
})
STATUS_COBRANCA_IMPEDITIVOS: frozenset[str] = frozenset({
    "ATRASADA",
    "VENCIDA",
    "INADIMPLENTE",
})
STATUS_COBRANCA_LIQUIDADOS: frozenset[str] = frozenset({
    "PAGA",
    "QUITADA",
    "LIQUIDADA",
    "CANCELADA",
})

CENTAVOS = Decimal("0.01")
PERCENTUAL_MIN = Decimal("0.00")
PERCENTUAL_MAX = Decimal("100.00")
PERIODO_CODIGO_REGEX = re.compile(r"^\d{4}\.[12]$")
ENTIDADE_AUDITORIA_PADRAO = "AdimplenciaBeneficios"


def quantizar_decimal(valor: Decimal | int | float | str) -> Decimal:
    """Converte valor numérico para Decimal com 2 casas decimais (ROUND_HALF_UP)."""
    try:
        dec = valor if isinstance(valor, Decimal) else Decimal(str(valor))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("Valor decimal inválido.") from exc
    if not dec.is_finite():
        raise ValueError("Valor decimal deve ser finito.")
    return dec.quantize(CENTAVOS, rounding=ROUND_HALF_UP)


def formatar_decimal(valor: Decimal | int | float | str) -> str:
    """Formata Decimal com exatamente 2 casas decimais em representação textual determinística."""
    return f"{quantizar_decimal(valor):.2f}"


def _validar_duas_casas(valor: Decimal | int | float | str) -> Decimal:
    try:
        dec = valor if isinstance(valor, Decimal) else Decimal(str(valor))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("Valor numérico inválido.") from exc
    if not dec.is_finite():
        raise ValueError("Valor numérico deve ser finito.")
    exp = dec.as_tuple().exponent
    if isinstance(exp, int) and exp < -2:
        raise ValueError("Informe no máximo duas casas decimais.")
    return dec.quantize(CENTAVOS, rounding=ROUND_HALF_UP)


class SituacaoAdimplenciaEnum(str, Enum):
    """Estados operacionais de adimplência do contrato financeiro."""

    ADIMPLENTE = "ADIMPLENTE"
    INADIMPLENTE = "INADIMPLENTE"
    BLOQUEADO = "BLOQUEADO"
    LIBERADO = "LIBERADO"
    DESBLOQUEADO = "DESBLOQUEADO"


class TipoBeneficioEnum(str, Enum):
    """Categorias de benefícios financeiros vinculados ao contrato."""

    BOLSA_ESTUDO = "BOLSA_ESTUDO"
    DESCONTO_INSTITUCIONAL = "DESCONTO_INSTITUCIONAL"
    CONVENIO = "CONVENIO"


class TipoOperacaoMatriculaEnum(str, Enum):
    """Tipo de processo acadêmico para avaliação de elegibilidade financeira."""

    MATRICULA_INICIAL = "MATRICULA_INICIAL"
    REMATRICULA = "REMATRICULA"


class StatusElegibilidadeEnum(str, Enum):
    """Diagnóstico consolidado de elegibilidade financeira para matrícula/rematrícula."""

    SEM_CONTRATO_ANTERIOR = "SEM_CONTRATO_ANTERIOR"
    ADIMPLENTE = "ADIMPLENTE"
    DESBLOQUEADO = "DESBLOQUEADO"
    INADIMPLENTE = "INADIMPLENTE"


class StatusDesbloqueioDestinoEnum(str, Enum):
    """Estados permitidos ao registrar liberação/desbloqueio excepcional."""

    DESBLOQUEADO = "DESBLOQUEADO"
    LIBERADO = "LIBERADO"


class StatusReversaoDestinoEnum(str, Enum):
    """Destino operacional ao reverter um desbloqueio excepcional."""

    BLOQUEADO = "BLOQUEADO"
    INADIMPLENTE = "INADIMPLENTE"
    RECALCULAR = "RECALCULAR"


class AcaoAuditoriaFinanceiraEnum(str, Enum):
    """Ações padronizadas registradas na trilha imutável LogAuditoriaSistema."""

    CONTRATO_CRIADO = "CONTRATO_CRIADO"
    CONTRATO_ATUALIZADO = "CONTRATO_ATUALIZADO"
    ADIMPLENCIA_RECALCULADA = "ADIMPLENCIA_RECALCULADA"
    BENEFICIO_CONCEDIDO = "BENEFICIO_CONCEDIDO"
    BENEFICIO_ATUALIZADO = "BENEFICIO_ATUALIZADO"
    BENEFICIO_DESATIVADO = "BENEFICIO_DESATIVADO"
    BENEFICIO_REATIVADO = "BENEFICIO_REATIVADO"
    DESBLOQUEIO_FINANCEIRO_REGISTRADO = "DESBLOQUEIO_FINANCEIRO_REGISTRADO"
    DESBLOQUEIO_FINANCEIRO_REVERTIDO = "DESBLOQUEIO_FINANCEIRO_REVERTIDO"
    ACESSO_NEGADO_RBAC = "ACESSO_NEGADO_RBAC"


# ---------------------------------------------------------------------------
# Schemas base e saídas compartilhadas
# ---------------------------------------------------------------------------


class ResumoCalculoFinanceiroSaida(BaseModel):
    """Resumo determinístico de cálculo financeiro líquido em BRL (2 casas decimais)."""

    model_config = ConfigDict(extra="forbid")

    valor_semestral_bruto: str
    quantidade_parcelas: int
    valor_parcela_bruto: str
    percentual_desconto_total: str
    valor_desconto_semestral: str
    valor_liquido_semestral: str
    valor_desconto_parcela: str
    valor_liquido_parcela: str
    quantidade_beneficios_ativos: int
    quantidade_beneficios_inativos: int
    moeda: Literal["BRL"] = "BRL"


class RegistroAuditoriaSaida(BaseModel):
    """Evento imutável da trilha de auditoria institucional."""

    model_config = ConfigDict(extra="forbid")

    id_auditoria: int
    usuario_id: Optional[int] = None
    entidade_afetada: str
    id_registro_afetado: Optional[str] = None
    acao: str
    dados_anteriores: Optional[str] = None
    dados_novos: Optional[str] = None
    ip_origem: str
    data_hora: str


# ---------------------------------------------------------------------------
# US1: Contratos financeiros e recálculo de adimplência
# ---------------------------------------------------------------------------


class ContratoCriarEntrada(BaseModel):
    """Payload de criação de contrato financeiro educacional semestral."""

    model_config = ConfigDict(extra="forbid")

    aluno_matricula: int = Field(gt=0)
    periodo_letivo_id: int = Field(gt=0)
    numero_contrato: str = Field(min_length=3, max_length=30)
    valor_semestral_bruto: Decimal = Field(gt=Decimal("0.00"))
    quantidade_parcelas: int = Field(default=6, ge=1, le=24)
    situacao_adimplencia: SituacaoAdimplenciaEnum = SituacaoAdimplenciaEnum.ADIMPLENTE

    @field_validator("numero_contrato")
    @classmethod
    def _normalizar_numero_contrato(cls, v: str) -> str:
        limpo = v.strip().upper()
        if len(limpo) < 3 or len(limpo) > 30:
            raise ValueError("numero_contrato deve conter entre 3 e 30 caracteres.")
        return limpo

    @field_validator("valor_semestral_bruto", mode="before")
    @classmethod
    def _validar_valor_bruto(cls, v: object) -> Decimal:
        dec = _validar_duas_casas(v)  # type: ignore[arg-type]
        if dec <= Decimal("0.00"):
            raise ValueError("valor_semestral_bruto deve ser maior que zero.")
        return dec


class ContratoAtualizarEntrada(BaseModel):
    """Payload de atualização parcial de contrato financeiro."""

    model_config = ConfigDict(extra="forbid")

    valor_semestral_bruto: Optional[Decimal] = Field(default=None, gt=Decimal("0.00"))
    quantidade_parcelas: Optional[int] = Field(default=None, ge=1, le=24)
    situacao_adimplencia: Optional[SituacaoAdimplenciaEnum] = None
    justificativa: Optional[str] = Field(default=None, max_length=255)

    @field_validator("valor_semestral_bruto", mode="before")
    @classmethod
    def _validar_valor_bruto(cls, v: object) -> Optional[Decimal]:
        if v is None:
            return None
        dec = _validar_duas_casas(v)  # type: ignore[arg-type]
        if dec <= Decimal("0.00"):
            raise ValueError("valor_semestral_bruto deve ser maior que zero.")
        return dec

    @field_validator("justificativa")
    @classmethod
    def _limpar_justificativa(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        limpo = v.strip()
        return limpo if limpo else None

    @model_validator(mode="after")
    def _validar_campos_e_justificativa(self) -> "ContratoAtualizarEntrada":
        if (
            self.valor_semestral_bruto is None
            and self.quantidade_parcelas is None
            and self.situacao_adimplencia is None
        ):
            raise ValueError("Informe ao menos um campo para atualização do contrato.")
        if self.situacao_adimplencia in {
            SituacaoAdimplenciaEnum.LIBERADO,
            SituacaoAdimplenciaEnum.DESBLOQUEADO,
            SituacaoAdimplenciaEnum.BLOQUEADO,
        }:
            if not self.justificativa or len(self.justificativa) < 5:
                raise ValueError(
                    "justificativa com no mínimo 5 caracteres é obrigatória para alterar "
                    "a situação para LIBERADO, DESBLOQUEADO ou BLOQUEADO."
                )
        elif self.justificativa is not None and len(self.justificativa) < 5:
            raise ValueError("justificativa deve conter entre 5 e 255 caracteres.")
        return self


class RecalculoAdimplenciaEntrada(BaseModel):
    """Parâmetros opcionais para recálculo automático de adimplência contratual."""

    model_config = ConfigDict(extra="forbid")

    data_referencia: Optional[date] = None
    forcar_reavaliacao: bool = False
    justificativa: Optional[str] = Field(default=None, min_length=5, max_length=255)

    @field_validator("justificativa")
    @classmethod
    def _limpar_justificativa(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        limpo = v.strip()
        if len(limpo) < 5:
            raise ValueError("justificativa deve conter entre 5 e 255 caracteres.")
        return limpo


# ---------------------------------------------------------------------------
# US2: Bolsas, descontos e convênios
# ---------------------------------------------------------------------------


class BeneficioCriarEntrada(BaseModel):
    """Payload de concessão de bolsa, desconto institucional ou convênio."""

    model_config = ConfigDict(extra="forbid")

    tipo_beneficio: TipoBeneficioEnum
    descricao: str = Field(min_length=3, max_length=200)
    percentual_desconto: Decimal = Field(ge=PERCENTUAL_MIN, le=PERCENTUAL_MAX)
    justificativa: str = Field(min_length=5, max_length=255)

    @field_validator("descricao")
    @classmethod
    def _validar_descricao(cls, v: str) -> str:
        limpo = v.strip()
        if len(limpo) < 3 or len(limpo) > 200:
            raise ValueError("descricao deve conter entre 3 e 200 caracteres.")
        return limpo

    @field_validator("justificativa")
    @classmethod
    def _validar_justificativa(cls, v: str) -> str:
        limpo = v.strip()
        if len(limpo) < 5 or len(limpo) > 255:
            raise ValueError("justificativa deve conter entre 5 e 255 caracteres.")
        return limpo

    @field_validator("percentual_desconto", mode="before")
    @classmethod
    def _validar_percentual(cls, v: object) -> Decimal:
        dec = _validar_duas_casas(v)  # type: ignore[arg-type]
        if dec < PERCENTUAL_MIN or dec > PERCENTUAL_MAX:
            raise ValueError("percentual_desconto deve estar entre 0.00 e 100.00.")
        return dec


class BeneficioAtualizarEntrada(BaseModel):
    """Payload de atualização de benefício financeiro existente."""

    model_config = ConfigDict(extra="forbid")

    tipo_beneficio: Optional[TipoBeneficioEnum] = None
    descricao: Optional[str] = Field(default=None, min_length=3, max_length=200)
    percentual_desconto: Optional[Decimal] = Field(default=None, ge=PERCENTUAL_MIN, le=PERCENTUAL_MAX)
    justificativa: str = Field(min_length=5, max_length=255)

    @field_validator("descricao")
    @classmethod
    def _validar_descricao(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        limpo = v.strip()
        if len(limpo) < 3 or len(limpo) > 200:
            raise ValueError("descricao deve conter entre 3 e 200 caracteres.")
        return limpo

    @field_validator("justificativa")
    @classmethod
    def _validar_justificativa(cls, v: str) -> str:
        limpo = v.strip()
        if len(limpo) < 5 or len(limpo) > 255:
            raise ValueError("justificativa deve conter entre 5 e 255 caracteres.")
        return limpo

    @field_validator("percentual_desconto", mode="before")
    @classmethod
    def _validar_percentual(cls, v: object) -> Optional[Decimal]:
        if v is None:
            return None
        dec = _validar_duas_casas(v)  # type: ignore[arg-type]
        if dec < PERCENTUAL_MIN or dec > PERCENTUAL_MAX:
            raise ValueError("percentual_desconto deve estar entre 0.00 e 100.00.")
        return dec

    @model_validator(mode="after")
    def _validar_ao_menos_um_campo(self) -> "BeneficioAtualizarEntrada":
        if (
            self.tipo_beneficio is None
            and self.descricao is None
            and self.percentual_desconto is None
        ):
            raise ValueError("Informe ao menos um campo para atualização do benefício.")
        return self


class BeneficioMudancaEstadoEntrada(BaseModel):
    """Payload obrigatório de justificativa para desativação ou reativação de benefício."""

    model_config = ConfigDict(extra="forbid")

    justificativa: str = Field(min_length=5, max_length=255)

    @field_validator("justificativa")
    @classmethod
    def _validar_justificativa(cls, v: str) -> str:
        limpo = v.strip()
        if len(limpo) < 5 or len(limpo) > 255:
            raise ValueError("justificativa deve conter entre 5 e 255 caracteres.")
        return limpo


class BeneficioSaida(BaseModel):
    """Representação de bolsa, desconto institucional ou convênio vinculado ao contrato."""

    model_config = ConfigDict(extra="forbid")

    id_beneficio: int
    contrato_id: int
    tipo_beneficio: TipoBeneficioEnum
    descricao: Optional[str] = None
    percentual_desconto: str
    ativo: bool
    justificativa: Optional[str] = None
    criado_em: Optional[str] = None
    atualizado_em: Optional[str] = None
    desativado_em: Optional[str] = None


class ContratoResumoSaida(BaseModel):
    """Visão resumida e higienizada de contrato financeiro com cálculo líquido."""

    model_config = ConfigDict(extra="forbid")

    id_contrato: int
    numero_contrato: str
    aluno_matricula: int
    aluno_nome: Optional[str] = None
    periodo_letivo_id: int
    periodo_letivo_codigo: str
    valor_semestral_bruto: str
    quantidade_parcelas: int
    situacao_adimplencia: SituacaoAdimplenciaEnum
    assinado_em: str
    justificativa_adimplencia: Optional[str] = None
    atualizado_em: Optional[str] = None
    resumo_calculo: ResumoCalculoFinanceiroSaida


class ContratoDetalheSaida(ContratoResumoSaida):
    """Detalhe completo do contrato incluindo lista de benefícios ativos e histórico."""

    model_config = ConfigDict(extra="forbid")

    beneficios: list[BeneficioSaida] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# US3: Elegibilidade financeira e desbloqueio excepcional
# ---------------------------------------------------------------------------


class PendenciaFinanceiraItemSaida(BaseModel):
    """Detalhe higienizado de pendência impeditiva (sem dados bancários ou pessoais sensíveis)."""

    model_config = ConfigDict(extra="forbid")

    numero_contrato: str
    situacao_adimplencia: str
    competencia: Optional[str] = None
    numero_parcela: Optional[int] = None
    data_vencimento: Optional[str] = None
    status_cobranca: Optional[str] = None
    motivo: str


class DiagnosticoElegibilidadeSaida(BaseModel):
    """Diagnóstico consolidado de elegibilidade financeira para matrícula/rematrícula."""

    model_config = ConfigDict(extra="forbid")

    aluno_matricula: int
    tipo_operacao: TipoOperacaoMatriculaEnum
    data_referencia: str
    elegivel: bool
    status: StatusElegibilidadeEnum
    total_contratos: int
    pendencias: list[PendenciaFinanceiraItemSaida] = Field(default_factory=list)


class DesbloqueioFinanceiroEntrada(BaseModel):
    """Solicitação de liberação ou desbloqueio excepcional de contrato para rematrícula."""

    model_config = ConfigDict(extra="forbid")

    status_destino: StatusDesbloqueioDestinoEnum = StatusDesbloqueioDestinoEnum.DESBLOQUEADO
    justificativa: str = Field(min_length=5, max_length=255)

    @field_validator("justificativa")
    @classmethod
    def _validar_justificativa(cls, v: str) -> str:
        limpo = v.strip()
        if len(limpo) < 5 or len(limpo) > 255:
            raise ValueError("justificativa deve conter entre 5 e 255 caracteres.")
        return limpo


class ReversaoDesbloqueioEntrada(BaseModel):
    """Solicitação de reversão de liberação/desbloqueio excepcional."""

    model_config = ConfigDict(extra="forbid")

    status_destino: StatusReversaoDestinoEnum = StatusReversaoDestinoEnum.BLOQUEADO
    justificativa: str = Field(min_length=5, max_length=255)
    data_referencia: Optional[date] = None

    @field_validator("justificativa")
    @classmethod
    def _validar_justificativa(cls, v: str) -> str:
        limpo = v.strip()
        if len(limpo) < 5 or len(limpo) > 255:
            raise ValueError("justificativa deve conter entre 5 e 255 caracteres.")
        return limpo


# ---------------------------------------------------------------------------
# US4: Relatórios gerenciais consolidados
# ---------------------------------------------------------------------------


class RecorteRelatorioFinanceiroSaida(BaseModel):
    """Metadados dos filtros aplicados e instante de consolidação do relatório."""

    model_config = ConfigDict(extra="forbid")

    periodo_letivo_id: Optional[int] = None
    periodo_letivo_codigo: Optional[str] = None
    situacao_adimplencia: Optional[SituacaoAdimplenciaEnum] = None
    tipo_beneficio: Optional[TipoBeneficioEnum] = None
    gerado_em: str


class DistribuicaoCategoriaBeneficioSaida(BaseModel):
    """Totalizadores por categoria de benefício (bolsa, desconto ou convênio)."""

    model_config = ConfigDict(extra="forbid")

    tipo_beneficio: TipoBeneficioEnum
    quantidade_ativos: int
    quantidade_inativos: int
    percentual_medio_ativo: Optional[str] = None
    valor_desconto_semestral_estimado: str


class RelatorioConsolidadoFinanceiroSaida(BaseModel):
    """Relatório gerencial consolidado de adimplência e benefícios financeiros."""

    model_config = ConfigDict(extra="forbid")

    recorte: RecorteRelatorioFinanceiroSaida
    total_contratos: int
    contratos_por_situacao: dict[str, int]
    percentual_adimplencia: Optional[str] = None
    percentual_inadimplencia: Optional[str] = None
    total_beneficios_ativos: int
    total_beneficios_inativos: int
    beneficios_por_categoria: list[DistribuicaoCategoriaBeneficioSaida]
    valor_bruto_total: str
    valor_descontos_total: str
    valor_liquido_total: str
    moeda: Literal["BRL"] = "BRL"
