from enum import Enum
import re
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator

PERIODO_REGEX = re.compile(r"^\d{4}\.[12]$")


class SituacaoDisciplina(str, Enum):
    CURSANDO = "CURSANDO"
    APROVADO = "APROVADO"
    REPROVADO = "REPROVADO"


class StatusAprovacao(str, Enum):
    APROVADO = "APROVADO"
    PARCIAL = "PARCIAL"
    REPROVADO = "REPROVADO"
    EM_ANDAMENTO = "EM_ANDAMENTO"


class DesempenhoDisciplina(BaseModel):
    estudante_id: str = Field(..., min_length=1)
    periodo_letivo: str = Field(..., min_length=6, max_length=6)
    disciplina_id: str = Field(..., min_length=1)
    disciplina_nome: str = Field(..., min_length=1)
    carga_horaria: int = Field(..., gt=0)
    notas: List[float] = Field(default_factory=list)
    faltas: int = Field(default=0, ge=0)
    media_final: float = Field(..., ge=0.0, le=10.0)
    frequencia_percentual: float = Field(..., ge=0.0, le=100.0)
    situacao: SituacaoDisciplina
    validado: bool = True

    @field_validator("periodo_letivo")
    @classmethod
    def validar_periodo(cls, v: str) -> str:
        if not PERIODO_REGEX.match(v):
            raise ValueError("periodo_letivo deve seguir o formato YYYY.1 ou YYYY.2")
        return v

    @field_validator("notas")
    @classmethod
    def validar_notas(cls, notas: List[float]) -> List[float]:
        for nota in notas:
            if nota < 0.0 or nota > 10.0:
                raise ValueError("Cada nota deve estar entre 0.0 e 10.0")
        return notas


class QuadroAcademicoPeriodo(BaseModel):
    periodo_letivo: str
    carga_horaria_cursada: int = Field(..., ge=0)
    coeficiente_rendimento: float = Field(..., ge=0.0, le=10.0)
    status_aprovacao: StatusAprovacao
    disciplinas: List[DesempenhoDisciplina] = Field(default_factory=list)


class QuadroAcademicoResponse(BaseModel):
    estudante_id: str
    periodos: List[QuadroAcademicoPeriodo] = Field(default_factory=list)
    coeficiente_rendimento_geral: float = Field(..., ge=0.0, le=10.0)
    carga_horaria_total: int = Field(..., ge=0)
