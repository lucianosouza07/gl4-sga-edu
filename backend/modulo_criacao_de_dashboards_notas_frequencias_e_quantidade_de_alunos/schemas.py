"""Constantes normativas, enums e schemas Pydantic v2 do módulo de Dashboards Acadêmicos."""

from enum import Enum
import re
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, Field

PERFIL_ALUNO_ID = 1
PERFIL_PROFESSOR_ID = 2
PERFIL_SECRETARIA_ID = 3
PERFIL_FINANCEIRO_ID = 4
PERFIL_ADMIN_ID = 5

PERFIS_INSTITUCIONAIS: frozenset[int] = frozenset({PERFIL_SECRETARIA_ID, PERFIL_ADMIN_ID})

MEDIA_MINIMA_APROVACAO = 6.00
FREQUENCIA_MINIMA_PERCENTUAL = 75.00
FREQUENCIA_ATENCAO_PERCENTUAL = 80.00

PERIODO_CODIGO_REGEX = re.compile(r"^\d{4}\.[12]$")

FAIXAS_NOTA_PADRAO: tuple[str, ...] = ("0.0-3.9", "4.0-5.9", "6.0-7.9", "8.0-10.0")
STATUS_ACADEMICOS_CANONICOS: tuple[str, ...] = (
    "ATIVO",
    "TRANCADO",
    "TRANSFERIDO",
    "CANCELADO",
    "JUBILADO",
)
TIPOS_MOVIMENTACAO_EVASAO: tuple[str, ...] = (
    "TRANCAMENTO",
    "TRANSFERENCIA",
    "CANCELAMENTO",
    "JUBILAMENTO",
)


class EscopoVisibilidadeEnum(str, Enum):
    """Escopo RBAC resolvido para o usuário autenticado."""

    INSTITUCIONAL = "INSTITUCIONAL"
    COORDENACAO = "COORDENACAO"
    DOCENTE = "DOCENTE"
    DISCENTE = "DISCENTE"


class TurnoEnum(str, Enum):
    """Turnos válidos para oferta de turmas."""

    MATUTINO = "MATUTINO"
    VESPERTINO = "VESPERTINO"
    NOTURNO = "NOTURNO"
    INTEGRAL = "INTEGRAL"


class SituacaoAcademicaEnum(str, Enum):
    """Situações cadastrais canônicas de vínculo discente."""

    ATIVO = "ATIVO"
    TRANCADO = "TRANCADO"
    TRANSFERIDO = "TRANSFERIDO"
    CANCELADO = "CANCELADO"
    JUBILADO = "JUBILADO"


class ClassificacaoFrequenciaEnum(str, Enum):
    """Faixa normativa de assiduidade conforme limite de 25% de faltas."""

    REGULAR = "REGULAR"
    ALERTA_FREQUENCIA = "ALERTA_FREQUENCIA"
    LIMITE_FALTAS_ATINGIDO = "LIMITE_FALTAS_ATINGIDO"


class AcaoAuditoriaDashboardEnum(str, Enum):
    """Ações registradas na trilha imutável de auditoria para dashboards."""

    CONSULTA_DASHBOARD_ADMINISTRATIVO = "CONSULTA_DASHBOARD_ADMINISTRATIVO"
    ACESSO_NEGADO_RBAC = "ACESSO_NEGADO_RBAC"


class RecorteFiltroDashboard(BaseModel):
    """Metadados do recorte e filtros efetivamente aplicados na consolidação."""

    model_config = ConfigDict(extra="forbid")

    escopo_visibilidade: EscopoVisibilidadeEnum
    perfil_nome: str
    periodo_letivo_id: Optional[int] = None
    periodo_letivo_codigo: Optional[str] = None
    curso_id: Optional[int] = None
    disciplina_id: Optional[int] = None
    turma_id: Optional[int] = None
    turno: Optional[TurnoEnum] = None
    situacao_academica: Optional[SituacaoAcademicaEnum] = None
    ultimos_periodos: Optional[int] = Field(default=None, ge=1, le=12)
    gerado_em: str


class AlertaRiscoAcademicoItem(BaseModel):
    """Alerta de risco acadêmico minimizado conforme LGPD (sem CPF, e-mail, telefone ou nascimento)."""

    model_config = ConfigDict(extra="forbid")

    matricula: int
    nome: str
    curso_nome: Optional[str] = None
    turma_codigo: Optional[str] = None
    disciplina_nome: Optional[str] = None
    media_final: Optional[float] = Field(default=None, ge=0.0, le=10.0)
    ira: Optional[float] = Field(default=None, ge=0.0, le=10.0)
    percentual_frequencia: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    classificacao_frequencia: Optional[ClassificacaoFrequenciaEnum] = None
    motivos_alerta: list[str]


