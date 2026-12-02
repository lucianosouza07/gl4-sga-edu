"""Endpoints FastAPI para conciliação bancária e cobrança automatizada."""

from fastapi import APIRouter, Depends

from .schemas import (
    ElegibilidadeRematriculaResponse,
    EventoLiquidacaoRequest,
    ExecutarReguaRequest,
    ExecutarReguaResponse,
    RelatorioConciliacaoResponse,
    ResultadoConciliacaoItem,
    RetornoLoteRequest,
    RetornoLoteResponse,
)
from .security import exigir_perfil_financeiro, validar_webhook_secret
from .service import ConciliacaoService

router = APIRouter(prefix="/api/v1", tags=["Conciliação Bancária e Cobrança"])
service = ConciliacaoService()


@router.post(
    "/conciliacao/webhook",
    response_model=ResultadoConciliacaoItem,
    dependencies=[Depends(validar_webhook_secret)],
)
def receber_webhook_liquidacao(payload: EventoLiquidacaoRequest) -> ResultadoConciliacaoItem:
    return service.processar_evento_liquidacao(payload)


@router.post("/conciliacao/retorno-lote", response_model=RetornoLoteResponse)
def processar_retorno_bancario_lote(
    payload: RetornoLoteRequest,
    ator: str = Depends(exigir_perfil_financeiro),
) -> RetornoLoteResponse:
    return service.processar_retorno_lote(payload, ator=ator)


@router.post("/cobranca/regua/executar", response_model=ExecutarReguaResponse)
def executar_regua_cobranca(
    payload: ExecutarReguaRequest,
    ator: str = Depends(exigir_perfil_financeiro),
) -> ExecutarReguaResponse:
    return service.executar_regua_cobranca(payload, ator=ator)


@router.get("/conciliacao/relatorio", response_model=RelatorioConciliacaoResponse)
def obter_relatorio_conciliacao(
    _: str = Depends(exigir_perfil_financeiro),
) -> RelatorioConciliacaoResponse:
    return service.gerar_relatorio()


@router.get(
    "/conciliacao/alunos/{aluno_id}/elegibilidade-rematricula",
    response_model=ElegibilidadeRematriculaResponse,
)
def verificar_elegibilidade_rematricula(
    aluno_id: str,
    _: str = Depends(exigir_perfil_financeiro),
) -> ElegibilidadeRematriculaResponse:
    return service.consultar_elegibilidade_rematricula(aluno_id)
