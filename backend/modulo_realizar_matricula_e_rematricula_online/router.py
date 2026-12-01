"""Endpoints REST FastAPI para Realizar Matrícula e Rematrícula Online (SGA-28)."""

from typing import Optional
from fastapi import APIRouter, Body, Depends, FastAPI, Query, Request, status

try:
    from .audit_service import extrair_ip_origem
    from .repository import MatriculaOnlineRepository, get_repository
    from .schemas import (
        CancelamentoMatriculaEntrada,
        CancelamentoMatriculaSaida,
        ComprovanteMatriculaSaida,
        ConfirmacaoMatriculaEntrada,
        ConfirmacaoMatriculaSaida,
        EmissaoComprovanteEntrada,
        GradeMatriculadaSaida,
        ListaAuditoriaMatriculaSaida,
        ListaComprovantesSaida,
        OfertaMatriculaSaida,
        SolicitacaoMatriculaEntrada,
        TipoOperacaoMatriculaEnum,
        ValidacaoMatriculaSaida,
        ValidacaoPublicaComprovanteSaida,
    )
    from .security import (
        UsuarioAutenticado,
        require_aluno_ou_operador,
        require_secretaria_ou_admin,
        resolver_matricula_autorizada,
    )
    from .service import MatriculaOnlineService
except ImportError:
    from audit_service import extrair_ip_origem
    from repository import MatriculaOnlineRepository, get_repository
    from schemas import (
        CancelamentoMatriculaEntrada,
        CancelamentoMatriculaSaida,
        ComprovanteMatriculaSaida,
        ConfirmacaoMatriculaEntrada,
        ConfirmacaoMatriculaSaida,
        EmissaoComprovanteEntrada,
        GradeMatriculadaSaida,
        ListaAuditoriaMatriculaSaida,
        ListaComprovantesSaida,
        OfertaMatriculaSaida,
        SolicitacaoMatriculaEntrada,
        TipoOperacaoMatriculaEnum,
        ValidacaoMatriculaSaida,
        ValidacaoPublicaComprovanteSaida,
    )
    from security import (
        UsuarioAutenticado,
        require_aluno_ou_operador,
        require_secretaria_ou_admin,
        resolver_matricula_autorizada,
    )
    from service import MatriculaOnlineService

router = APIRouter(
    prefix="/api/matriculas",
    tags=["Matrícula e Rematrícula Online"],
)


def _obter_service(
    repo: MatriculaOnlineRepository = Depends(get_repository),
) -> MatriculaOnlineService:
    return MatriculaOnlineService(repo)


@router.get("/oferta", response_model=OfertaMatriculaSaida)
def consultar_oferta_turmas(
    periodo_letivo_id: int = Query(..., gt=0),
    aluno_matricula: Optional[int] = Query(default=None, gt=0),
    tipo_operacao: TipoOperacaoMatriculaEnum = Query(
        default=TipoOperacaoMatriculaEnum.REMATRICULA
    ),
    disciplina_id: Optional[int] = Query(default=None, gt=0),
    turno: Optional[str] = Query(default=None),
    semestre_ideal: Optional[int] = Query(default=None, gt=0),
    codigo_turma: Optional[str] = Query(default=None),
    ator: UsuarioAutenticado = Depends(require_aluno_ou_operador),
    service: MatriculaOnlineService = Depends(_obter_service),
) -> OfertaMatriculaSaida:
    """Consulta o catálogo de turmas ofertadas com elegibilidade individual."""
    matricula_alvo = resolver_matricula_autorizada(ator, aluno_matricula)
    return service.consultar_oferta(
        aluno_matricula=matricula_alvo,
        periodo_letivo_id=periodo_letivo_id,
        tipo_operacao=tipo_operacao,
        disciplina_id=disciplina_id,
        turno=turno,
        semestre_ideal=semestre_ideal,
        codigo_turma=codigo_turma,
    )


@router.post("/validar", response_model=ValidacaoMatriculaSaida)
def validar_lote_matricula(
    entrada: SolicitacaoMatriculaEntrada,
    ator: UsuarioAutenticado = Depends(require_aluno_ou_operador),
    service: MatriculaOnlineService = Depends(_obter_service),
) -> ValidacaoMatriculaSaida:
    """Executa pré-validação (simulação) de um lote de matrícula sem gravar registros."""
    matricula_alvo = resolver_matricula_autorizada(ator, entrada.aluno_matricula)
    return service.validar_solicitacao(matricula_alvo, entrada)


@router.post(
    "/confirmar",
    response_model=ConfirmacaoMatriculaSaida,
    status_code=status.HTTP_201_CREATED,
)
def confirmar_matricula_online(
    entrada: ConfirmacaoMatriculaEntrada,
    request: Request,
    ator: UsuarioAutenticado = Depends(require_aluno_ou_operador),
    service: MatriculaOnlineService = Depends(_obter_service),
) -> ConfirmacaoMatriculaSaida:
    """Efetiva atomicamente a matrícula inicial ou rematrícula online."""
    matricula_alvo = resolver_matricula_autorizada(ator, entrada.aluno_matricula)
    return service.confirmar_matricula(
        aluno_matricula=matricula_alvo,
        entrada=entrada,
        ator=ator,
        ip_origem=extrair_ip_origem(request),
    )