class EventoAuditoriaDashboardResposta(BaseModel):
    """Registro individual da trilha imutável de auditoria do módulo de dashboards."""

    model_config = ConfigDict(extra="forbid")

    id_auditoria: int
    usuario_id: Optional[int] = None
    entidade_afetada: str
    id_registro_afetado: Optional[str] = None
    acao: str
    dados_novos: Optional[dict[str, Any]] = None
    ip_origem: str
    data_hora: str


# ---------------------------------------------------------------------------
# US1: Dashboard Consolidado de Notas e Rendimento Acadêmico
# ---------------------------------------------------------------------------


class FaixaNotaItem(BaseModel):
    """Distribuição quantitativa e percentual em uma faixa numérica de 0.0 a 10.0."""

    model_config = ConfigDict(extra="forbid")

    faixa: str
    quantidade: int = Field(ge=0)
    percentual: float = Field(ge=0.0, le=100.0)


class AgrupamentoNotasItem(BaseModel):
    """Métricas de notas agrupadas por curso, disciplina ou turma."""

    model_config = ConfigDict(extra="forbid")

    chave_id: int
    codigo: str
    nome: str
    total_matriculas: int = Field(ge=0)
    total_avaliados: int = Field(ge=0)
    sem_lancamento_nota: int = Field(ge=0)
    media_notas: Optional[float] = Field(default=None, ge=0.0, le=10.0)
    aprovados_nota: int = Field(ge=0)
    reprovados_nota: int = Field(ge=0)
    taxa_aprovacao_percentual: Optional[float] = Field(default=None, ge=0.0, le=100.0)


class EvolucaoIraPeriodoItem(BaseModel):
    """Série histórica de IRA e média de notas por período letivo."""

    model_config = ConfigDict(extra="forbid")

    periodo_letivo_id: int
    periodo_letivo_codigo: str
    ira_medio: Optional[float] = Field(default=None, ge=0.0, le=10.0)
    media_notas: Optional[float] = Field(default=None, ge=0.0, le=10.0)
    total_avaliados: int = Field(ge=0)


class DashboardNotasResposta(BaseModel):
    """Resposta completa do dashboard de notas e rendimento acadêmico."""

    model_config = ConfigDict(extra="forbid")

    recorte: RecorteFiltroDashboard
    total_matriculas_recorte: int = Field(ge=0)
    total_avaliados: int = Field(ge=0)
    sem_lancamento_nota: int = Field(ge=0)
    media_geral: Optional[float] = Field(default=None, ge=0.0, le=10.0)
    ira_medio: Optional[float] = Field(default=None, ge=0.0, le=10.0)
    aprovados_nota: int = Field(ge=0)
    reprovados_nota: int = Field(ge=0)
    taxa_aprovacao_percentual: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    taxa_reprovacao_nota_percentual: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    distribuicao_faixas: list[FaixaNotaItem]
    por_curso: list[AgrupamentoNotasItem]
    por_disciplina: list[AgrupamentoNotasItem]
    por_turma: list[AgrupamentoNotasItem]
    evolucao_periodos: list[EvolucaoIraPeriodoItem]
    alertas_baixo_rendimento: list[AlertaRiscoAcademicoItem]


# ---------------------------------------------------------------------------
# US2: Dashboard de Frequências e Alertas de Infrequência
# ---------------------------------------------------------------------------


class DistribuicaoFrequenciaResumo(BaseModel):
    """Contagem de vínculos nas faixas normativas de assiduidade."""

    model_config = ConfigDict(extra="forbid")

    regular: int = Field(ge=0)
    alerta_frequencia: int = Field(ge=0)
    limite_faltas_atingido: int = Field(ge=0)
    sem_lancamento_frequencia: int = Field(ge=0)


class AgrupamentoFrequenciaItem(BaseModel):
    """Métricas de frequência agrupadas por curso, disciplina ou turma."""

    model_config = ConfigDict(extra="forbid")

    chave_id: int
    codigo: str
    nome: str
    total_matriculas: int = Field(ge=0)
    total_com_frequencia: int = Field(ge=0)
    sem_lancamento_frequencia: int = Field(ge=0)
    taxa_media_presenca: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    regular: int = Field(ge=0)
    alerta_frequencia: int = Field(ge=0)
    limite_faltas_atingido: int = Field(ge=0)


class DashboardFrequenciasResposta(BaseModel):
    """Resposta completa do dashboard de frequências e alertas de infrequência."""

    model_config = ConfigDict(extra="forbid")

    recorte: RecorteFiltroDashboard
    total_matriculas_recorte: int = Field(ge=0)
    total_com_frequencia: int = Field(ge=0)
    sem_lancamento_frequencia: int = Field(ge=0)
    taxa_media_presenca: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    distribuicao: DistribuicaoFrequenciaResumo
    por_curso: list[AgrupamentoFrequenciaItem]
    por_disciplina: list[AgrupamentoFrequenciaItem]
    por_turma: list[AgrupamentoFrequenciaItem]
    total_alertas_frequencia: int = Field(ge=0)
    alertas_frequencia: list[AlertaRiscoAcademicoItem]


