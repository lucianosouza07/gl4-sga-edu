"""Schemas Pydantic v2 e enums para Planos de Aula, Materiais e Atividades (SGA-34)."""

from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator

PERFIL_ALUNO = 1
PERFIL_PROFESSOR = 2
PERFIL_SECRETARIA = 3
PERFIL_FINANCEIRO = 4
PERFIL_ADMIN = 5

PERFIS_LEITURA_AUTORIZADOS: frozenset[int] = frozenset(
    {PERFIL_ALUNO, PERFIL_PROFESSOR, PERFIL_SECRETARIA, PERFIL_ADMIN}
)
PERFIS_ESCRITA_AUTORIZADOS: frozenset[int] = frozenset(
    {PERFIL_PROFESSOR, PERFIL_SECRETARIA, PERFIL_ADMIN}
)
PERFIS_OPERADORES_AUTORIZADOS: frozenset[int] = frozenset(
    {PERFIL_SECRETARIA, PERFIL_ADMIN}
)

ACOES_AUDITORIA_PLANOS: tuple[str, ...] = (
    "PLANO_ENSINO_SALVO",
    "MATERIAL_PUBLICADO",
    "MATERIAL_ATUALIZADO",
    "MATERIAL_REMOVIDO",
)


class StatusPlanoEnsinoEnum(str, Enum):
    RASCUNHO = "RASCUNHO"
    PUBLICADO = "PUBLICADO"
    APROVADO = "APROVADO"


class PlanoEnsinoEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    objetivos: str = Field(min_length=5, max_length=4000)
    metodologia: str = Field(min_length=5, max_length=4000)
    criterios_avaliacao: str = Field(min_length=5, max_length=4000)
    bibliografia: str = Field(min_length=5, max_length=4000)
    status_aprovacao: StatusPlanoEnsinoEnum = StatusPlanoEnsinoEnum.PUBLICADO

    @field_validator("objetivos", "metodologia", "criterios_avaliacao", "bibliografia")
    @classmethod
    def validar_texto_nao_vazio(cls, valor: str) -> str:
        limpo = valor.strip()
        if len(limpo) < 5:
            raise ValueError("Campo pedagógico deve conter ao menos 5 caracteres úteis.")
        return limpo


class PlanoEnsinoSaida(BaseModel):
    id_plano: int
    turma_id: int
    objetivos: str
    metodologia: str
    criterios_avaliacao: str
    bibliografia: str
    status_aprovacao: StatusPlanoEnsinoEnum
    atualizado_em: str


class MaterialAulaEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    titulo: str = Field(min_length=3, max_length=120)
    descricao: Optional[str] = Field(default=None, max_length=255)
    url_recurso: str = Field(min_length=5, max_length=255)

    @field_validator("titulo", "url_recurso")
    @classmethod
    def validar_obrigatorio(cls, valor: str) -> str:
        limpo = valor.strip()
        if not limpo:
            raise ValueError("Campo obrigatório não pode ser vazio.")
        return limpo

    @field_validator("descricao")
    @classmethod
    def normalizar_desc(cls, valor: Optional[str]) -> Optional[str]:
        if valor is None:
            return None
        limpo = valor.strip()
        return limpo if limpo else None


class MaterialAulaSaida(BaseModel):
    id_material: int
    turma_id: int
    titulo: str
    descricao: Optional[str] = None
    url_recurso: str
    data_publicacao: str


class ListaMateriaisSaida(BaseModel):
    turma_id: int
    total: int
    materiais: list[MaterialAulaSaida]


class RemocaoMaterialSaida(BaseModel):
    id_material: int
    turma_id: int
    removido: bool


class EventoAuditoriaPlanoSaida(BaseModel):
    id_auditoria: int
    usuario_id: Optional[int] = None
    entidade_afetada: str
    id_registro_afetado: Optional[str] = None
    acao: str
    dados_anteriores: Optional[dict[str, Any]] = None
    dados_novos: Optional[dict[str, Any]] = None
    ip_origem: str
    data_hora: str


class ListaAuditoriaPlanoSaida(BaseModel):
    total: int
    eventos: list[EventoAuditoriaPlanoSaida]