@router.get("/grade", response_model=GradeMatriculadaSaida)
def consultar_grade_matriculada(
    periodo_letivo_id: int = Query(..., gt=0),
    aluno_matricula: Optional[int] = Query(default=None, gt=0),
    incluir_canceladas: bool = Query(default=False),
    ator: UsuarioAutenticado = Depends(require_aluno_ou_operador),
    service: MatriculaOnlineService = Depends(_obter_service),
) -> GradeMatriculadaSaida:
    """Consulta a grade matriculada consolidada do estudante no período letivo."""
    matricula_alvo = resolver_matricula_autorizada(ator, aluno_matricula)
    return service.consultar_grade(
        aluno_matricula=matricula_alvo,
        periodo_letivo_id=periodo_letivo_id,
        incluir_canceladas=incluir_canceladas,
    )


@router.post(
    "/{id_matricula_turma}/cancelar",
    response_model=CancelamentoMatriculaSaida,
)
def cancelar_inscricao_turma(
    id_matricula_turma: int,
    request: Request,
    entrada: Optional[CancelamentoMatriculaEntrada] = Body(default=None),
    ator: UsuarioAutenticado = Depends(require_aluno_ou_operador),
    service: MatriculaOnlineService = Depends(_obter_service),
) -> CancelamentoMatriculaSaida:
    """Cancela inscrição em turma durante período aberto e libera vaga atomicamente."""
    return service.cancelar_matricula_turma(
        id_matricula_turma=id_matricula_turma,
        entrada=entrada,
        ator=ator,
        ip_origem=extrair_ip_origem(request),
    )


@router.post(
    "/comprovantes",
    response_model=ComprovanteMatriculaSaida,
    status_code=status.HTTP_201_CREATED,
)
def emitir_comprovante_matricula(
    entrada: EmissaoComprovanteEntrada,
    request: Request,
    ator: UsuarioAutenticado = Depends(require_aluno_ou_operador),
    service: MatriculaOnlineService = Depends(_obter_service),
) -> ComprovanteMatriculaSaida:
    """Emite sob demanda o comprovante digital autenticado com código e QR Code."""
    matricula_alvo = resolver_matricula_autorizada(ator, entrada.aluno_matricula)
    return service.emitir_comprovante(
        aluno_matricula=matricula_alvo,
        periodo_letivo_id=entrada.periodo_letivo_id,
        ator=ator,
        ip_origem=extrair_ip_origem(request),
    )


@router.get("/comprovantes", response_model=ListaComprovantesSaida)
def listar_comprovantes_matricula(
    aluno_matricula: Optional[int] = Query(default=None, gt=0),
    periodo_letivo_id: Optional[int] = Query(default=None, gt=0),
    ator: UsuarioAutenticado = Depends(require_aluno_ou_operador),
    service: MatriculaOnlineService = Depends(_obter_service),
) -> ListaComprovantesSaida:
    """Lista os comprovantes digitais de matrícula emitidos para o estudante."""
    matricula_alvo = resolver_matricula_autorizada(ator, aluno_matricula)
    return service.listar_comprovantes(
        aluno_matricula=matricula_alvo,
        periodo_letivo_id=periodo_letivo_id,
    )


@router.get(
    "/comprovantes/validar/{codigo_verificacao}",
    response_model=ValidacaoPublicaComprovanteSaida,
)
def validar_comprovante_publicamente(
    codigo_verificacao: str,
    service: MatriculaOnlineService = Depends(_obter_service),
) -> ValidacaoPublicaComprovanteSaida:
    """Validação pública de autenticidade de comprovante de matrícula via código / QR Code."""
    return service.validar_comprovante_publico(codigo_verificacao)


@router.get("/auditoria", response_model=ListaAuditoriaMatriculaSaida)
def consultar_auditoria_matriculas(
    registro_id: Optional[str] = Query(default=None),
    acao: Optional[str] = Query(default=None),
    limite: int = Query(default=100, ge=1, le=500),
    _operador: UsuarioAutenticado = Depends(require_secretaria_ou_admin),
    service: MatriculaOnlineService = Depends(_obter_service),
) -> ListaAuditoriaMatriculaSaida:
    """Consulta a trilha de auditoria higienizada (LGPD) do módulo (Secretaria/Admin)."""
    return service.listar_auditoria(
        registro_id=registro_id,
        acao=acao,
        limite=limite,
    )


app = FastAPI(
    title="SGA-Edu — Realizar Matrícula e Rematrícula Online (SGA-28)",
    version="1.0.0",
)
app.include_router(router)


@app.get("/", tags=["Healthcheck"])
def healthcheck() -> dict[str, str]:
    """Verifica disponibilidade do módulo de matrícula e rematrícula online."""
    return {
        "status": "ok",
        "modulo": "modulo_realizar_matricula_e_rematricula_online",
        "docs": "/docs",
    }
