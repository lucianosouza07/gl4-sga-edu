"""Schemas Pydantic v2 e enums de domínio para Matrícula e Rematrícula Online (SGA-28)."""

from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator

PERFIL_ALUNO = 1
PERFIL_PROFESSOR = 2
PERFIL_SECRETARIA = 3
PERFIL_FINANCEIRO = 4
PERFIL_ADMIN = 5

PERFIS_MATRICULA_AUTORIZADOS: frozenset[int] = frozenset(
    {PERFIL_ALUNO, PERFIL_SECRETARIA, PERFIL_ADMIN}
)
PERFIS_OPERADORES_AUTORIZADOS: frozenset[int] = frozenset(
    {PERFIL_SECRETARIA, PERFIL_ADMIN}
)

STATUS_PERIODO_ABERTO: frozenset[str] = frozenset(
    {"ABERTO", "MATRICULA_ABERTA", "EM_ANDAMENTO"}
)
SITUACOES_CUMPRIDAS: frozenset[str] = frozenset(
    {"APROVADO", "DISPENSADO", "APROVEITADO"}
)
STATUS_ADIMPLENCIA_IMPEDITIVO: frozenset[str] = frozenset(
    {"INADIMPLENTE", "BLOQUEADO"}
)
STATUS_ADIMPLENCIA_LIBERADO: frozenset[str] = frozenset(
    {"LIBERADO", "DESBLOQUEADO"}
)
STATUS_COBRANCA_IMPEDITIVO: frozenset[str] = frozenset(
    {"ATRASADA", "VENCIDA", "INADIMPLENTE"}
)

TIPO_DOCUMENTO_COMPROVANTE = "COMPROVANTE_MATRICULA"
ACOES_AUDITORIA_MATRICULA: tuple[str, ...] = (
    "MATRICULA_INICIAL_CONFIRMADA",
    "REMATRICULA_CONFIRMADA",
    "MATRICULA_TURMA_CANCELADA",
    "COMPROVANTE_MATRICULA_EMITIDO",
)


class TipoOperacaoMatriculaEnum(str, Enum):
    """Tipo de processo de matrícula submetido pelo discente ou operador."""

    MATRICULA_INICIAL = "MATRICULA_INICIAL"
    REMATRICULA = "REMATRICULA"


class CodigoImpedimentoEnum(str, Enum):
    """Códigos padronizados de bloqueio na validação e efetivação de matrícula."""

    ALUNO_INATIVO = "ALUNO_INATIVO"
    PERIODO_FECHADO = "PERIODO_FECHADO"
    PENDENCIA_FINANCEIRA = "PENDENCIA_FINANCEIRA"
    TURMA_NAO_ENCONTRADA = "TURMA_NAO_ENCONTRADA"
    TURMA_NAO_ABERTA = "TURMA_NAO_ABERTA"
    PERIODO_DIVERGENTE = "PERIODO_DIVERGENTE"
    FORA_DA_MATRIZ = "FORA_DA_MATRIZ"
    TURMA_DUPLICADA = "TURMA_DUPLICADA"
    DISCIPLINA_DUPLICADA = "DISCIPLINA_DUPLICADA"
    DISCIPLINA_JA_CUMPRIDA = "DISCIPLINA_JA_CUMPRIDA"
    PREREQUISITO_PENDENTE = "PREREQUISITO_PENDENTE"
    CORREQUISITO_PENDENTE = "CORREQUISITO_PENDENTE"
    CHOQUE_HORARIO = "CHOQUE_HORARIO"
    SEM_VAGAS = "SEM_VAGAS"


class HorarioItemSaida(BaseModel):
    """Faixa horária semanal de uma turma ofertada."""

    dia_semana: int = Field(ge=1, le=7)
    hora_inicio: str
    hora_fim: str


class ImpedimentoSaida(BaseModel):
    """Motivo estruturado de bloqueio acadêmico, financeiro ou de capacidade."""

    codigo: CodigoImpedimentoEnum
    mensagem: str


class PendenciaFinanceiraItemSaida(BaseModel):
    """Detalhe higienizado de pendência financeira impeditiva (sem dados bancários sensíveis)."""

    numero_contrato: str
    situacao_adimplencia: str
    competencia: Optional[str] = None
    numero_parcela: Optional[int] = None
    data_vencimento: Optional[str] = None
    status_cobranca: Optional[str] = None
    motivo: str


