"""Roteador FastAPI e aplicação standalone para Adimplência, Bolsas, Descontos e Convênios (SGA-37)."""

from datetime import date
from decimal import Decimal
from typing import Optional
from fastapi import APIRouter, Body, Depends, FastAPI, HTTPException, Path, Query, Request, status

try:
    from .audit_service import extrair_ip_origem
    from .repository import AdimplenciaBeneficiosRepository, get_repository
    from .schemas import (
        BeneficioAtualizarEntrada,
        BeneficioCriarEntrada,
        BeneficioMudancaEstadoEntrada,
        BeneficioSaida,
        ContratoAtualizarEntrada,
        ContratoCriarEntrada,
        ContratoDetalheSaida,
        ContratoResumoSaida,
        DesbloqueioFinanceiroEntrada,
        DiagnosticoElegibilidadeSaida,
        RecalculoAdimplenciaEntrada,
        RegistroAuditoriaSaida,
        RelatorioConsolidadoFinanceiroSaida,
        ResumoCalculoFinanceiroSaida,
        ReversaoDesbloqueioEntrada,
        SituacaoAdimplenciaEnum,
        TipoBeneficioEnum,
        TipoOperacaoMatriculaEnum,
    )
    from .security import (
        UsuarioAutenticado,
        require_aluno,
        require_gestao_financeira,
        require_usuario_autenticado,
    )
    from .service import AdimplenciaBeneficiosService, ErroNegocioFinanceiro
except ImportError:
    from audit_service import extrair_ip_origem
    from repository import AdimplenciaBeneficiosRepository, get_repository
    from schemas import (
        BeneficioAtualizarEntrada,
        BeneficioCriarEntrada,
        BeneficioMudancaEstadoEntrada,
        BeneficioSaida,
        ContratoAtualizarEntrada,
        ContratoCriarEntrada,
        ContratoDetalheSaida,
        ContratoResumoSaida,
        DesbloqueioFinanceiroEntrada,
        DiagnosticoElegibilidadeSaida,
        RecalculoAdimplenciaEntrada,
        RegistroAuditoriaSaida,
        RelatorioConsolidadoFinanceiroSaida,
        ResumoCalculoFinanceiroSaida,
        ReversaoDesbloqueioEntrada,
        SituacaoAdimplenciaEnum,
        TipoBeneficioEnum,
        TipoOperacaoMatriculaEnum,
    )
    from security import (
        UsuarioAutenticado,
        require_aluno,
        require_gestao_financeira,
        require_usuario_autenticado,
    )
    from service import AdimplenciaBeneficiosService, ErroNegocioFinanceiro

router = APIRouter(
    prefix="/api/financeiro/adimplencia",
    tags=["Adimplência, Bolsas, Descontos e Convênios"],
)


def _get_service(
    repo: AdimplenciaBeneficiosRepository = Depends(get_repository),
) -> AdimplenciaBeneficiosService:
    return AdimplenciaBeneficiosService(repo=repo)


def _converter_erro(exc: ErroNegocioFinanceiro) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=exc.detail)


# ---------------------------------------------------------------------------
# US1: Contratos financeiros e recálculo de adimplência
# ---------------------------------------------------------------------------


@router.post(
    "/contratos",
    response_model=ContratoDetalheSaida,
    status_code=status.HTTP_201_CREATED,
)
def criar_contrato(
    payload: ContratoCriarEntrada,
    request: Request,
    usuario: UsuarioAutenticado = Depends(require_gestao_financeira),
    service: AdimplenciaBeneficiosService = Depends(_get_service),
) -> ContratoDetalheSaida:
    try:
        return service.criar_contrato(
            payload=payload, usuario=usuario, ip_origem=extrair_ip_origem(request)
        )
    except ErroNegocioFinanceiro as exc:
        raise _converter_erro(exc) from exc


@router.get("/contratos", response_model=list[ContratoResumoSaida])
def listar_contratos(
    aluno_matricula: Optional[int] = Query(default=None, ge=1),
    periodo_letivo_id: Optional[int] = Query(default=None, ge=1),
    periodo_letivo_codigo: Optional[str] = Query(default=None),
    situacao_adimplencia: Optional[SituacaoAdimplenciaEnum] = Query(default=None),
    _usuario: UsuarioAutenticado = Depends(require_gestao_financeira),
    service: AdimplenciaBeneficiosService = Depends(_get_service),
) -> list[ContratoResumoSaida]:
    try:
        return service.listar_contratos(
            aluno_matricula=aluno_matricula,
            periodo_letivo_id=periodo_letivo_id,
            periodo_letivo_codigo=periodo_letivo_codigo,
            situacao_adimplencia=situacao_adimplencia,
        )
    except ErroNegocioFinanceiro as exc:
        raise _converter_erro(exc) from exc


