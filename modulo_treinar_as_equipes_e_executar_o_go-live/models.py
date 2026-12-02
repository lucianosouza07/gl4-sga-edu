"""Modelos de domínio tipados para capacitação, Go-Live e operação assistida."""

from datetime import datetime, timezone
from enum import Enum
from typing import Optional
from uuid import uuid4

from pydantic import BaseModel, Field


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _new_id() -> str:
    return str(uuid4())


class PerfilOperacional(str, Enum):
    DOCENTE = "DOCENTE"
    COORDENACAO = "COORDENACAO"
    SECRETARIA = "SECRETARIA"
    EQUIPE_TECNICA = "EQUIPE_TECNICA"


class StatusCapacitacao(str, Enum):
    PENDENTE = "PENDENTE"
    EM_ANDAMENTO = "EM_ANDAMENTO"
    CONCLUIDO = "CONCLUIDO"


class CategoriaChecklist(str, Enum):
    CARGA_ESTRESSE = "CARGA_ESTRESSE"
    SEGURANCA_PENTEST = "SEGURANCA_PENTEST"
    MIGRACAO_DADOS = "MIGRACAO_DADOS"
    TREINAMENTO = "TREINAMENTO"
    INFRAESTRUTURA = "INFRAESTRUTURA"


class StatusChecklist(str, Enum):
    PENDENTE = "PENDENTE"
    APROVADO = "APROVADO"
    REPROVADO = "REPROVADO"


class StatusGoLive(str, Enum):
    NAO_INICIADO = "NAO_INICIADO"
    AUTORIZADO = "AUTORIZADO"
    EXECUTADO = "EXECUTADO"
    BLOQUEADO = "BLOQUEADO"


class SeveridadeIncidente(str, Enum):
    CRITICA = "CRITICA"
    ALTA = "ALTA"
    MEDIA = "MEDIA"
    BAIXA = "BAIXA"


class StatusIncidente(str, Enum):
    ABERTO = "ABERTO"
    EM_TRATAMENTO = "EM_TRATAMENTO"
    RESOLVIDO = "RESOLVIDO"


class TrilhaTreinamento(BaseModel):
    id: str = Field(default_factory=_new_id)
    titulo: str = Field(min_length=1)
    perfil: PerfilOperacional
    obrigatoria: bool = True
    carga_horaria_minutos: int = Field(gt=0)


class RegistroCapacitacao(BaseModel):
    id: str = Field(default_factory=_new_id)
    trilha_id: str = Field(min_length=1)
    usuario_id: str = Field(min_length=1)
    perfil: PerfilOperacional
    status: StatusCapacitacao = StatusCapacitacao.PENDENTE
    concluido_em: Optional[datetime] = None


class ProntidaoPerfil(BaseModel):
    perfil: PerfilOperacional
    total: int
    concluidos: int
    percentual: float
    apto: bool


class ItemChecklistGoLive(BaseModel):
    id: str = Field(default_factory=_new_id)
    categoria: CategoriaChecklist
    descricao: str = Field(min_length=1)
    obrigatorio: bool = True
    status: StatusChecklist = StatusChecklist.PENDENTE
    evidencia: Optional[str] = None
    validado_por: Optional[str] = None
    validado_em: Optional[datetime] = None


class EventoGoLive(BaseModel):
    id: str = Field(default_factory=_new_id)
    status: StatusGoLive = StatusGoLive.NAO_INICIADO
    responsavel_autorizacao: Optional[str] = None
    comunicado_emitido: bool = False
    executado_em: Optional[datetime] = None


class IncidenteOperacaoAssistida(BaseModel):
    id: str = Field(default_factory=_new_id)
    titulo: str = Field(min_length=1)
    descricao: str = Field(min_length=1)
    severidade: SeveridadeIncidente
    perfil_afetado: PerfilOperacional
    status: StatusIncidente = StatusIncidente.ABERTO
    responsavel: Optional[str] = None
    aberto_em: datetime = Field(default_factory=_utcnow)
    resolvido_em: Optional[datetime] = None


class RelatorioEstabilizacao(BaseModel):
    total_incidentes: int
    resolvidos: int
    pendentes_criticos: int
    estabilizado: bool
    gerado_em: datetime = Field(default_factory=_utcnow)