class SituacaoFinanceiraSaida(BaseModel):
    """Diagnóstico consolidado de elegibilidade financeira para matrícula/rematrícula."""

    elegivel: bool
    status: str
    pendencias: list[PendenciaFinanceiraItemSaida] = Field(default_factory=list)


class SolicitacaoMatriculaEntrada(BaseModel):
    """Payload de entrada para pré-validação de lote de matrícula/rematrícula."""

    model_config = ConfigDict(extra="forbid")

    aluno_matricula: Optional[int] = Field(default=None, gt=0)
    periodo_letivo_id: int = Field(gt=0)
    tipo_operacao: TipoOperacaoMatriculaEnum = TipoOperacaoMatriculaEnum.REMATRICULA
    turmas_ids: list[int] = Field(min_length=1)

    @field_validator("turmas_ids")
    @classmethod
    def validar_turmas_positivas(cls, valor: list[int]) -> list[int]:
        for turma_id in valor:
            if turma_id <= 0:
                raise ValueError("Todos os identificadores em turmas_ids devem ser inteiros positivos.")
        return valor


class ConfirmacaoMatriculaEntrada(SolicitacaoMatriculaEntrada):
    """Payload de entrada para efetivação transacional de matrícula/rematrícula."""

    model_config = ConfigDict(extra="forbid")

    emitir_comprovante: bool = True


class CancelamentoMatriculaEntrada(BaseModel):
    """Payload opcional para cancelamento de inscrição em turma."""

    model_config = ConfigDict(extra="forbid")

    motivo: Optional[str] = Field(default=None, max_length=300)

    @field_validator("motivo")
    @classmethod
    def normalizar_motivo(cls, valor: Optional[str]) -> Optional[str]:
        if valor is None:
            return None
        limpo = valor.strip()
        return limpo if limpo else None


class EmissaoComprovanteEntrada(BaseModel):
    """Payload de entrada para emissão sob demanda de comprovante digital."""

    model_config = ConfigDict(extra="forbid")

    aluno_matricula: Optional[int] = Field(default=None, gt=0)
    periodo_letivo_id: int = Field(gt=0)


class OfertaTurmaItemSaida(BaseModel):
    """Item de oferta de turma enriquecido com diagnóstico de elegibilidade."""

    id_turma: int
    codigo_turma: str
    disciplina_id: int
    disciplina_codigo: str
    disciplina_nome: str
    semestre_ideal: int
    carga_horaria: int
    creditos: int
    natureza: str
    turno: str
    status_turma: str
    professor_nome: Optional[str] = None
    sala_codigo: Optional[str] = None
    vagas_totais: int
    vagas_ocupadas: int
    vagas_disponiveis: int
    horarios: list[HorarioItemSaida]
    ja_matriculado: bool
    elegivel: bool
    motivos_bloqueio: list[ImpedimentoSaida]


class OfertaMatriculaSaida(BaseModel):
    """Resposta da consulta de catálogo de turmas ofertadas ao discente."""

    aluno_matricula: int
    aluno_nome: str
    curso_id: Optional[int] = None
    curso_nome: Optional[str] = None
    status_academico: str
    periodo_letivo_id: int
    periodo_codigo: str
    periodo_status: str
    tipo_operacao: TipoOperacaoMatriculaEnum
    situacao_financeira: SituacaoFinanceiraSaida
    total_turmas: int
    turmas: list[OfertaTurmaItemSaida]


class TurmaAvaliadaSaida(BaseModel):
    """Resultado individual da pré-validação de uma turma selecionada no lote."""

    turma_id: int
    codigo_turma: Optional[str] = None
    disciplina_nome: Optional[str] = None
    elegivel: bool
    impedimentos: list[ImpedimentoSaida]


class ValidacaoMatriculaSaida(BaseModel):
    """Parecer consolidado da simulação/pré-validação de matrícula."""

    valido: bool
    aluno_matricula: int
    periodo_letivo_id: int
    tipo_operacao: TipoOperacaoMatriculaEnum
    situacao_financeira: SituacaoFinanceiraSaida
    impedimentos_gerais: list[ImpedimentoSaida]
    turmas_avaliadas: list[TurmaAvaliadaSaida]


class MatriculaEfetivadaItemSaida(BaseModel):
    """Turma efetivamente inscrita após confirmação atômica."""

    id_matricula_turma: int
    turma_id: int
    codigo_turma: str
    disciplina_codigo: str
    disciplina_nome: str
    carga_horaria: int
    situacao: str
    reativada: bool
    data_matricula: str
    horarios: list[HorarioItemSaida]