@router.get("/meus-contratos", response_model=list[ContratoDetalheSaida])
def listar_meus_contratos(
    periodo_letivo_id: Optional[int] = Query(default=None, ge=1),
    periodo_letivo_codigo: Optional[str] = Query(default=None),
    usuario: UsuarioAutenticado = Depends(require_aluno),
    service: AdimplenciaBeneficiosService = Depends(_get_service),
) -> list[ContratoDetalheSaida]:
    try:
        return service.listar_meus_contratos_discente(
            usuario=usuario,
            periodo_letivo_id=periodo_letivo_id,
            periodo_letivo_codigo=periodo_letivo_codigo,
        )
    except ErroNegocioFinanceiro as exc:
        raise _converter_erro(exc) from exc


@router.get("/contratos/{id_contrato}", response_model=ContratoDetalheSaida)
def detalhar_contrato(
    request: Request,
    id_contrato: int = Path(..., ge=1),
    usuario: UsuarioAutenticado = Depends(require_usuario_autenticado),
    service: AdimplenciaBeneficiosService = Depends(_get_service),
) -> ContratoDetalheSaida:
    try:
        return service.detalhar_contrato(
            id_contrato=id_contrato,
            usuario=usuario,
            ip_origem=extrair_ip_origem(request),
            recurso=f"{request.method} {request.url.path}",
        )
    except ErroNegocioFinanceiro as exc:
        raise _converter_erro(exc) from exc


@router.patch("/contratos/{id_contrato}", response_model=ContratoDetalheSaida)
def atualizar_contrato(
    payload: ContratoAtualizarEntrada,
    request: Request,
    id_contrato: int = Path(..., ge=1),
    usuario: UsuarioAutenticado = Depends(require_gestao_financeira),
    service: AdimplenciaBeneficiosService = Depends(_get_service),
) -> ContratoDetalheSaida:
    try:
        return service.atualizar_contrato(
            id_contrato=id_contrato,
            payload=payload,
            usuario=usuario,
            ip_origem=extrair_ip_origem(request),
        )
    except ErroNegocioFinanceiro as exc:
        raise _converter_erro(exc) from exc


@router.post(
    "/contratos/{id_contrato}/recalcular-adimplencia",
    response_model=ContratoDetalheSaida,
)
def recalcular_adimplencia_contrato(
    request: Request,
    id_contrato: int = Path(..., ge=1),
    payload: Optional[RecalculoAdimplenciaEntrada] = Body(default=None),
    usuario: UsuarioAutenticado = Depends(require_gestao_financeira),
    service: AdimplenciaBeneficiosService = Depends(_get_service),
) -> ContratoDetalheSaida:
    try:
        return service.recalcular_adimplencia_contrato(
            id_contrato=id_contrato,
            payload=payload or RecalculoAdimplenciaEntrada(),
            usuario=usuario,
            ip_origem=extrair_ip_origem(request),
        )
    except ErroNegocioFinanceiro as exc:
        raise _converter_erro(exc) from exc


# ---------------------------------------------------------------------------
# US2: Bolsas, descontos, convênios e cálculo de valor líquido
# ---------------------------------------------------------------------------


@router.post(
    "/contratos/{id_contrato}/beneficios",
    response_model=BeneficioSaida,
    status_code=status.HTTP_201_CREATED,
)
def conceder_beneficio(
    payload: BeneficioCriarEntrada,
    request: Request,
    id_contrato: int = Path(..., ge=1),
    usuario: UsuarioAutenticado = Depends(require_gestao_financeira),
    service: AdimplenciaBeneficiosService = Depends(_get_service),
) -> BeneficioSaida:
    try:
        return service.conceder_beneficio(
            id_contrato=id_contrato,
            payload=payload,
            usuario=usuario,
            ip_origem=extrair_ip_origem(request),
        )
    except ErroNegocioFinanceiro as exc:
        raise _converter_erro(exc) from exc


