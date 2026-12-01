from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from .repository import DesempenhoRepository
from .schemas import DesempenhoDisciplina, PERIODO_REGEX, QuadroAcademicoResponse
from .security import UsuarioAutenticado, obter_usuario_atual, verificar_permissao_consulta
from .service import DesempenhoService

router = APIRouter(prefix="/api/v1/academico", tags=["Desempenho e Quadro Acadêmico"])

_default_repository = DesempenhoRepository()


def get_repository() -> DesempenhoRepository:
    return _default_repository


def _validar_parametros(estudante_id: str, periodo_letivo: Optional[str]) -> None:
    if not estudante_id.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="estudante_id não pode ser vazio.",
        )
    if periodo_letivo is not None and not PERIODO_REGEX.match(periodo_letivo):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="periodo_letivo deve seguir o formato YYYY.1 ou YYYY.2.",
        )


@router.get(
    "/estudantes/{estudante_id}/desempenho",
    response_model=List[DesempenhoDisciplina],
)
def consultar_desempenho_estudante(
    estudante_id: str,
    periodo_letivo: Optional[str] = Query(default=None),
    disciplina_id: Optional[str] = Query(default=None),
    usuario: UsuarioAutenticado = Depends(obter_usuario_atual),
    repository: DesempenhoRepository = Depends(get_repository),
) -> List[DesempenhoDisciplina]:
    _validar_parametros(estudante_id, periodo_letivo)
    verificar_permissao_consulta(usuario, estudante_id, repository)
    service = DesempenhoService(repository)
    return service.consultar_desempenho(
        estudante_id=estudante_id,
        periodo_letivo=periodo_letivo,
        disciplina_id=disciplina_id,
    )


@router.get(
    "/estudantes/{estudante_id}/quadro-academico",
    response_model=QuadroAcademicoResponse,
)
def consultar_quadro_academico_estudante(
    estudante_id: str,
    periodo_letivo: Optional[str] = Query(default=None),
    usuario: UsuarioAutenticado = Depends(obter_usuario_atual),
    repository: DesempenhoRepository = Depends(get_repository),
) -> QuadroAcademicoResponse:
    _validar_parametros(estudante_id, periodo_letivo)
    verificar_permissao_consulta(usuario, estudante_id, repository)
    service = DesempenhoService(repository)
    return service.consultar_quadro_academico(
        estudante_id=estudante_id,
        periodo_letivo=periodo_letivo,
    )
