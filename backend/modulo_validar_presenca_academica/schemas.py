from datetime import date, datetime
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator


def _exigir_texto_nao_vazio(valor: str, campo: str, tamanho_minimo: int = 1) -> str:
    """Normaliza espaços nas extremidades e garante conteúdo mínimo após trim."""
    limpo = valor.strip()
    if len(limpo) < tamanho_minimo:
        raise ValueError(f"O campo '{campo}' deve conter ao menos {tamanho_minimo} caracteres válidos.")
    return limpo


class StatusPresenca(str, Enum):
    PRESENTE = "PRESENTE"
    FALTA = "FALTA"


class CanalValidacao(str, Enum):
    WEB = "WEB"
    APP = "APP"


class PerfilUsuario(str, Enum):
    DOCENTE = "DOCENTE"
    SECRETARIA = "SECRETARIA"
    ADMIN = "ADMIN"
    ALUNO = "ALUNO"


class StatusVinculoTurma(str, Enum):
    ATIVO = "ATIVO"
    TRANCADO = "TRANCADO"
    TRANSFERIDO = "TRANSFERIDO"
    CANCELADO = "CANCELADO"


class SituacaoFrequencia(str, Enum):
    REGULAR = "REGULAR"
    REPROVADO_POR_INFREQUENCIA_ALERTA = "REPROVADO_POR_INFREQUENCIA_ALERTA"


class AcaoAuditoriaPresenca(str, Enum):
    VALIDACAO_INICIAL = "VALIDACAO_INICIAL"
    RETIFICACAO = "RETIFICACAO"


class TurmaFrequenciaCreate(BaseModel):
    turma_id: str = Field(..., min_length=2, max_length=60)
    disciplina_codigo: str = Field(..., min_length=2, max_length=30)
    disciplina_nome: str = Field(..., min_length=2, max_length=150)
    periodo_letivo: str = Field(..., min_length=4, max_length=15)
    docente_id: str = Field(..., min_length=2, max_length=60)
    total_aulas_previstas: int = Field(..., ge=0)

    @field_validator("turma_id", "disciplina_codigo", "disciplina_nome", "periodo_letivo", "docente_id")
    @classmethod
    def validar_campos_texto(cls, v: str, info) -> str:
        return _exigir_texto_nao_vazio(v, info.field_name, 2)


class TurmaFrequenciaResponse(TurmaFrequenciaCreate):
    pass


class VinculoDiscenteRequest(BaseModel):
    discente_id: str = Field(..., min_length=2, max_length=60)
    matricula: str = Field(..., min_length=2, max_length=30)
    nome_discente: str = Field(..., min_length=2, max_length=150)
    status: StatusVinculoTurma = StatusVinculoTurma.ATIVO
    data_encerramento: Optional[date] = None

    @field_validator("discente_id", "matricula", "nome_discente")
    @classmethod
    def validar_campos_texto(cls, v: str, info) -> str:
        return _exigir_texto_nao_vazio(v, info.field_name, 2)


class VinculoDiscenteResponse(VinculoDiscenteRequest):
    turma_id: str


class AulaMinistradaCreate(BaseModel):
    turma_id: str = Field(..., min_length=2, max_length=60)
    data_aula: date
    quantidade_aulas: int = Field(..., ge=1)
    usuario_id: str = Field(..., min_length=2, max_length=60)
    perfil_usuario: PerfilUsuario
    conteudo_resumo: Optional[str] = Field(default=None, max_length=500)

    @field_validator("turma_id", "usuario_id")
    @classmethod
    def validar_identificadores(cls, v: str, info) -> str:
        return _exigir_texto_nao_vazio(v, info.field_name, 2)


class AulaMinistradaResponse(BaseModel):
    id: str
    turma_id: str
    data_aula: date
    quantidade_aulas: int
    docente_id: str
    conteudo_resumo: Optional[str] = None


class ItemPresencaRequest(BaseModel):
    discente_id: str = Field(..., min_length=2, max_length=60)
    status: StatusPresenca

    @field_validator("discente_id")
    @classmethod
    def validar_discente_id(cls, v: str) -> str:
        return _exigir_texto_nao_vazio(v, "discente_id", 2)


class ValidacaoPresencaLoteRequest(BaseModel):
    usuario_id: str = Field(..., min_length=2, max_length=60)
    perfil_usuario: PerfilUsuario
    canal: CanalValidacao
    registros: List[ItemPresencaRequest] = Field(..., min_length=1)

    @field_validator("usuario_id")
    @classmethod
    def validar_usuario_id(cls, v: str) -> str:
        return _exigir_texto_nao_vazio(v, "usuario_id", 2)


class RegistroPresencaResponse(BaseModel):
    id: str
    aula_id: str
    turma_id: str
    discente_id: str
    status: StatusPresenca
    canal: CanalValidacao
    validado_por: str
    perfil_operador: PerfilUsuario
    data_hora_validacao: datetime
    justificativa_retificacao: Optional[str] = None
    atualizado_em: Optional[datetime] = None


class ConsolidadoFrequenciaResponse(BaseModel):
    turma_id: str
    discente_id: str
    matricula: str
    nome_discente: str
    status_vinculo: StatusVinculoTurma
    total_aulas_previstas: int
    total_aulas_registradas: int
    total_presencas: int
    total_faltas: int
    percentual_frequencia: float
    percentual_faltas: float
    alerta_limite_25: bool
    situacao: SituacaoFrequencia


class ValidacaoPresencaLoteResponse(BaseModel):
    aula_id: str
    turma_id: str
    registros_validados: List[RegistroPresencaResponse]
    consolidado_atualizado: List[ConsolidadoFrequenciaResponse]


class RetificacaoPresencaRequest(BaseModel):
    usuario_id: str = Field(..., min_length=2, max_length=60)
    perfil_usuario: PerfilUsuario
    canal: CanalValidacao
    novo_status: StatusPresenca
    justificativa: str = Field(..., min_length=5, max_length=500)

    @field_validator("usuario_id")
    @classmethod
    def validar_usuario(cls, v: str) -> str:
        return _exigir_texto_nao_vazio(v, "usuario_id", 2)

    @field_validator("justificativa")
    @classmethod
    def validar_justificativa(cls, v: str) -> str:
        return _exigir_texto_nao_vazio(v, "justificativa", 5)


class AuditoriaPresencaResponse(BaseModel):
    id: str
    registro_presenca_id: str
    turma_id: str
    aula_id: str
    discente_id: str
    acao: AcaoAuditoriaPresenca
    usuario_id: str
    perfil_usuario: PerfilUsuario
    canal: CanalValidacao
    data_hora: datetime
    status_anterior: Optional[StatusPresenca] = None
    status_novo: StatusPresenca
    justificativa: Optional[str] = None