@router.get("/contratos/{id_contrato}/beneficios", response_model=list[BeneficioSaida])
def listar_beneficios_contrato(
    request: Request,
    id_contrato: int = Path(..., ge=1),
    apenas_ativos: bool = Query(default=False),
    tipo_beneficio: Optional[TipoBeneficioEnum] = Query(default=None),
    usuario: UsuarioAutenticado = Depends(require_usuario_autenticado),
    service: AdimplenciaBeneficiosService = Depends(_get_service),
) -> list[BeneficioSaida]:
    try:
        return service.listar_beneficios_contrato(
            id_contrato=id_contrato,
            usuario=usuario,
            ip_origem=extrair_ip_origem(request),
            recurso=f"{request.method} {request.url.path}",
            apenas_ativos=apenas_ativos,
            tipo_beneficio=tipo_beneficio,
        )
    except ErroNegocioFinanceiro as exc:
        raise _converter_erro(exc) from exc


@router.patch("/beneficios/{id_beneficio}", response_model=BeneficioSaida)
def atualizar_beneficio(
    payload: BeneficioAtualizarEntrada,
    request: Request,
    id_beneficio: int = Path(..., ge=1),
    usuario: UsuarioAutenticado = Depends(require_gestao_financeira),
    service: AdimplenciaBeneficiosService = Depends(_get_service),
) -> BeneficioSaida:
    try:
        return service.atualizar_beneficio(
            id_beneficio=id_beneficio,
            payload=payload,
            usuario=usuario,
            ip_origem=extrair_ip_origem(request),
        )
    except ErroNegocioFinanceiro as exc:
        raise _converter_erro(exc) from exc


@router.post("/beneficios/{id_beneficio}/desativar", response_model=BeneficioSaida)
def desativar_beneficio(
    payload: BeneficioMudancaEstadoEntrada,
    request: Request,
    id_beneficio: int = Path(..., ge=1),
    usuario: UsuarioAutenticado = Depends(require_gestao_financeira),
    service: AdimplenciaBeneficiosService = Depends(_get_service),
) -> BeneficioSaida:
    try:
        return service.desativar_beneficio(
            id_beneficio=id_beneficio,
            payload=payload,
            usuario=usuario,
            ip_origem=extrair_ip_origem(request),
        )
    except ErroNegocioFinanceiro as exc:
        raise _converter_erro(exc) from exc


@router.post("/beneficios/{id_beneficio}/reativar", response_model=BeneficioSaida)
def reativar_beneficio(
    payload: BeneficioMudancaEstadoEntrada,
    request: Request,
    id_beneficio: int = Path(..., ge=1),
    usuario: UsuarioAutenticado = Depends(require_gestao_financeira),
    service: AdimplenciaBeneficiosService = Depends(_get_service),
) -> BeneficioSaida:
    try:
        return service.reativar_beneficio(
            id_beneficio=id_beneficio,
            payload=payload,
            usuario=usuario,
            ip_origem=extrair_ip_origem(request),
        )
    except ErroNegocioFinanceiro as exc:
        raise _converter_erro(exc) from exc


@router.get(
    "/contratos/{id_contrato}/calculo-liquido",
    response_model=ResumoCalculoFinanceiroSaida,
)
def calcular_resumo_liquido(
    request: Request,
    id_contrato: int = Path(..., ge=1),
    valor_nominal: Optional[Decimal] = Query(default=None, gt=Decimal("0.00")),
    usuario: UsuarioAutenticado = Depends(require_usuario_autenticado),
    service: AdimplenciaBeneficiosService = Depends(_get_service),
) -> ResumoCalculoFinanceiroSaida:
    try:
        return service.calcular_resumo_liquido_contrato(
            id_contrato=id_contrato,
            usuario=usuario,
            ip_origem=extrair_ip_origem(request),
            recurso=f"{request.method} {request.url.path}",
            valor_nominal=valor_nominal,
        )
    except ErroNegocioFinanceiro as exc:
        raise _converter_erro(exc) from exc


# ---------------------------------------------------------------------------
# US3: Elegibilidade financeira e desbloqueio para matrícula/rematrícula
# ---------------------------------------------------------------------------


