"""Endpoints REST FastAPI para Dashboards Acadêmicos (Notas, Frequências e Quantidade de Alunos)."""

from typing import Optional
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request, status

try:
    from .audit_service import extrair_ip_origem
    from .repository import DashboardsRepository, get_repository
    from .schemas import (
        DashboardAlunosResposta,
        DashboardFrequenciasResposta,
        DashboardNotasResposta,
        DashboardResumoResposta,
        EventoAuditoriaDashboardResposta,
    )
    from .security import (
        UsuarioAutenticado,
        require_secretaria_ou_admin,
        require_usuario_autenticado,
    )
    from .service import DashboardsService, ErroNegocioDashboard
except ImportError:
    from audit_service import extrair_ip_origem
    from repository import DashboardsRepository, get_repository
    from schemas import (
        DashboardAlunosResposta,
        DashboardFrequenciasResposta,
        DashboardNotasResposta,
        DashboardResumoResposta,
        EventoAuditoriaDashboardResposta,
    )
    from security import (
        UsuarioAutenticado,
        require_secretaria_ou_admin,
        require_usuario_autenticado,
    )
    from service import DashboardsService, ErroNegocioDashboard

router = APIRouter(
    prefix="/api/dashboards",
    tags=["Dashboards Acadêmicos"],
)


def get_service(repo: DashboardsRepository = Depends(get_repository)) -> DashboardsService:
    return DashboardsService(repo)


def _executar_servico(chamada):
    try:
        return chamada()
    except ErroNegocioDashboard as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.get(
    "/resumo",
    response_model=DashboardResumoResposta,
    status_code=status.HTTP_200_OK,
)
def obter_resumo_dashboards(
    request: Request,
    periodo_letivo_id: Optional[int] = Query(default=None, gt=0),
    periodo_letivo_codigo: Optional[str] = Query(default=None),
    curso_id: Optional[int] = Query(default=None, gt=0),
    disciplina_id: Optional[int] = Query(default=None, gt=0),
    turma_id: Optional[int] = Query(default=None, gt=0),
    turno: Optional[str] = Query(default=None),
    situacao_academica: Optional[str] = Query(default=None),
    ultimos_periodos: Optional[int] = Query(default=None, ge=1, le=12),
    usuario: UsuarioAutenticado = Depends(require_usuario_autenticado),
    service: DashboardsService = Depends(get_service),
) -> DashboardResumoResposta:
    return _executar_servico(
        lambda: service.obter_resumo_executivo(
            usuario=usuario,
            ip_origem=extrair_ip_origem(request),
            periodo_letivo_id=periodo_letivo_id,
            periodo_letivo_codigo=periodo_letivo_codigo,
            curso_id=curso_id,
            disciplina_id=disciplina_id,
            turma_id=turma_id,
            turno=turno,
            situacao_academica=situacao_academica,
            ultimos_periodos=ultimos_periodos,
        )
    )


@router.get(
    "/notas",
    response_model=DashboardNotasResposta,
    status_code=status.HTTP_200_OK,
)
def obter_dashboard_notas(
    request: Request,
    periodo_letivo_id: Optional[int] = Query(default=None, gt=0),
    periodo_letivo_codigo: Optional[str] = Query(default=None),
    curso_id: Optional[int] = Query(default=None, gt=0),
    disciplina_id: Optional[int] = Query(default=None, gt=0),
    turma_id: Optional[int] = Query(default=None, gt=0),
    turno: Optional[str] = Query(default=None),
    situacao_academica: Optional[str] = Query(default=None),
    ultimos_periodos: Optional[int] = Query(default=None, ge=1, le=12),
    usuario: UsuarioAutenticado = Depends(require_usuario_autenticado),
    service: DashboardsService = Depends(get_service),
) -> DashboardNotasResposta:
    return _executar_servico(
        lambda: service.obter_dashboard_notas(
            usuario=usuario,
            ip_origem=extrair_ip_origem(request),
            periodo_letivo_id=periodo_letivo_id,
            periodo_letivo_codigo=periodo_letivo_codigo,
            curso_id=curso_id,
            disciplina_id=disciplina_id,
            turma_id=turma_id,
            turno=turno,
            situacao_academica=situacao_academica,
            ultimos_periodos=ultimos_periodos,
        )
    )


