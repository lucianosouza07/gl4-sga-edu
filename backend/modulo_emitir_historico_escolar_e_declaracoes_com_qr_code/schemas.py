"""Schemas Pydantic v2, enums de domínio e validadores do módulo SGA-30."""

from enum import Enum
import re
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

PERFIL_ALUNO_ID = 1
PERFIL_PROFESSOR_ID = 2
PERFIL_SECRETARIA_ID = 3
PERFIL_FINANCEIRO_ID = 4
PERFIL_ADMIN_ID = 5

PERFIS_ADMINISTRATIVOS_DOC: frozenset[int] = frozenset({PERFIL_SECRETARIA_ID, PERFIL_ADMIN_ID})

PERIODO_LETIVO_REGEX = re.compile(r"^\d{4}\.[12]$")
FORMATO_ACERVO_PADRAO = "PDF_A_ASSINADO"
PRAZO_GUARDA_HISTORICO = "PERMANENTE"
PRAZO_GUARDA_DECLARACAO = "10_ANOS"
PERCENTUAL_PROVAVEL_CONCLUINTE = 75.0


class TipoDocumentoDiscenteEnum(str, Enum):
    """Tipos oficiais de documentos discentes emitidos pelo módulo."""

    HISTORICO_ESCOLAR = "HISTORICO_ESCOLAR"
    ATESTADO_MATRICULA = "ATESTADO_MATRICULA"
    DECLARACAO_SITUACAO_ACADEMICA = "DECLARACAO_SITUACAO_ACADEMICA"
    DECLARACAO_INTEGRALIZACAO = "DECLARACAO_INTEGRALIZACAO"


class TipoDeclaracaoEnum(str, Enum):
    """Tipos de atestados e declarações acadêmicas padronizadas."""

    ATESTADO_MATRICULA = "ATESTADO_MATRICULA"
    DECLARACAO_SITUACAO_ACADEMICA = "DECLARACAO_SITUACAO_ACADEMICA"
    DECLARACAO_INTEGRALIZACAO = "DECLARACAO_INTEGRALIZACAO"


class PortariaMECEnum(str, Enum):
    """Portarias do MEC para custódia no Acervo Acadêmico Digital."""

    PORTARIA_MEC_360_2022 = "PORTARIA_MEC_360_2022"
    PORTARIA_MEC_315_2018 = "PORTARIA_MEC_315_2018"


class StatusCustodiaEnum(str, Enum):
    """Estados de custódia e integridade no Acervo Acadêmico Digital MEC."""

    INTEGRO = "INTEGRO"
    REVOGADO = "REVOGADO"
    CORROMPIDO = "CORROMPIDO"


class StatusValidacaoPublicaEnum(str, Enum):
    """Status retornados na consulta pública de validação por QR Code."""

    VALIDO = "VALIDO"
    REVOGADO = "REVOGADO"


def _normalizar_texto_opcional(valor: Optional[str], max_len: int, nome_campo: str) -> Optional[str]:
    if valor is None:
        return None
    limpo = valor.strip()
    if not limpo:
        return None
    if len(limpo) > max_len:
        raise ValueError(f"{nome_campo} deve conter no máximo {max_len} caracteres.")
    return limpo


def _validar_periodo_opcional(valor: Optional[str], nome_campo: str) -> Optional[str]:
    if valor is None:
        return None
    limpo = valor.strip()
    if not limpo:
        return None
    if not PERIODO_LETIVO_REGEX.match(limpo):
        raise ValueError(f"{nome_campo} deve seguir o formato YYYY.1 ou YYYY.2.")
    return limpo


def _chave_ordenacao_periodo(periodo: str) -> tuple[int, int]:
    ano_str, sem_str = periodo.split(".", 1)
    return int(ano_str), int(sem_str)


