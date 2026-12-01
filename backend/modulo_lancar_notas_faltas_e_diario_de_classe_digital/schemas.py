"""Schemas Pydantic v2 e enums para Diário de Classe Digital (SGA-32)."""

from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator

PERFIL_ALUNO = 1
PERFIL_PROFESSOR = 2
PERFIL_SECRETARIA = 3
PERFIL_FINANCEIRO = 4
PERFIL_ADMIN = 5

PERFIS_DIARIO_AUTORIZADOS: frozenset[int] = frozenset(
    {PERFIL_PROFESSOR, PERFIL_SECRETARIA, PERFIL_ADMIN}
)
PERFIS_OPERADORES_AUTORIZADOS: frozenset[int] = frozenset(
    {PERFIL_SECRETARIA, PERFIL_ADMIN}
)

MEDIA_MINIMA_APROVACAO = 6.00
FREQUENCIA_MINIMA_PERCENTUAL = 75.00
FREQUENCIA_ATENCAO_PERCENTUAL = 80.00

ACOES_AUDITORIA_DIARIO: tuple[str, ...] = (
    "NOTA_LANCADA",
    "FREQUENCIA_REGISTRADA",
    "DIARIO_FECHADO",
    "DIARIO_REABERTO",
)


class AlertaFrequenciaEnum(str, Enum):
    """Indicador de risco de infrequência conforme limite de 25% de faltas."""

    REGULAR = "REGULAR"
    ALERTA_FREQUENCIA = "ALERTA_FREQUENCIA"
    LIMITE_FALTAS_ATINGIDO = "LIMITE_FALTAS_ATINGIDO"


class SituacaoFinalDiarioEnum(str, Enum):
    """Situação final atribuída no fechamento do diário de classe digital."""

    APROVADO = "APROVADO"
    REPROVADO_POR_NOTA = "REPROVADO_POR_NOTA"
    REPROVADO_POR_FALTA = "REPROVADO_POR_FALTA"


class NotaLancamentoItemEntrada(BaseModel):
    """Item individual de lançamento ou atualização de nota por etapa."""

    model_config = ConfigDict(extra="forbid")

    aluno_matricula: int = Field(gt=0)
    etapa: str = Field(min_length=1, max_length=30)
    nota: float = Field(ge=0.0, le=10.0)
    peso: float = Field(default=1.0, gt=0.0, le=100.0)
    observacao: Optional[str] = Field(default=None, max_length=255)

    @field_validator("etapa")
    @classmethod
    def normalizar_etapa(cls, valor: str) -> str:
        limpo = valor.strip().upper()
        if not limpo:
            raise ValueError("Etapa avaliativa não pode ser vazia.")
        return limpo

    @field_validator("observacao")
    @classmethod
    def normalizar_obs(cls, valor: Optional[str]) -> Optional[str]:
        if valor is None:
            return None
        limpo = valor.strip()
        return limpo if limpo else None


class LancamentoNotasEntrada(BaseModel):
    """Lote de lançamentos de notas para estudantes da turma."""

    model_config = ConfigDict(extra="forbid")

    lancamentos: list[NotaLancamentoItemEntrada] = Field(min_length=1)


class ChamadaAlunoItemEntrada(BaseModel):
    """Registro individual de presença ou falta em uma data de aula."""

    model_config = ConfigDict(extra="forbid")

    aluno_matricula: int = Field(gt=0)
    presente: bool
    justificativa: Optional[str] = Field(default=None, max_length=255)

    @field_validator("justificativa")
    @classmethod
    def normalizar_justificativa(cls, valor: Optional[str]) -> Optional[str]:
        if valor is None:
            return None
        limpo = valor.strip()
        return limpo if limpo else None


class LancamentoFrequenciaEntrada(BaseModel):
    """Lote de chamada diária de frequência para a turma."""

    model_config = ConfigDict(extra="forbid")

    data_aula: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    quantidade_aulas: int = Field(default=2, ge=1, le=12)
    chamadas: list[ChamadaAlunoItemEntrada] = Field(min_length=1)


class ReaberturaDiarioEntrada(BaseModel):
    """Justificativa obrigatória para reabertura excepcional de diário encerrado."""

    model_config = ConfigDict(extra="forbid")

    justificativa: str = Field(min_length=5, max_length=500)

    @field_validator("justificativa")
    @classmethod
    def validar_justificativa(cls, valor: str) -> str:
        limpo = valor.strip()
        if len(limpo) < 5:
            raise ValueError("Justificativa deve ter ao menos 5 caracteres úteis.")
        return limpo


