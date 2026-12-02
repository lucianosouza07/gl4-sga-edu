"""Endpoints REST FastAPI para Homologar o Fluxo de Rematrícula e Pagamentos (SGA-42)."""

from fastapi import APIRouter, Depends, FastAPI, Query, Request, status

try:
    from .audit_service import extrair_ip_origem
    from .repository import HomologacaoRepository, get_repository
    from .schemas import (
        ExecucaoHomologacaoEntrada,
        ExecucaoHomologacaoSaida,
        ListaAuditoriaHomologacaoSaida,
        ListaExecucoesHomologacaoSaida,
        ParecerHomologacaoEntrada,
    )
    from .security import OperadorHomologacaoAutenticado, require_homologacao_operador
    from .service import HomologacaoService
except ImportError:
    from audit_service import extrair_ip_origem
    from repository import HomologacaoRepository, get_repository
    from schemas import (
        ExecucaoHomologacaoEntrada,
        ExecucaoHomologacaoSaida,
        ListaAuditoriaHomologacaoSaida,
        ListaExecucoesHomologacaoSaida,
        ParecerHomologacaoEntrada,
    )
    from security import OperadorHomologacaoAutenticado, require_homologacao_operador
    from service import HomologacaoService

router = APIRouter(
    prefix="/api/homologacao",
    tags=["Homologação Rematrícula e Pagamentos"],
)


def _obter_service(repo: HomologacaoRepository = Depends(get_repository)) -> HomologacaoService:
    return HomologacaoService(repo)


@router.post("/execucoes", response_model=ExecucaoHomologacaoSaida, status_code=status.HTTP_201_CREATED)
def executar_bateria_homologacao(
    entrada: ExecucaoHomologacaoEntrada,
    request: Request,
    ator: OperadorHomologacaoAutenticado = Depends(require_homologacao_operador),
    service: HomologacaoService = Depends(_obter_service),
) -> ExecucaoHomologacaoSaida:
    return service.executar_bateria(entrada, ator, extrair_ip_origem(request))


@router.get("/execucoes", response_model=ListaExecucoesHomologacaoSaida)
def listar_execucoes_homologacao(
    _ator: OperadorHomologacaoAutenticado = Depends(require_homologacao_operador),
    service: HomologacaoService = Depends(_obter_service),
) -> ListaExecucoesHomologacaoSaida:
    return service.listar_execucoes()


@router.get("/execucoes/{protocolo}", response_model=ExecucaoHomologacaoSaida)
def consultar_execucao_homologacao(
    protocolo: str,
    _ator: OperadorHomologacaoAutenticado = Depends(require_homologacao_operador),
    service: HomologacaoService = Depends(_obter_service),
) -> ExecucaoHomologacaoSaida:
    return service.consultar_execucao(protocolo)


@router.post("/execucoes/{protocolo}/parecer", response_model=ExecucaoHomologacaoSaida)
def registrar_parecer_homologacao(
    protocolo: str,
    entrada: ParecerHomologacaoEntrada,
    request: Request,
    ator: OperadorHomologacaoAutenticado = Depends(require_homologacao_operador),
    service: HomologacaoService = Depends(_obter_service),
) -> ExecucaoHomologacaoSaida:
    return service.registrar_parecer(protocolo, entrada, ator, extrair_ip_origem(request))


@router.get("/auditoria", response_model=ListaAuditoriaHomologacaoSaida)
def consultar_auditoria_homologacao(
    limite: int = Query(default=100, ge=1, le=500),
    _ator: OperadorHomologacaoAutenticado = Depends(require_homologacao_operador),
    service: HomologacaoService = Depends(_obter_service),
) -> ListaAuditoriaHomologacaoSaida:
    return service.listar_auditoria(limite=limite)


app = FastAPI(title="SGA-Edu — Homologar Rematrícula e Pagamentos (SGA-42)", version="1.0.0")
app.include_router(router)


@app.get("/", tags=["Healthcheck"])
def healthcheck() -> dict[str, str]:
    return {"status": "ok", "modulo": "modulo_homologar_o_fluxo_de_rematricula_e_pagamentos", "docs": "/docs"}