class HistoricoEscolarEntrada(BaseModel):
    """Payload de entrada para emissão de histórico escolar completo ou parcial."""

    model_config = ConfigDict(extra="forbid")

    aluno_matricula: Optional[int] = Field(
        default=None,
        gt=0,
        description="Opcional para discente (usa própria matrícula); obrigatório para Secretaria/Coordenação/Admin.",
    )
    periodo_inicio: Optional[str] = Field(
        default=None,
        description="Período letivo inicial no formato YYYY.1 ou YYYY.2 (para histórico parcial).",
    )
    periodo_fim: Optional[str] = Field(
        default=None,
        description="Período letivo final no formato YYYY.1 ou YYYY.2 (para histórico parcial).",
    )
    portaria_referencia: PortariaMECEnum = Field(
        default=PortariaMECEnum.PORTARIA_MEC_360_2022,
        description="Portaria MEC de referência para custódia no acervo.",
    )
    observacoes: Optional[str] = Field(
        default=None,
        description="Observações institucionais opcionais (máximo 500 caracteres).",
    )

    @field_validator("periodo_inicio")
    @classmethod
    def validar_periodo_inicio(cls, valor: Optional[str]) -> Optional[str]:
        return _validar_periodo_opcional(valor, "periodo_inicio")

    @field_validator("periodo_fim")
    @classmethod
    def validar_periodo_fim(cls, valor: Optional[str]) -> Optional[str]:
        return _validar_periodo_opcional(valor, "periodo_fim")

    @field_validator("observacoes")
    @classmethod
    def validar_observacoes(cls, valor: Optional[str]) -> Optional[str]:
        return _normalizar_texto_opcional(valor, 500, "Observações")

    @model_validator(mode="after")
    def validar_intervalo_periodos(self) -> "HistoricoEscolarEntrada":
        if self.periodo_inicio and self.periodo_fim:
            if _chave_ordenacao_periodo(self.periodo_inicio) > _chave_ordenacao_periodo(self.periodo_fim):
                raise ValueError("periodo_inicio não pode ser posterior a periodo_fim.")
        return self


class DeclaracaoAcademicaEntrada(BaseModel):
    """Payload de entrada para emissão de atestado de matrícula ou declaração acadêmica."""

    model_config = ConfigDict(extra="forbid")

    aluno_matricula: Optional[int] = Field(
        default=None,
        gt=0,
        description="Opcional para discente (usa própria matrícula); obrigatório para Secretaria/Coordenação/Admin.",
    )
    tipo_declaracao: TipoDeclaracaoEnum = Field(
        ...,
        description="Tipo de atestado ou declaração acadêmica solicitada.",
    )
    periodo_letivo: Optional[str] = Field(
        default=None,
        description="Período letivo de referência no formato YYYY.1 ou YYYY.2 (padrão: período vigente).",
    )
    finalidade: Optional[str] = Field(
        default=None,
        description="Finalidade informada para a declaração (máximo 250 caracteres).",
    )
    portaria_referencia: PortariaMECEnum = Field(
        default=PortariaMECEnum.PORTARIA_MEC_360_2022,
        description="Portaria MEC de referência para custódia no acervo.",
    )

    @field_validator("periodo_letivo")
    @classmethod
    def validar_periodo_letivo(cls, valor: Optional[str]) -> Optional[str]:
        return _validar_periodo_opcional(valor, "periodo_letivo")

    @field_validator("finalidade")
    @classmethod
    def validar_finalidade(cls, valor: Optional[str]) -> Optional[str]:
        return _normalizar_texto_opcional(valor, 250, "Finalidade")


class RevogacaoDocumentoEntrada(BaseModel):
    """Payload de entrada para revogação controlada de documento emitido."""

    model_config = ConfigDict(extra="forbid")

    motivo: str = Field(
        ...,
        description="Justificativa formal obrigatória da revogação (10 a 500 caracteres).",
    )

    @field_validator("motivo")
    @classmethod
    def validar_motivo(cls, valor: str) -> str:
        limpo = valor.strip()
        if len(limpo) < 10 or len(limpo) > 500:
            raise ValueError("Motivo da revogação deve conter entre 10 e 500 caracteres.")
        return limpo


