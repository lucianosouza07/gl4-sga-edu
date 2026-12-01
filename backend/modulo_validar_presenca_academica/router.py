from typing import List, Optional
from fastapi import APIRouter, Query, status

try:
    from schemas import (
        AuditoriaPresencaResponse,
        AulaMinistradaCreate,
        AulaMinistradaResponse,
        ConsolidadoFrequenciaResponse,
        PerfilUsuario,
        RegistroPresencaResponse,
        RetificacaoPresencaRequest,
        TurmaFrequenciaCreate,
        TurmaFrequenciaResponse,
        ValidacaoPresencaLoteRequest,
        ValidacaoPresencaLoteResponse,
        VinculoDiscenteRequest,
        VinculoDiscenteResponse,
    )
    from services import servico_presenca
except ImportError:
    from .schemas import (
        AuditoriaPresencaResponse,
        AulaMinistradaCreate,
        AulaMinistradaResponse,
        ConsolidadoFrequenciaResponse,
        PerfilUsuario,
        RegistroPresencaResponse,
        RetificacaoPresencaRequest,
        TurmaFrequenciaCreate,
        TurmaFrequenciaResponse,
        ValidacaoPresencaLoteRequest,
        ValidacaoPresencaLoteResponse,
        VinculoDiscenteRequest,
        VinculoDiscenteResponse,
    )
    from .services import servico_presenca

router = APIRouter(prefix="/api/presencas", tags=["Presença Acadêmica"])


@router.post(
    "/turmas",
    response_model=TurmaFrequenciaResponse,
    status_code=status.HTTP_201_CREATED,
)
def cadastrar_turma_frequencia(dados: TurmaFrequenciaCreate):
    return servico_presenca.cadastrar_turma(dados)


@router.post(
    "/turmas/{turma_id}/vinculos",
    response_model=VinculoDiscenteResponse,
    status_code=status.HTTP_200_OK,
)
def registrar_vinculo_discente(turma_id: str, dados: VinculoDiscenteRequest):
    return servico_presenca.registrar_vinculo(turma_id, dados)


@router.post(
    "/aulas",
    response_model=AulaMinistradaResponse,
    status_code=status.HTTP_201_CREATED,
)
def registrar_aula_ministrada(dados: AulaMinistradaCreate):
    return servico_presenca.registrar_aula(dados)


@router.post(
    "/aulas/{aula_id}/validar",
    response_model=ValidacaoPresencaLoteResponse,
    status_code=status.HTTP_201_CREATED,
)
def validar_presencas_aula(aula_id: str, req: ValidacaoPresencaLoteRequest):
    return servico_presenca.validar_presencas_aula(aula_id, req)


@router.get(
    "/aulas/{aula_id}/registros",
    response_model=List[RegistroPresencaResponse],
    status_code=status.HTTP_200_OK,
)
def listar_registros_aula(
    aula_id: str,
    usuario_id: str = Query(...),
    perfil_usuario: PerfilUsuario = Query(...),
):
    return servico_presenca.listar_registros_aula(aula_id, usuario_id, perfil_usuario)


@router.put(
    "/registros/{registro_id}",
    response_model=RegistroPresencaResponse,
    status_code=status.HTTP_200_OK,
)
def retificar_registro_presenca(registro_id: str, req: RetificacaoPresencaRequest):
    return servico_presenca.retificar_registro(registro_id, req)


@router.get(
    "/turmas/{turma_id}/consolidado",
    response_model=List[ConsolidadoFrequenciaResponse],
    status_code=status.HTTP_200_OK,
)
def consultar_consolidado_turma(
    turma_id: str,
    usuario_id: str = Query(...),
    perfil_usuario: PerfilUsuario = Query(...),
):
    return servico_presenca.consultar_consolidado_turma(turma_id, usuario_id, perfil_usuario)


@router.get(
    "/discentes/{discente_id}/turmas/{turma_id}",
    response_model=ConsolidadoFrequenciaResponse,
    status_code=status.HTTP_200_OK,
)
def consultar_frequencia_discente(
    discente_id: str,
    turma_id: str,
    usuario_id: str = Query(...),
    perfil_usuario: PerfilUsuario = Query(...),
):
    return servico_presenca.consultar_frequencia_discente(
        discente_id,
        turma_id,
        usuario_id,
        perfil_usuario,
    )


@router.get(
    "/auditoria",
    response_model=List[AuditoriaPresencaResponse],
    status_code=status.HTTP_200_OK,
)
def listar_auditoria_presenca(
    usuario_id: str = Query(...),
    perfil_usuario: PerfilUsuario = Query(...),
    turma_id: Optional[str] = Query(default=None),
    discente_id: Optional[str] = Query(default=None),
):
    return servico_presenca.listar_auditoria(
        usuario_id=usuario_id,
        perfil_usuario=perfil_usuario,
        turma_id=turma_id,
        discente_id=discente_id,
    )
