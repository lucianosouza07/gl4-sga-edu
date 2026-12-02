"""Schemas Pydantic para conciliação bancária e cobrança automatizada."""

from datetime import date, datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class StatusTitulo(str, Enum):
    EM_ABERTO = "EM_ABERTO"
    PAGO = "PAGO"
    VENCIDO = "VENCIDO"
    CONCILIADO = "CONCILIADO"
    COM_DIVERGENCIA = "COM_DIVERGENCIA"


class OrigemLiquidacao(str, Enum):
    WEBHOOK = "WEBHOOK"
    RETORNO_BANCARIO = "RETORNO_BANCARIO"


class CanalNotificacao(str, Enum):
    EMAIL = "EMAIL"
    SMS = "SMS"


class TipoNotificacao(str, Enum):
    LEMBRETE_VENCIMENTO = "LEMBRETE_VENCIMENTO"
    AVISO_ATRASO = "AVISO_ATRASO"


class TituloCobranca(BaseModel):
    id: str
    transaction_id: str
    aluno_id: str
    valor_esperado: float = Field(..., gt=0)
    data_vencimento: date
    status: StatusTitulo = StatusTitulo.EM_ABERTO
    data_liquidacao: Optional[datetime] = None
    valor_pago: Optional[float] = None


class EventoLiquidacaoRequest(BaseModel):
    event_id: str = Field(..., min_length=1)
    transaction_id: str = Field(..., min_length=1)
    valor_pago: float = Field(..., gt=0)
    data_liquidacao: datetime
    origem: OrigemLiquidacao = OrigemLiquidacao.WEBHOOK


class ResultadoConciliacaoItem(BaseModel):
    event_id: str
    transaction_id: str
    resultado: str  # "conciliado" | "divergente" | "ignorado_duplicado"
    titulo_id: Optional[str] = None
    motivo_divergencia: Optional[str] = None


class RetornoLoteRequest(BaseModel):
    itens: List[EventoLiquidacaoRequest] = Field(..., min_length=1)


class RetornoLoteResponse(BaseModel):
    total_processados: int
    conciliados: int
    divergentes: int
    duplicados_ignorados: int
    resultados: List[ResultadoConciliacaoItem]


class DivergenciaConciliacao(BaseModel):
    id: str
    transaction_id: str
    titulo_id: Optional[str] = None
    motivo: str
    valor_esperado: Optional[float] = None
    valor_recebido: float
    criado_em: datetime


class ExecutarReguaRequest(BaseModel):
    data_referencia: date
    dias_lembrete_vencimento: int = Field(default=3, ge=0)
    canal_padrao: CanalNotificacao = CanalNotificacao.EMAIL
    simular_falha_notificacao: bool = False


class NotificacaoCobranca(BaseModel):
    id: str
    titulo_id: str
    aluno_id: str
    canal: CanalNotificacao
    tipo: TipoNotificacao
    status_envio: str  # "ENVIADO" | "FALHA"
    enviado_em: datetime


class ExecutarReguaResponse(BaseModel):
    total_notificacoes: int
    enviadas: int
    falhas: int
    notificacoes: List[NotificacaoCobranca]


class RelatorioConciliacaoResponse(BaseModel):
    total_titulos: int
    conciliados: int
    em_aberto: int
    vencidos: int
    com_divergencia: int
    total_divergencias_registradas: int
    valor_total_conciliado: float
    valor_total_inadimplente: float


class ElegibilidadeRematriculaResponse(BaseModel):
    aluno_id: str
    regularizado: bool
    titulos_pendentes: int


class AuditoriaRegistro(BaseModel):
    id: str
    acao: str
    ator: str
    referencia_id: str
    detalhes: Dict[str, Any]
    timestamp: datetime
