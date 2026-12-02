"""Schemas Pydantic para o módulo de migração de dados legados."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class LegacyDocenteInput(BaseModel):
    """Registro legado de docente antes do saneamento."""

    cpf: str = Field(..., min_length=1)
    nome: str = Field(..., min_length=1)
    email: str = Field(..., min_length=1)
    titulacao: str = Field(default="GRADUADO")


class LegacyMatrizInput(BaseModel):
    """Registro legado de matriz curricular e disciplina."""

    codigo_matriz: str = Field(..., min_length=1)
    curso: str = Field(..., min_length=1)
    disciplina_codigo: str = Field(..., min_length=1)
    carga_horaria: int = Field(..., gt=0)


class LegacyHistoricoInput(BaseModel):
    """Registro legado de histórico escolar de aluno."""

    matricula_aluno: str = Field(..., min_length=1)
    codigo_matriz: str = Field(..., min_length=1)
    codigo_disciplina: str = Field(..., min_length=1)
    periodo_letivo: str = Field(..., min_length=1)
    nota_final: float = Field(..., ge=0.0, le=10.0)
    situacao: Literal["APROVADO", "REPROVADO", "TRANCADO"]


class MigrationBatchRequest(BaseModel):
    """Payload de entrada para execução de migração em lote."""

    docentes: list[LegacyDocenteInput] = Field(default_factory=list)
    matrizes: list[LegacyMatrizInput] = Field(default_factory=list)
    historicos: list[LegacyHistoricoInput] = Field(default_factory=list)


class MigrationIssue(BaseModel):
    """Inconsistência ou rejeição registrada durante a migração."""

    domain: Literal["docente", "matriz", "historico"]
    source_id: str
    reason: str


class BatchTotals(BaseModel):
    """Contadores consolidados de um lote de migração."""

    processed: int = 0
    migrated: int = 0
    ignored_duplicates: int = 0
    rejected: int = 0


class MigrationBatch(BaseModel):
    """Resultado completo de uma execução de migração em lote."""

    batch_id: str
    executed_by: str
    started_at: datetime
    finished_at: datetime
    status: Literal["COMPLETED", "COMPLETED_WITH_ISSUES", "EMPTY"]
    totals: BatchTotals
    issues: list[MigrationIssue] = Field(default_factory=list)


class ConferenciaResponse(BaseModel):
    """Resumo quantitativo para conferência pós-migração."""

    docentes_migrados: int
    matrizes_migradas: int
    historicos_migrados: int
    total_lotes_executados: int