class ComprovanteResumoSaida(BaseModel):
    """Metadados essenciais de autenticidade de um comprovante digital emitido."""

    id_documento: int
    tipo_documento: str
    codigo_verificacao: str
    hash_sha256: str
    url_validacao_qrcode: str
    emitido_em: str
    valido: bool


class ConfirmacaoMatriculaSaida(BaseModel):
    """Resposta da efetivação transacional de matrícula ou rematrícula."""

    status: str
    tipo_operacao: TipoOperacaoMatriculaEnum
    aluno_matricula: int
    aluno_nome: str
    periodo_letivo_id: int
    periodo_codigo: str
    matriculas_efetivadas: list[MatriculaEfetivadaItemSaida]
    carga_horaria_total_periodo: int
    comprovante: Optional[ComprovanteResumoSaida] = None


class MatriculaGradeItemSaida(BaseModel):
    """Item da grade matriculada do estudante em um período letivo."""

    id_matricula_turma: int
    turma_id: int
    codigo_turma: str
    disciplina_id: int
    disciplina_codigo: str
    disciplina_nome: str
    carga_horaria: int
    creditos: int
    professor_nome: Optional[str] = None
    sala_codigo: Optional[str] = None
    turno: str
    situacao: str
    data_matricula: str
    horarios: list[HorarioItemSaida]


class GradeMatriculadaSaida(BaseModel):
    """Grade consolidada do estudante em um período letivo."""

    aluno_matricula: int
    aluno_nome: str
    curso_nome: Optional[str] = None
    periodo_letivo_id: int
    periodo_codigo: str
    total_turmas_ativas: int
    carga_horaria_total_ativa: int
    matriculas: list[MatriculaGradeItemSaida]


class CancelamentoMatriculaSaida(BaseModel):
    """Confirmação de cancelamento de inscrição em turma e liberação de vaga."""

    id_matricula_turma: int
    aluno_matricula: int
    turma_id: int
    codigo_turma: str
    situacao_anterior: str
    situacao_atual: str
    vagas_ocupadas_turma: int
    vagas_disponiveis_turma: int


class ComprovanteTurmaItemSaida(BaseModel):
    """Item de turma constante no comprovante digital oficial de matrícula."""

    codigo_turma: str
    disciplina_codigo: str
    disciplina_nome: str
    carga_horaria: int
    turno: str
    professor_nome: Optional[str] = None
    sala_codigo: Optional[str] = None
    horarios: list[HorarioItemSaida]


class ComprovanteMatriculaSaida(ComprovanteResumoSaida):
    """Comprovante digital completo de matrícula e grade horária consolidada."""

    aluno_matricula: int
    aluno_nome: str
    curso_nome: Optional[str] = None
    periodo_letivo_id: int
    periodo_codigo: str
    tipo_operacao: str
    total_turmas: int
    carga_horaria_total: int
    turmas: list[ComprovanteTurmaItemSaida]


class ListaComprovantesSaida(BaseModel):
    """Listagem de comprovantes digitais emitidos para um estudante."""

    aluno_matricula: int
    total: int
    comprovantes: list[ComprovanteMatriculaSaida]


class ValidacaoPublicaComprovanteSaida(BaseModel):
    """Resposta pública higienizada (LGPD) da conferência de autenticidade via QR Code."""

    valido: bool
    codigo_verificacao: str
    tipo_documento: str
    aluno_matricula: int
    aluno_nome: str
    curso_nome: Optional[str] = None
    periodo_codigo: str
    total_turmas: int
    carga_horaria_total: int
    emitido_em: str
    hash_sha256: str
    integridade_verificada: bool
    mensagem: str


class EventoAuditoriaMatriculaSaida(BaseModel):
    """Evento individual higienizado da trilha de auditoria do módulo."""

    id_auditoria: int
    usuario_id: Optional[int] = None
    entidade_afetada: str
    id_registro_afetado: Optional[str] = None
    acao: str
    dados_anteriores: Optional[dict[str, Any]] = None
    dados_novos: Optional[dict[str, Any]] = None
    ip_origem: str
    data_hora: str


class ListaAuditoriaMatriculaSaida(BaseModel):
    """Listagem cronológica reversa da trilha de auditoria do módulo."""

    total: int
    eventos: list[EventoAuditoriaMatriculaSaida]