class DisciplinaHistoricoItem(BaseModel):
    """Item de disciplina consolidado no histórico escolar."""

    periodo_letivo: str
    codigo_disciplina: str
    nome_disciplina: str
    carga_horaria: int
    creditos: int
    natureza: str
    media_final: Optional[float] = None
    percentual_frequencia: float
    situacao: str


class ResumoAcademicoConsolidado(BaseModel):
    """Indicadores acadêmicos consolidados no instante da emissão."""

    ira: float
    carga_horaria_integralizada: int
    carga_horaria_minima: int
    percentual_integralizacao: float
    total_disciplinas: int
    disciplinas_aprovadas: int
    disciplinas_em_curso: int
    provavel_concluinte: bool


class CustodiaMECResposta(BaseModel):
    """Metadados de custódia do documento no Acervo Acadêmico Digital MEC."""

    id_acervo: int
    portaria_referencia: PortariaMECEnum
    formato_arquivo: str
    assinatura_icp_brasil: str
    carimbo_tempo: str
    prazo_guarda: str
    status_custodia: StatusCustodiaEnum


class DocumentoDiscenteResposta(BaseModel):
    """Resposta completa de emissão, consulta detalhada ou revogação de documento discente."""

    id_documento: int
    aluno_matricula: int
    aluno_nome: str
    curso_nome: str
    tipo_documento: TipoDocumentoDiscenteEnum
    escopo_referencia: str
    codigo_verificacao: str
    hash_sha256: str
    pdf_hash_sha256: str
    url_validacao_qrcode: str
    url_download_pdf: str
    emitido_em: str
    valido: bool
    revogado_em: Optional[str] = None
    motivo_revogacao: Optional[str] = None
    custodia_mec: CustodiaMECResposta
    conteudo_consolidado: dict[str, Any]


class DocumentoDiscenteResumo(BaseModel):
    """Resumo de documento retornado nas listagens paginadas."""

    id_documento: int
    aluno_matricula: int
    tipo_documento: TipoDocumentoDiscenteEnum
    escopo_referencia: str
    codigo_verificacao: str
    emitido_em: str
    valido: bool
    revogado_em: Optional[str] = None
    status_custodia: StatusCustodiaEnum
    url_download_pdf: str


class ListagemDocumentosResposta(BaseModel):
    """Resposta paginada de listagem de documentos emitidos."""

    total: int
    pagina: int
    limite: int
    itens: list[DocumentoDiscenteResumo]


class ValidacaoPublicaLGPDResposta(BaseModel):
    """Resposta da validação pública via QR Code ou código verificador com minimização LGPD."""

    autentico: bool
    valido: bool
    status_validacao: StatusValidacaoPublicaEnum
    codigo_verificacao: str
    tipo_documento: TipoDocumentoDiscenteEnum
    escopo_referencia: str
    titular_mascarado: str
    curso_nome: str
    emitido_em: str
    revogado_em: Optional[str] = None
    hash_sha256_resumido: str
    portaria_referencia: PortariaMECEnum
    status_custodia: StatusCustodiaEnum
    mensagem: str


class VerificacaoIntegridadeResposta(BaseModel):
    """Resultado da verificação criptográfica de integridade no Acervo Digital MEC."""

    id_documento: int
    codigo_verificacao: str
    integro: bool
    hash_conteudo_valido: bool
    hash_pdf_valido: bool
    assinatura_valida: bool
    status_custodia: StatusCustodiaEnum
    verificado_em: str
    detalhes: str


class EventoAuditoriaResposta(BaseModel):
    """Registro individual da trilha imutável de auditoria."""

    id_auditoria: int
    usuario_id: Optional[int] = None
    entidade_afetada: str
    id_registro_afetado: Optional[str] = None
    acao: str
    dados_anteriores: Optional[dict[str, Any]] = None
    dados_novos: Optional[dict[str, Any]] = None
    ip_origem: str
    data_hora: str


class ListagemAuditoriaResposta(BaseModel):
    """Resposta paginada de eventos auditados."""

    total: int
    pagina: int
    limite: int
    itens: list[EventoAuditoriaResposta]
