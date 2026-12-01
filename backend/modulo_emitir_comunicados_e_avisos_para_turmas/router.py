from typing import Annotated, List, Optional
from fastapi import APIRouter, Query, status

try:
    from schemas import (
        AuditoriaComunicadoResponse,
        ComunicadoCreate,
        ComunicadoResponse,
        ComunicadoUpdate,
        PerfilUsuario,
        TurmaComunicadoCreate,
        TurmaComunicadoResponse,
        VinculoDiscenteRequest,
        VinculoDiscenteResponse,
    )
    from services import servico_comunicados
except ImportError:
    from .schemas import (
        AuditoriaComunicadoResponse,
        ComunicadoCreate,
        ComunicadoResponse,
        ComunicadoUpdate,
        PerfilUsuario,
        TurmaComunicadoCreate,
        TurmaComunicadoResponse,
        VinculoDiscenteRequest,
        VinculoDiscenteResponse,
    )
    from .services import servico_comunicados

router = APIRouter(prefix="/api/comunicados", tags=["Comunicados e Avisos"])


@router.post(
    "/turmas",
    response_model=TurmaComunicadoResponse,
    status_code=status.HTTP_201_CREATED,
)
def cadastrar_turma_comunicado(dados: TurmaComunicadoCreate):
    return servico_comunicados.cadastrar_turma(dados)


@router.post(
    "/turmas/{turma_id}/vinculos",
    response_model=VinculoDiscenteResponse,
    status_code=status.HTTP_200_OK,
)
def registrar_vinculo_discente(turma_id: str, dados: VinculoDiscenteRequest):
    return servico_comunicados.registrar_vinculo(turma_id, dados)


@router.post(
    "",
    response_model=ComunicadoResponse,
    status_code=status.HTTP_201_CREATED,
)
def publicar_comunicado(dados: ComunicadoCreate):
    return servico_comunicados.publicar_comunicado(dados)


@router.get(
    "",
    response_model=List[ComunicadoResponse],
    status_code=status.HTTP_200_OK,
)
def listar_comunicados(
    usuario_id: Annotated[str, Query()],
    perfil_usuario: Annotated[PerfilUsuario, Query()],
    turma_id: Annotated[Optional[str], Query()] = None,
    busca: Annotated[Optional[str], Query()] = None,
    apenas_ativos: Annotated[bool, Query()] = True,
):
    return servico_comunicados.listar_comunicados(
        usuario_id=usuario_id,
        perfil_usuario=perfil_usuario,
        turma_id=turma_id,
        busca=busca,
        apenas_ativos=apenas_ativos,
    )


@router.get(
    "/recentes",
    response_model=List[ComunicadoResponse],
    status_code=status.HTTP_200_OK,
)
def listar_avisos_recentes(
    usuario_id: Annotated[str, Query()],
    perfil_usuario: Annotated[PerfilUsuario, Query()],
    limite: Annotated[int, Query(ge=1, le=50)] = 5,
):
    return servico_comunicados.listar_avisos_recentes(
        usuario_id=usuario_id,
        perfil_usuario=perfil_usuario,
        limite=limite,
    )


@router.get(
    "/auditoria",
    response_model=List[AuditoriaComunicadoResponse],
    status_code=status.HTTP_200_OK,
)
def listar_auditoria_comunicados(
    usuario_id: Annotated[str, Query()],
    perfil_usuario: Annotated[PerfilUsuario, Query()],
    comunicado_id: Annotated[Optional[str], Query()] = None,
    turma_id: Annotated[Optional[str], Query()] = None,
):
    return servico_comunicados.listar_auditoria(
        usuario_id=usuario_id,
        perfil_usuario=perfil_usuario,
        comunicado_id=comunicado_id,
        turma_id=turma_id,
    )


@router.get(
    "/{comunicado_id}",
    response_model=ComunicadoResponse,
    status_code=status.HTTP_200_OK,
)
def obter_comunicado(
    comunicado_id: str,
    usuario_id: Annotated[str, Query()],
    perfil_usuario: Annotated[PerfilUsuario, Query()],
):
    return servico_comunicados.obter_comunicado(
        comunicado_id,
        usuario_id=usuario_id,
        perfil_usuario=perfil_usuario,
    )


@router.put(
    "/{comunicado_id}",
    response_model=ComunicadoResponse,
    status_code=status.HTTP_200_OK,
)
def editar_comunicado(comunicado_id: str, dados: ComunicadoUpdate):
    return servico_comunicados.editar_comunicado(comunicado_id, dados)


@router.delete(
    "/{comunicado_id}",
    response_model=ComunicadoResponse,
    status_code=status.HTTP_200_OK,
)
def remover_comunicado(
    comunicado_id: str,
    usuario_id: Annotated[str, Query()],
    perfil_usuario: Annotated[PerfilUsuario, Query()],
    motivo: Annotated[Optional[str], Query()] = None,
):
    return servico_comunicados.remover_comunicado(
        comunicado_id,
        usuario_id=usuario_id,
        perfil_usuario=perfil_usuario,
        motivo=motivo,
    )