class AvaliacaoItemSaida(BaseModel):
    """Avaliação lançada para um estudante na turma."""

    id_avaliacao: int
    etapa: str
    nota: float
    peso: float
    data_lancamento: str
    observacao: Optional[str] = None


class FrequenciaItemSaida(BaseModel):
    """Registro diário de chamada de um estudante na turma."""

    id_frequencia: int
    data_aula: str
    presente: bool
    quantidade_aulas: int
    justificativa: Optional[str] = None


class AlunoDiarioSaida(BaseModel):
    """Visão consolidada de notas, frequência e alertas de um estudante no diário."""

    id_matricula_turma: int
    aluno_matricula: int
    aluno_nome: str
    situacao: str
    media_final: Optional[float] = None
    percentual_frequencia: float
    total_aulas: int
    total_faltas: int
    alerta_frequencia: AlertaFrequenciaEnum
    avaliacoes: list[AvaliacaoItemSaida]
    frequencias: list[FrequenciaItemSaida]


class TurmaDiarioResumoSaida(BaseModel):
    """Resumo de turma disponível para o diário de classe digital."""

    id_turma: int
    codigo_turma: str
    disciplina_codigo: str
    disciplina_nome: str
    periodo_letivo_id: int
    periodo_codigo: str
    professor_id: Optional[int] = None
    professor_nome: Optional[str] = None
    sala_codigo: Optional[str] = None
    turno: str
    status_turma: str
    total_alunos_ativos: int


class ListaTurmasDiarioSaida(BaseModel):
    """Listagem de turmas acessíveis ao docente ou operador."""

    total: int
    turmas: list[TurmaDiarioResumoSaida]


class DiarioClasseTurmaSaida(BaseModel):
    """Diário de classe digital completo de uma turma."""

    turma: TurmaDiarioResumoSaida
    alunos: list[AlunoDiarioSaida]


class ResultadoNotaAlunoSaida(BaseModel):
    """Resultado individual após lançamento/atualização de nota."""

    aluno_matricula: int
    etapa: str
    nota: float
    peso: float
    media_atualizada: float


class LancamentoNotasSaida(BaseModel):
    """Resposta do lançamento de notas em lote."""

    turma_id: int
    total_lancamentos: int
    resultados: list[ResultadoNotaAlunoSaida]


class ResultadoFrequenciaAlunoSaida(BaseModel):
    """Resultado individual após registro/atualização de chamada diária."""

    aluno_matricula: int
    data_aula: str
    presente: bool
    percentual_frequencia: float
    total_aulas: int
    total_faltas: int
    alerta_frequencia: AlertaFrequenciaEnum


class LancamentoFrequenciaSaida(BaseModel):
    """Resposta do lançamento de chamada diária em lote."""

    turma_id: int
    data_aula: str
    total_chamadas: int
    resultados: list[ResultadoFrequenciaAlunoSaida]


class FechamentoAlunoSaida(BaseModel):
    """Resultado final consolidado de um estudante no fechamento do diário."""

    aluno_matricula: int
    aluno_nome: str
    media_final: float
    percentual_frequencia: float
    situacao_final: SituacaoFinalDiarioEnum


class FechamentoDiarioSaida(BaseModel):
    """Resposta consolidada do fechamento do diário de classe digital."""

    turma_id: int
    codigo_turma: str
    status_turma: str
    total_alunos_consolidados: int
    alunos: list[FechamentoAlunoSaida]


class ReaberturaDiarioSaida(BaseModel):
    """Confirmação de reabertura controlada de diário encerrado."""

    turma_id: int
    codigo_turma: str
    status_anterior: str
    status_atual: str
    justificativa: str


class EventoAuditoriaDiarioSaida(BaseModel):
    """Evento higienizado da trilha de auditoria do diário de classe."""

    id_auditoria: int
    usuario_id: Optional[int] = None
    entidade_afetada: str
    id_registro_afetado: Optional[str] = None
    acao: str
    dados_anteriores: Optional[dict[str, Any]] = None
    dados_novos: Optional[dict[str, Any]] = None
    ip_origem: str
    data_hora: str


class ListaAuditoriaDiarioSaida(BaseModel):
    """Listagem cronológica reversa da trilha de auditoria do módulo."""

    total: int
    eventos: list[EventoAuditoriaDiarioSaida]
