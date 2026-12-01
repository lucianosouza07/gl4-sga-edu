"""Rotas FastAPI do módulo de requerimentos acadêmicos."""

from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status

from .audit_service import AuditService
from .repository import RequerimentoRepository
from .schemas import (
    DespachoUpdate,
    RequerimentoCreate,
    RequerimentoResponse,
    StatusRequerimento,
)
from .security import UsuarioAutenticado, get_current_user
from .service import RequerimentoService

router = APIRouter(prefix="/requerimentos", tags=["Requerimentos Acadêmicos"])

_repository = RequerimentoRepository()
_audit_service = AuditService()
_service = RequerimentoService(repository=_repository, audit_service=_audit_service)


def get_requerimento_service() -> RequerimentoService:
    """Fornece a instância do serviço de requerimentos."""
    return _service


def get_repository() -> RequerimentoRepository:
    """Fornece a instância do repositório (uso em testes)."""
    return _repository


def get_audit_service() -> AuditService:
    """Fornece a instância do serviço de auditoria (uso em testes)."""
    return _audit_service


@router.post(
    "",
    response_model=RequerimentoResponse,
    status_code=status.HTTP_201_CREATED,
)
def abrir_requerimento(
    payload: RequerimentoCreate,
    usuario: UsuarioAutenticado = Depends(get_current_user),
    service: RequerimentoService = Depends(get_requerimento_service),
) -> RequerimentoResponse:
    """Abre um novo requerimento acadêmico para o discente autenticado."""
    return service.abrir_requerimento(payload=payload, usuario=usuario)


@router.get("", response_model=List[RequerimentoResponse])
def listar_requerimentos(
    status_filtro: Optional[StatusRequerimento] = Query(default=None, alias="status"),
    usuario: UsuarioAutenticado = Depends(get_current_user),
    service: RequerimentoService = Depends(get_requerimento_service),
) -> List[RequerimentoResponse]:
    """Lista requerimentos conforme o perfil RBAC do usuário."""
    return service.listar_requerimentos(usuario=usuario, status_filtro=status_filtro)


@router.get("/{protocolo}", response_model=RequerimentoResponse)
def consultar_protocolo(
    protocolo: str,
    usuario: UsuarioAutenticado = Depends(get_current_user),
    service: RequerimentoService = Depends(get_requerimento_service),
) -> RequerimentoResponse:
    """Consulta detalhes e histórico de tramitação de um protocolo."""
    return service.consultar_protocolo(protocolo=protocolo, usuario=usuario)


@router.patch("/{protocolo}/despacho", response_model=RequerimentoResponse)
def registrar_despacho(
    protocolo: str,
    payload: DespachoUpdate,
    usuario: UsuarioAutenticado = Depends(get_current_user),
    service: RequerimentoService = Depends(get_requerimento_service),
) -> RequerimentoResponse:
    """Registra despacho e atualiza status do protocolo (coordenação/secretaria)."""
    return service.registrar_despacho(
        protocolo=protocolo,
        payload=payload,
        usuario=usuario,
    )
