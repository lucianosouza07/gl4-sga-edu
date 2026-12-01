"""Endpoints REST FastAPI para Lançar Notas, Faltas e Diário de Classe Digital (SGA-32)."""

from typing import Optional
from fastapi import APIRouter, Depends, FastAPI, Query, Request

try:
    from .audit_service import extrair_ip_origem
    from .repository import DiarioClasseRepository, get_repository
    from .schemas import (
        DiarioClasseTurmaSaida,
        FechamentoDiarioSaida,
        LancamentoFrequenciaEntrada,
        LancamentoFrequenciaSaida,
        LancamentoNotasEntrada,
        LancamentoNotasSaida,
        ListaAuditoriaDiarioSaida,
        ListaTurmasDiarioSaida,
        ReaberturaDiarioEntrada,
        ReaberturaDiarioSaida,
    )
    from .security import (
        UsuarioDiarioAutenticado,
        require_docente_ou_operador,
        require_secretaria_ou_admin,
    )
    from .service import DiarioClasseService
except ImportError:
    from audit_service import extrair_ip_origem
    from repository import DiarioClasseRepository, get_repository
    from schemas import (
        DiarioClasseTurmaSaida,
        FechamentoDiarioSaida,
        LancamentoFrequenciaEntrada,
        LancamentoFrequenciaSaida,
        LancamentoNotasEntrada,
        LancamentoNotasSaida,
        ListaAuditoriaDiarioSaida,
        ListaTurmasDiarioSaida,
        ReaberturaDiarioEntrada,
        ReaberturaDiarioSaida,
    )
    from security import (
        UsuarioDiarioAutenticado,
        require_docente_ou_operador,
        require_secretaria_ou_admin,
    )
    from service import DiarioClasseService

router = APIRouter(
    prefix="/api/diario",
    tags=["Diário de Classe Digital"],
)


def _obter_service(
    repo: DiarioClasseRepository = Depends(get_repository),
) -> DiarioClasseService:
    return DiarioClasseService(repo)


@router.get("/turmas", response_model=ListaTurmasDiarioSaida)
def listar_turmas_diario(
    periodo_letivo_id: Optional[int] = Query(default=None, gt=0),
    professor_id: Optional[int] = Query(default=None, gt=0),
    ator: UsuarioDiarioAutenticado = Depends(require_docente_ou_operador),
    service: DiarioClasseService = Depends(_obter_service),
) -> ListaTurmasDiarioSaida:
    return service.listar_turmas(
        ator=ator, periodo_letivo_id=periodo_letivo_id, professor_id=professor_id
    )


@router.get("/turmas/{turma_id}", response_model=DiarioClasseTurmaSaida)
def consultar_diario_turma(
    turma_id: int,
    ator: UsuarioDiarioAutenticado = Depends(require_docente_ou_operador),
    service: DiarioClasseService = Depends(_obter_service),
) -> DiarioClasseTurmaSaida:
    return service.consultar_diario_turma(turma_id=turma_id, ator=ator)


@router.post("/turmas/{turma_id}/notas", response_model=LancamentoNotasSaida)
def lancar_notas_turma(
    turma_id: int,
    entrada: LancamentoNotasEntrada,
    request: Request,
    ator: UsuarioDiarioAutenticado = Depends(require_docente_ou_operador),
    service: DiarioClasseService = Depends(_obter_service),
) -> LancamentoNotasSaida:
    return service.lancar_notas(
        turma_id=turma_id,
        entrada=entrada,
        ator=ator,
        ip_origem=extrair_ip_origem(request),
    )


@router.post("/turmas/{turma_id}/frequencias", response_model=LancamentoFrequenciaSaida)
def registrar_frequencias_turma(
    turma_id: int,
    entrada: LancamentoFrequenciaEntrada,
    request: Request,
    ator: UsuarioDiarioAutenticado = Depends(require_docente_ou_operador),
    service: DiarioClasseService = Depends(_obter_service),
) -> LancamentoFrequenciaSaida:
    return service.registrar_frequencias(
        turma_id=turma_id,
        entrada=entrada,
        ator=ator,
        ip_origem=extrair_ip_origem(request),
    )


@router.post("/turmas/{turma_id}/fechar", response_model=FechamentoDiarioSaida)
def fechar_diario_turma(
    turma_id: int,
    request: Request,
    ator: UsuarioDiarioAutenticado = Depends(require_docente_ou_operador),
    service: DiarioClasseService = Depends(_obter_service),
) -> FechamentoDiarioSaida:
    return service.fechar_diario(
        turma_id=turma_id, ator=ator, ip_origem=extrair_ip_origem(request)
    )


@router.post("/turmas/{turma_id}/reabrir", response_model=ReaberturaDiarioSaida)
def reabrir_diario_turma(
    turma_id: int,
    entrada: ReaberturaDiarioEntrada,
    request: Request,
    ator: UsuarioDiarioAutenticado = Depends(require_secretaria_ou_admin),
    service: DiarioClasseService = Depends(_obter_service),
) -> ReaberturaDiarioSaida:
    return service.reabrir_diario(
        turma_id=turma_id,
        entrada=entrada,
        ator=ator,
        ip_origem=extrair_ip_origem(request),
    )


@router.get("/auditoria", response_model=ListaAuditoriaDiarioSaida)
def consultar_auditoria_diario(
    registro_id: Optional[str] = Query(default=None),
    acao: Optional[str] = Query(default=None),
    limite: int = Query(default=100, ge=1, le=500),
    _operador: UsuarioDiarioAutenticado = Depends(require_secretaria_ou_admin),
    service: DiarioClasseService = Depends(_obter_service),
) -> ListaAuditoriaDiarioSaida:
    return service.listar_auditoria(
        registro_id=registro_id, acao=acao, limite=limite
    )


app = FastAPI(
    title="SGA-Edu — Lançar Notas, Faltas e Diário de Classe Digital (SGA-32)",
    version="1.0.0",
)
app.include_router(router)


@app.get("/", tags=["Healthcheck"])
def healthcheck() -> dict[str, str]:
    return {
        "status": "ok",
        "modulo": "modulo_lancar_notas_faltas_e_diario_de_classe_digital",
        "docs": "/docs",
    }
