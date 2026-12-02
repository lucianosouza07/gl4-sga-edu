"""Schemas Pydantic v2 e enums para Homologação de Rematrícula e Pagamentos (SGA-42)."""

from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator

PERFIL_SECRETARIA = 3
PERFIL_FINANCEIRO = 4
PERFIL_ADMIN = 5

PERFIS_HOMOLOGACAO_AUTORIZADOS: frozenset[int] = frozenset(
    {PERFIL_SECRETARIA, PERFIL_FINANCEIRO, PERFIL_ADMIN}
)

ACOES_AUDITORIA_HOMOLOGACAO: tuple[str, ...] = (
    "HOMOLOGACAO_EXECUTADA",
    "PARECER_HOMOLOGACAO_REGISTRADO",
)


class StatusExecucaoHomologacaoEnum(str, Enum):
    APROVADA = "APROVADA"
    REPROVADA = "REPROVADA"


class DecisaoParecerEnum(str, Enum):
    PENDENTE = "PENDENTE"
    HOMOLOGADO = "HOMOLOGADO"
    REPROVADO = "REPROVADO"


class ExecucaoHomologacaoEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ambiente: str = Field(default="HOMOLOGACAO", min_length=3, max_length=40)
    ciclo_referencia: str = Field(default="2026.2", min_length=3, max_length=20)
    simular_falha_cenario: Optional[str] = Field(default=None, max_length=60)


class ParecerHomologacaoEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decisao: DecisaoParecerEnum
    observacao: str = Field(min_length=5, max_length=500)

    @field_validator("decisao")
    @classmethod
    def validar_decisao_final(cls, valor: DecisaoParecerEnum) -> DecisaoParecerEnum:
        if valor == DecisaoParecerEnum.PENDENTE:
            raise ValueError("Parecer formal deve ser HOMOLOGADO ou REPROVADO.")
        return valor

    @field_validator("observacao")
    @classmethod
    def validar_obs(cls, valor: str) -> str:
        limpo = valor.strip()
        if len(limpo) < 5:
            raise ValueError("Observação deve ter ao menos 5 caracteres úteis.")
        return limpo


class CenarioHomologacaoSaida(BaseModel):
    codigo: str
    titulo: str
    aprovado: bool
    evidencia: str


class ExecucaoHomologacaoSaida(BaseModel):
    id_execucao: int
    protocolo: str
    ambiente: str
    ciclo_referencia: str
    status_execucao: StatusExecucaoHomologacaoEnum
    total_cenarios: int
    cenarios_aprovados: int
    cenarios_reprovados: int
    cenarios: list[CenarioHomologacaoSaida]
    decisao_parecer: DecisaoParecerEnum
    parecer_observacao: Optional[str] = None
    parecer_usuario_id: Optional[int] = None
    parecer_em: Optional[str] = None
    executado_por_usuario_id: int
    executado_em: str


class ListaExecucoesHomologacaoSaida(BaseModel):
    total: int
    execucoes: list[ExecucaoHomologacaoSaida]


class EventoAuditoriaHomologacaoSaida(BaseModel):
    id_auditoria: int
    usuario_id: Optional[int] = None
    entidade_afetada: str
    id_registro_afetado: Optional[str] = None
    acao: str
    dados_anteriores: Optional[dict[str, Any]] = None
    dados_novos: Optional[dict[str, Any]] = None
    ip_origem: str
    data_hora: str


class ListaAuditoriaHomologacaoSaida(BaseModel):
    total: int
    eventos: list[EventoAuditoriaHomologacaoSaida]
