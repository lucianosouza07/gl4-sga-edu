"""Endpoints REST para geração, emissão, consulta e cancelamento de cobranças."""

from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status

from .audit_service import AuditService
from .gateway_adapter import GatewayFinanceiroAdapter
from .repository import CobrancaRepository
from .schemas import (
    CobrancaResponse,
    EmitirCobrancaRequest,
    ModalidadeCobranca,
    StatusCobranca,
)
from .security import UsuarioAutenticado, exigir_perfil_financeiro
from .service import CobrancaService

router = APIRouter(prefix="/api/v1/cobrancas", tags=["Cobranças"])

_repository = CobrancaRepository()
_gateway = GatewayFinanceiroAdapter()
_audit = AuditService()
_service = CobrancaService(repository=_repository, gateway=_gateway, audit=_audit)


def get_cobranca_service() -> CobrancaService:
    return _service


@router.post(
    "",
    response_model=CobrancaResponse,
    status_code=status.HTTP_201_CREATED,
)
def emitir_cobranca(
    payload: EmitirCobrancaRequest,
    usuario: UsuarioAutenticado = Depends(exigir_perfil_financeiro),
    service: CobrancaService = Depends(get_cobranca_service),
) -> CobrancaResponse:
    return service.emitir(payload=payload, usuario=usuario)


@router.get("", response_model=List[CobrancaResponse])
def listar_cobrancas(
    aluno_id: Optional[str] = Query(default=None),
    referencia_id: Optional[str] = Query(default=None),
    status_cobranca: Optional[StatusCobranca] = Query(default=None, alias="status"),
    modalidade: Optional[ModalidadeCobranca] = Query(default=None),
    _usuario: UsuarioAutenticado = Depends(exigir_perfil_financeiro),
    service: CobrancaService = Depends(get_cobranca_service),
) -> List[CobrancaResponse]:
    return service.listar(
        aluno_id=aluno_id,
        referencia_id=referencia_id,
        status_filtro=status_cobranca,
        modalidade=modalidade,
    )


@router.get("/{cobranca_id}", response_model=CobrancaResponse)
def obter_cobranca(
    cobranca_id: str,
    _usuario: UsuarioAutenticado = Depends(exigir_perfil_financeiro),
    service: CobrancaService = Depends(get_cobranca_service),
) -> CobrancaResponse:
    return service.obter_por_id(cobranca_id=cobranca_id)


@router.post("/{cobranca_id}/cancelar", response_model=CobrancaResponse)
def cancelar_cobranca(
    cobranca_id: str,
    usuario: UsuarioAutenticado = Depends(exigir_perfil_financeiro),
    service: CobrancaService = Depends(get_cobranca_service),
) -> CobrancaResponse:
    return service.cancelar(cobranca_id=cobranca_id, usuario=usuario)
