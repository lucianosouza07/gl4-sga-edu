"""Schemas Pydantic para o módulo de requerimentos acadêmicos."""

from datetime import datetime
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field


class TipoRequerimento(str, Enum):
    """Tipos suportados de requerimento acadêmico."""

    SEGUNDA_CHAMADA = "SEGUNDA_CHAMADA"
    REVISAO_NOTA = "REVISAO_NOTA"
    ATESTADO = "ATESTADO"
    TRANCAMENTO = "TRANCAMENTO"
    OUTROS = "OUTROS"


class StatusRequerimento(str, Enum):
    """Estados possíveis do ciclo de vida de um requerimento."""

    ABERTO = "ABERTO"
    EM_ANALISE = "EM_ANALISE"
    EM_EXIGENCIA = "EM_EXIGENCIA"
    DEFERIDO = "DEFERIDO"
    INDEFERIDO = "INDEFERIDO"


class AnexoCreate(BaseModel):
    """Dados de entrada para anexo comprobatório."""

    nome_arquivo: str = Field(..., min_length=1, max_length=255)
    content_type: str = Field(..., min_length=3, max_length=100)
    tamanho_bytes: int = Field(..., gt=0)


class AnexoResponse(AnexoCreate):
    """Representação persistida de um anexo."""

    id: str


class TramitacaoResponse(BaseModel):
    """Registro histórico de transição de status ou despacho."""

    id: str
    status_anterior: Optional[StatusRequerimento] = None
    status_novo: StatusRequerimento
    despacho: str
    responsavel_id: str
    responsavel_papel: str
    registrado_em: datetime


class RequerimentoCreate(BaseModel):
    """Payload para abertura de novo requerimento acadêmico."""

    tipo: TipoRequerimento
    justificativa: str = Field(..., min_length=10, max_length=2000)
    anexos: List[AnexoCreate] = Field(default_factory=list)


class DespachoUpdate(BaseModel):
    """Payload para atualização de status e registro de despacho."""

    novo_status: StatusRequerimento
    despacho: str = Field(..., min_length=5, max_length=2000)


class RequerimentoResponse(BaseModel):
    """Representação completa de um requerimento acadêmico."""

    id: str
    protocolo: str
    discente_id: str
    tipo: TipoRequerimento
    justificativa: str
    status: StatusRequerimento
    anexos: List[AnexoResponse]
    tramitacoes: List[TramitacaoResponse]
    criado_em: datetime
    atualizado_em: datetime