# ---------------------------------------------------------------------------
# US3: Dashboard de Quantidade de Alunos e Evolução de Vínculos
# ---------------------------------------------------------------------------


class DistribuicaoStatusAlunos(BaseModel):
    """Contagem de alunos únicos por situação cadastral canônica."""

    model_config = ConfigDict(extra="forbid")

    ATIVO: int = Field(default=0, ge=0)
    TRANCADO: int = Field(default=0, ge=0)
    TRANSFERIDO: int = Field(default=0, ge=0)
    CANCELADO: int = Field(default=0, ge=0)
    JUBILADO: int = Field(default=0, ge=0)


class QuantidadePorCursoItem(BaseModel):
    """Quantitativo de alunos únicos e matrículas em turmas por curso."""

    model_config = ConfigDict(extra="forbid")

    curso_id: int
    codigo_mec: str
    curso_nome: str
    total_alunos_unicos: int = Field(ge=0)
    total_alunos_ativos: int = Field(ge=0)
    total_matriculas_turmas: int = Field(ge=0)


class QuantidadePorTurnoItem(BaseModel):
    """Quantitativo de turmas, alunos únicos, matrículas e ocupação por turno."""

    model_config = ConfigDict(extra="forbid")

    turno: str
    total_turmas: int = Field(ge=0)
    total_alunos_unicos: int = Field(ge=0)
    total_matriculas_turmas: int = Field(ge=0)
    vagas_totais: int = Field(ge=0)
    taxa_ocupacao_percentual: Optional[float] = Field(default=None, ge=0.0, le=100.0)


class QuantidadePorTurmaItem(BaseModel):
    """Quantitativo de alunos matriculados e taxa de ocupação por turma."""

    model_config = ConfigDict(extra="forbid")

    turma_id: int
    codigo_turma: str
    disciplina_nome: str
    curso_nome: str
    periodo_letivo_codigo: str
    turno: str
    alunos_matriculados: int = Field(ge=0)
    vagas_totais: int = Field(ge=0)
    taxa_ocupacao_percentual: Optional[float] = Field(default=None, ge=0.0, le=100.0)


class EvolucaoAlunosPeriodoItem(BaseModel):
    """Série histórica de quantitativo discente e evasão deferida por período letivo."""

    model_config = ConfigDict(extra="forbid")

    periodo_letivo_id: int
    periodo_letivo_codigo: str
    total_alunos_unicos: int = Field(ge=0)
    total_matriculas_turmas: int = Field(ge=0)
    total_turmas: int = Field(ge=0)
    movimentacoes_evasao_deferidas: int = Field(ge=0)


class DashboardAlunosResposta(BaseModel):
    """Resposta completa do dashboard de quantidade de alunos e evolução de vínculos."""

    model_config = ConfigDict(extra="forbid")

    recorte: RecorteFiltroDashboard
    total_alunos_unicos: int = Field(ge=0)
    total_alunos_ativos: int = Field(ge=0)
    total_matriculas_turmas: int = Field(ge=0)
    total_turmas: int = Field(ge=0)
    taxa_ocupacao_media_percentual: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    distribuicao_status: DistribuicaoStatusAlunos
    por_curso: list[QuantidadePorCursoItem]
    por_turno: list[QuantidadePorTurnoItem]
    por_turma: list[QuantidadePorTurmaItem]
    evolucao_periodos: list[EvolucaoAlunosPeriodoItem]


# ---------------------------------------------------------------------------
# US4: Resumo Executivo Unificado
# ---------------------------------------------------------------------------


class DashboardResumoResposta(BaseModel):
    """Resumo executivo unificado com KPIs de notas, frequências e quantidade de alunos."""

    model_config = ConfigDict(extra="forbid")

    recorte: RecorteFiltroDashboard
    total_alunos_unicos: int = Field(ge=0)
    total_alunos_ativos: int = Field(ge=0)
    total_matriculas_turmas: int = Field(ge=0)
    total_turmas: int = Field(ge=0)
    taxa_ocupacao_media_percentual: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    media_geral_notas: Optional[float] = Field(default=None, ge=0.0, le=10.0)
    ira_medio: Optional[float] = Field(default=None, ge=0.0, le=10.0)
    taxa_aprovacao_percentual: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    taxa_media_presenca: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    total_em_alerta_frequencia: int = Field(ge=0)
    total_limite_faltas_atingido: int = Field(ge=0)
    total_alertas_risco: int = Field(ge=0)
    distribuicao_status_alunos: Optional[DistribuicaoStatusAlunos] = None
