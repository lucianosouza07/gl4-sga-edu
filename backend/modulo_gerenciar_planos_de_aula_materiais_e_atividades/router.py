"""Endpoints REST FastAPI para Planos de Aula, Materiais e Atividades (SGA-34)."""

from fastapi import APIRouter, Depends, FastAPI, Query, Request, status

try:
    from .audit_service import extrair_ip_origem
    from .repository import PlanosMateriaisRepository, get_repository
    from .schemas import (
        ListaAuditoriaPlanoSaida,
        ListaMateriaisSaida,
        MaterialAulaEntrada,
        MaterialAulaSaida,
        PlanoEnsinoEntrada,
        PlanoEnsinoSaida,
        RemocaoMaterialSaida,
    )
    from .security import (
        UsuarioPlanoAutenticado,
        require_escrita_turma,
        require_leitura_turma,
        require_secretaria_ou_admin,
    )
    from .service import PlanosMateriaisService
except ImportError:
    from audit_service import extrair_ip_origem
    from repository import PlanosMateriaisRepository, get_repository
    from schemas import (
        ListaAuditoriaPlanoSaida,
        ListaMateriaisSaida,
        MaterialAulaEntrada,
        MaterialAulaSaida,
        PlanoEnsinoEntrada,
        PlanoEnsinoSaida,
        RemocaoMaterialSaida,
    )
    from security import (
        UsuarioPlanoAutenticado,
        require_escrita_turma,
        require_leitura_turma,
        require_secretaria_ou_admin,
    )
    from service import PlanosMateriaisService

router = APIRouter(
    prefix="/api/planos-materiais",
    tags=["Planos de Aula, Materiais e Atividades"],
)


def _obter_service(repo: PlanosMateriaisRepository = Depends(get_repository)) -> PlanosMateriaisService:
    return PlanosMateriaisService(repo)


@router.put("/turmas/{turma_id}/plano", response_model=PlanoEnsinoSaida)
def salvar_plano_ensino(
    turma_id: int,
    entrada: PlanoEnsinoEntrada,
    request: Request,
    ator: UsuarioPlanoAutenticado = Depends(require_escrita_turma),
    service: PlanosMateriaisService = Depends(_obter_service),
) -> PlanoEnsinoSaida:
    return service.salvar_plano(turma_id, entrada, ator, extrair_ip_origem(request))


@router.get("/turmas/{turma_id}/plano", response_model=PlanoEnsinoSaida)
def consultar_plano_ensino(
    turma_id: int,
    ator: UsuarioPlanoAutenticado = Depends(require_leitura_turma),
    service: PlanosMateriaisService = Depends(_obter_service),
) -> PlanoEnsinoSaida:
    return service.consultar_plano(turma_id, ator)


@router.post("/turmas/{turma_id}/materiais", response_model=MaterialAulaSaida, status_code=status.HTTP_201_CREATED)
def publicar_material_aula(
    turma_id: int,
    entrada: MaterialAulaEntrada,
    request: Request,
    ator: UsuarioPlanoAutenticado = Depends(require_escrita_turma),
    service: PlanosMateriaisService = Depends(_obter_service),
) -> MaterialAulaSaida:
    return service.publicar_material(turma_id, entrada, ator, extrair_ip_origem(request))


@router.get("/turmas/{turma_id}/materiais", response_model=ListaMateriaisSaida)
def listar_materiais_aula(
    turma_id: int,
    ator: UsuarioPlanoAutenticado = Depends(require_leitura_turma),
    service: PlanosMateriaisService = Depends(_obter_service),
) -> ListaMateriaisSaida:
    return service.listar_materiais(turma_id, ator)


@router.put("/turmas/{turma_id}/materiais/{material_id}", response_model=MaterialAulaSaida)
def atualizar_material_aula(
    turma_id: int,
    material_id: int,
    entrada: MaterialAulaEntrada,
    request: Request,
    ator: UsuarioPlanoAutenticado = Depends(require_escrita_turma),
    service: PlanosMateriaisService = Depends(_obter_service),
) -> MaterialAulaSaida:
    return service.atualizar_material(turma_id, material_id, entrada, ator, extrair_ip_origem(request))


@router.delete("/turmas/{turma_id}/materiais/{material_id}", response_model=RemocaoMaterialSaida)
def remover_material_aula(
    turma_id: int,
    material_id: int,
    request: Request,
    ator: UsuarioPlanoAutenticado = Depends(require_escrita_turma),
    service: PlanosMateriaisService = Depends(_obter_service),
) -> RemocaoMaterialSaida:
    return service.remover_material(turma_id, material_id, ator, extrair_ip_origem(request))


@router.get("/auditoria", response_model=ListaAuditoriaPlanoSaida)
def consultar_auditoria_planos(
    limite: int = Query(default=100, ge=1, le=500),
    _operador: UsuarioPlanoAutenticado = Depends(require_secretaria_ou_admin),
    service: PlanosMateriaisService = Depends(_obter_service),
) -> ListaAuditoriaPlanoSaida:
    return service.listar_auditoria(limite=limite)


app = FastAPI(title="SGA-Edu — Planos de Aula, Materiais e Atividades (SGA-34)", version="1.0.0")
app.include_router(router)


@app.get("/", tags=["Healthcheck"])
def healthcheck() -> dict[str, str]:
    return {"status": "ok", "modulo": "modulo_gerenciar_planos_de_aula_materiais_e_atividades", "docs": "/docs"}
