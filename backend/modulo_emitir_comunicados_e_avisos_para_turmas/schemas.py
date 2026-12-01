from datetime import datetime
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator, model_validator


def _exigir_texto_nao_vazio(valor: str, campo: str, tamanho_minimo: int = 1) -> str:
    """Normaliza espaços nas extremidades e exige conteúdo mínimo após trim."""
    limpo = valor.strip()
    if len(limpo) < tamanho_minimo:
        raise ValueError(
            f"O campo '{campo}' deve conter ao menos {tamanho_minimo} caracteres válidos."
        )
    return limpo


class PerfilUsuario(str, Enum):
    DOCENTE = "DOCENTE"
    SECRETARIA = "SECRETARIA"
    COORDENACAO = "COORDENACAO"
    ADMIN = "ADMIN"
    ALUNO = "ALUNO"


class StatusTurma(str, Enum):
    ATIVA = "ATIVA"
    ENCERRADA = "ENCERRADA"
    CANCELADA = "CANCELADA"


class StatusVinculoDiscente(str, Enum):
    ATIVO = "ATIVO"
    TRANCADO = "TRANCADO"
    TRANSFERIDO = "TRANSFERIDO"
    CANCELADO = "CANCELADO"


class StatusComunicado(str, Enum):
    ATIVO = "ATIVO"
    REMOVIDO = "REMOVIDO"


class AcaoAuditoriaComunicado(str, Enum):
    PUBLICACAO = "PUBLICACAO"
    EDICAO = "EDICAO"
    REMOCAO = "REMOCAO"


class TurmaComunicadoCreate(BaseModel):
    turma_id: str = Field(..., min_length=2, max_length=60)
    codigo_turma: str = Field(..., min_length=1, max_length=30)
    disciplina_codigo: str = Field(..., min_length=2, max_length=30)
    disciplina_nome: str = Field(..., min_length=2, max_length=150)
    periodo_letivo: str = Field(..., min_length=4, max_length=15)
    docente_id: str = Field(..., min_length=2, max_length=60)
    status: StatusTurma = StatusTurma.ATIVA

    @field_validator(
        "turma_id",
        "disciplina_codigo",
        "disciplina_nome",
        "periodo_letivo",
        "docente_id",
    )
    @classmethod
    def validar_campos_texto(cls, v: str, info) -> str:
        return _exigir_texto_nao_vazio(v, info.field_name, 2)

    @field_validator("codigo_turma")
    @classmethod
    def validar_codigo_turma(cls, v: str) -> str:
        return _exigir_texto_nao_vazio(v, "codigo_turma", 1)


class TurmaComunicadoResponse(TurmaComunicadoCreate):
    pass


class VinculoDiscenteRequest(BaseModel):
    discente_id: str = Field(..., min_length=2, max_length=60)
    status: StatusVinculoDiscente = StatusVinculoDiscente.ATIVO

    @field_validator("discente_id")
    @classmethod
    def validar_discente_id(cls, v: str) -> str:
        return _exigir_texto_nao_vazio(v, "discente_id", 2)


class VinculoDiscenteResponse(VinculoDiscenteRequest):
    turma_id: str


class ComunicadoCreate(BaseModel):
    usuario_id: str = Field(..., min_length=2, max_length=60)
    perfil_usuario: PerfilUsuario
    titulo: str = Field(..., min_length=3, max_length=150)
    conteudo: str = Field(..., min_length=5, max_length=4000)
    turma_ids: List[str] = Field(..., min_length=1)

    @field_validator("usuario_id")
    @classmethod
    def validar_usuario_id(cls, v: str) -> str:
        return _exigir_texto_nao_vazio(v, "usuario_id", 2)

    @field_validator("titulo")
    @classmethod
    def validar_titulo(cls, v: str) -> str:
        return _exigir_texto_nao_vazio(v, "titulo", 3)

    @field_validator("conteudo")
    @classmethod
    def validar_conteudo(cls, v: str) -> str:
        return _exigir_texto_nao_vazio(v, "conteudo", 5)

    @field_validator("turma_ids")
    @classmethod
    def validar_turma_ids(cls, v: List[str]) -> List[str]:
        vistos = set()
        deduplicadas: List[str] = []
        for item in v:
            limpo = _exigir_texto_nao_vazio(item, "turma_ids", 2)
            if limpo not in vistos:
                vistos.add(limpo)
                deduplicadas.append(limpo)
        if not deduplicadas:
            raise ValueError("Deve informar ao menos uma turma destinatária válida.")
        return deduplicadas


class ComunicadoUpdate(BaseModel):
    usuario_id: str = Field(..., min_length=2, max_length=60)
    perfil_usuario: PerfilUsuario
    titulo: Optional[str] = Field(default=None, min_length=3, max_length=150)
    conteudo: Optional[str] = Field(default=None, min_length=5, max_length=4000)
    motivo: Optional[str] = Field(default=None, max_length=300)

    @field_validator("usuario_id")
    @classmethod
    def validar_usuario_id(cls, v: str) -> str:
        return _exigir_texto_nao_vazio(v, "usuario_id", 2)

    @field_validator("titulo")
    @classmethod
    def validar_titulo(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return _exigir_texto_nao_vazio(v, "titulo", 3)

    @field_validator("conteudo")
    @classmethod
    def validar_conteudo(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return _exigir_texto_nao_vazio(v, "conteudo", 5)

    @field_validator("motivo")
    @classmethod
    def validar_motivo(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        limpo = v.strip()
        return limpo if limpo else None

    @model_validator(mode="after")
    def exigir_ao_menos_um_campo(self) -> "ComunicadoUpdate":
        if self.titulo is None and self.conteudo is None:
            raise ValueError("Informe ao menos 'titulo' ou 'conteudo' para atualização.")
        return self


class ComunicadoResponse(BaseModel):
    id: str
    titulo: str
    conteudo: str
    turma_ids: List[str]
    emissor_id: str
    perfil_emissor: PerfilUsuario
    status: StatusComunicado
    publicado_em: datetime
    atualizado_em: Optional[datetime] = None
    atualizado_por: Optional[str] = None
    removido_em: Optional[datetime] = None
    removido_por: Optional[str] = None


class AuditoriaComunicadoResponse(BaseModel):
    id: str
    comunicado_id: str
    acao: AcaoAuditoriaComunicado
    usuario_id: str
    perfil_usuario: PerfilUsuario
    data_hora: datetime
    turma_ids: List[str]
    titulo_anterior: Optional[str] = None
    titulo_novo: Optional[str] = None
    conteudo_anterior: Optional[str] = None
    conteudo_novo: Optional[str] = None
    motivo: Optional[str] = None