@router.get(
    "/alunos/{aluno_matricula}/elegibilidade",
    response_model=DiagnosticoElegibilidadeSaida,
)
def consultar_elegibilidade_financeira(
    request: Request,
    aluno_matricula: int = Path(..., ge=1),
    tipo_operacao: TipoOperacaoMatriculaEnum = Query(
        default=TipoOperacaoMatriculaEnum.REMATRICULA
    ),
    data_referencia: Optional[date] = Query(default=None),
    usuario: UsuarioAutenticado = Depends(require_usuario_autenticado),
    service: AdimplenciaBeneficiosService = Depends(_get_service),
) -> DiagnosticoElegibilidadeSaida:
    try:
        return service.diagnosticar_elegibilidade_financeira(
            aluno_matricula=aluno_matricula,
            tipo_operacao=tipo_operacao,
            data_referencia=data_referencia,
            usuario=usuario,
            ip_origem=extrair_ip_origem(request),
            recurso=f"{request.method} {request.url.path}",
        )
    except ErroNegocioFinanceiro as exc:
        raise _converter_erro(exc) from exc


@router.post(
    "/contratos/{id_contrato}/desbloqueio",
    response_model=ContratoDetalheSaida,
)
def registrar_desbloqueio(
    payload: DesbloqueioFinanceiroEntrada,
    request: Request,
    id_contrato: int = Path(..., ge=1),
    usuario: UsuarioAutenticado = Depends(require_gestao_financeira),
    service: AdimplenciaBeneficiosService = Depends(_get_service),
) -> ContratoDetalheSaida:
    try:
        return service.registrar_desbloqueio_financeiro(
            id_contrato=id_contrato,
            payload=payload,
            usuario=usuario,
            ip_origem=extrair_ip_origem(request),
        )
    except ErroNegocioFinanceiro as exc:
        raise _converter_erro(exc) from exc


@router.post(
    "/contratos/{id_contrato}/reverter-desbloqueio",
    response_model=ContratoDetalheSaida,
)
def reverter_desbloqueio(
    payload: ReversaoDesbloqueioEntrada,
    request: Request,
    id_contrato: int = Path(..., ge=1),
    usuario: UsuarioAutenticado = Depends(require_gestao_financeira),
    service: AdimplenciaBeneficiosService = Depends(_get_service),
) -> ContratoDetalheSaida:
    try:
        return service.reverter_desbloqueio_financeiro(
            id_contrato=id_contrato,
            payload=payload,
            usuario=usuario,
            ip_origem=extrair_ip_origem(request),
        )
    except ErroNegocioFinanceiro as exc:
        raise _converter_erro(exc) from exc


# ---------------------------------------------------------------------------
# US4: Relatórios gerenciais e trilha de auditoria
# ---------------------------------------------------------------------------


@router.get(
    "/relatorios/consolidado",
    response_model=RelatorioConsolidadoFinanceiroSaida,
)
def gerar_relatorio_consolidado(
    periodo_letivo_id: Optional[int] = Query(default=None, ge=1),
    periodo_letivo_codigo: Optional[str] = Query(default=None),
    situacao_adimplencia: Optional[SituacaoAdimplenciaEnum] = Query(default=None),
    tipo_beneficio: Optional[TipoBeneficioEnum] = Query(default=None),
    _usuario: UsuarioAutenticado = Depends(require_gestao_financeira),
    service: AdimplenciaBeneficiosService = Depends(_get_service),
) -> RelatorioConsolidadoFinanceiroSaida:
    try:
        return service.gerar_relatorio_consolidado(
            periodo_letivo_id=periodo_letivo_id,
            periodo_letivo_codigo=periodo_letivo_codigo,
            situacao_adimplencia=situacao_adimplencia,
            tipo_beneficio=tipo_beneficio,
        )
    except ErroNegocioFinanceiro as exc:
        raise _converter_erro(exc) from exc


@router.get("/auditoria", response_model=list[RegistroAuditoriaSaida])
def listar_auditoria(
    acao: Optional[str] = Query(default=None),
    usuario_id: Optional[int] = Query(default=None, ge=1),
    limite: int = Query(default=50, ge=1, le=200),
    _usuario: UsuarioAutenticado = Depends(require_gestao_financeira),
    service: AdimplenciaBeneficiosService = Depends(_get_service),
) -> list[RegistroAuditoriaSaida]:
    return service.listar_auditoria(acao=acao, usuario_id=usuario_id, limite=limite)


app = FastAPI(
    title="SGA-Edu | Adimplência, Bolsas, Descontos e Convênios",
    version="1.0.0",
)
app.include_router(router)


@app.get("/")
def healthcheck() -> dict[str, str]:
    return {
        "status": "ok",
        "modulo": "modulo_gerenciar_adimplencia_bolsas_descontos_e_convenios",
    }