@router.get(
    "/frequencias",
    response_model=DashboardFrequenciasResposta,
    status_code=status.HTTP_200_OK,
)
def obter_dashboard_frequencias(
    request: Request,
    periodo_letivo_id: Optional[int] = Query(default=None, gt=0),
    periodo_letivo_codigo: Optional[str] = Query(default=None),
    curso_id: Optional[int] = Query(default=None, gt=0),
    disciplina_id: Optional[int] = Query(default=None, gt=0),
    turma_id: Optional[int] = Query(default=None, gt=0),
    turno: Optional[str] = Query(default=None),
    situacao_academica: Optional[str] = Query(default=None),
    ultimos_periodos: Optional[int] = Query(default=None, ge=1, le=12),
    usuario: UsuarioAutenticado = Depends(require_usuario_autenticado),
    service: DashboardsService = Depends(get_service),
) -> DashboardFrequenciasResposta:
    return _executar_servico(
        lambda: service.obter_dashboard_frequencias(
            usuario=usuario,
            ip_origem=extrair_ip_origem(request),
            periodo_letivo_id=periodo_letivo_id,
            periodo_letivo_codigo=periodo_letivo_codigo,
            curso_id=curso_id,
            disciplina_id=disciplina_id,
            turma_id=turma_id,
            turno=turno,
            situacao_academica=situacao_academica,
            ultimos_periodos=ultimos_periodos,
        )
    )


@router.get(
    "/alunos",
    response_model=DashboardAlunosResposta,
    status_code=status.HTTP_200_OK,
)
def obter_dashboard_alunos(
    request: Request,
    periodo_letivo_id: Optional[int] = Query(default=None, gt=0),
    periodo_letivo_codigo: Optional[str] = Query(default=None),
    curso_id: Optional[int] = Query(default=None, gt=0),
    disciplina_id: Optional[int] = Query(default=None, gt=0),
    turma_id: Optional[int] = Query(default=None, gt=0),
    turno: Optional[str] = Query(default=None),
    situacao_academica: Optional[str] = Query(default=None),
    ultimos_periodos: Optional[int] = Query(default=None, ge=1, le=12),
    usuario: UsuarioAutenticado = Depends(require_usuario_autenticado),
    service: DashboardsService = Depends(get_service),
) -> DashboardAlunosResposta:
    return _executar_servico(
        lambda: service.obter_dashboard_alunos(
            usuario=usuario,
            ip_origem=extrair_ip_origem(request),
            periodo_letivo_id=periodo_letivo_id,
            periodo_letivo_codigo=periodo_letivo_codigo,
            curso_id=curso_id,
            disciplina_id=disciplina_id,
            turma_id=turma_id,
            turno=turno,
            situacao_academica=situacao_academica,
            ultimos_periodos=ultimos_periodos,
        )
    )


@router.get(
    "/auditoria",
    response_model=list[EventoAuditoriaDashboardResposta],
    status_code=status.HTTP_200_OK,
    tags=["Auditoria de Dashboards"],
)
def listar_auditoria_dashboards(
    acao: Optional[str] = Query(default=None),
    limite: int = Query(default=50, ge=1, le=200),
    _operador: UsuarioAutenticado = Depends(require_secretaria_ou_admin),
    service: DashboardsService = Depends(get_service),
) -> list[EventoAuditoriaDashboardResposta]:
    return _executar_servico(lambda: service.listar_auditoria(acao=acao, limite=limite))


app = FastAPI(
    title="SGA-Edu | Dashboards Acadêmicos (Notas, Frequências e Quantidade de Alunos)",
    version="1.0.0",
)
app.include_router(router)
