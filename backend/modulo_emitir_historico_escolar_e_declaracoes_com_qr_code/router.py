"""Endpoints REST FastAPI para emissão de histórico escolar e declarações com QR Code (SGA-30)."""

from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends, FastAPI, Query, Request, Response, status

try:
    from .audit_service import extrair_ip_origem
    from .repository import DocumentoDiscenteRepository, get_repository
    from .schemas import (
        DeclaracaoAcademicaEntrada,
        DocumentoDiscenteResposta,
        HistoricoEscolarEntrada,
        ListagemAuditoriaResposta,
        ListagemDocumentosResposta,
        RevogacaoDocumentoEntrada,
        TipoDocumentoDiscenteEnum,
        ValidacaoPublicaLGPDResposta,
        VerificacaoIntegridadeResposta,
    )
    from .security import (
        UsuarioAutenticado,
        require_secretaria_ou_admin,
        require_usuario_autenticado,
    )
    from .service import DocumentoDiscenteService
except ImportError:
    from audit_service import extrair_ip_origem
    from repository import DocumentoDiscenteRepository, get_repository
    from schemas import (
        DeclaracaoAcademicaEntrada,
        DocumentoDiscenteResposta,
        HistoricoEscolarEntrada,
        ListagemAuditoriaResposta,
        ListagemDocumentosResposta,
        RevogacaoDocumentoEntrada,
        TipoDocumentoDiscenteEnum,
        ValidacaoPublicaLGPDResposta,
        VerificacaoIntegridadeResposta,
    )
    from security import (
        UsuarioAutenticado,
        require_secretaria_ou_admin,
        require_usuario_autenticado,
    )
    from service import DocumentoDiscenteService

router = APIRouter(
    prefix="/api/documentos-discentes",
    tags=["Histórico Escolar e Declarações com QR Code (SGA-30)"],
)


def get_service(
    repo: DocumentoDiscenteRepository = Depends(get_repository),
) -> DocumentoDiscenteService:
    return DocumentoDiscenteService(repo)


@router.post(
    "/historico-escolar",
    response_model=DocumentoDiscenteResposta,
    status_code=status.HTTP_201_CREATED,
)
def emitir_historico_escolar(
    entrada: HistoricoEscolarEntrada,
    request: Request,
    usuario: UsuarioAutenticado = Depends(require_usuario_autenticado),
    service: DocumentoDiscenteService = Depends(get_service),
) -> DocumentoDiscenteResposta:
    """Emite Histórico Escolar Digital (completo ou parcial) em PDF com QR Code e custódia MEC."""
    return service.emitir_historico_escolar(
        entrada=entrada,
        usuario=usuario,
        ip_origem=extrair_ip_origem(request),
    )


@router.post(
    "/declaracoes",
    response_model=DocumentoDiscenteResposta,
    status_code=status.HTTP_201_CREATED,
)
def emitir_declaracao(
    entrada: DeclaracaoAcademicaEntrada,
    request: Request,
    usuario: UsuarioAutenticado = Depends(require_usuario_autenticado),
    service: DocumentoDiscenteService = Depends(get_service),
) -> DocumentoDiscenteResposta:
    """Emite Atestado de Matrícula ou Declaração Acadêmica em PDF com QR Code e custódia MEC."""
    return service.emitir_declaracao(
        entrada=entrada,
        usuario=usuario,
        ip_origem=extrair_ip_origem(request),
    )


@router.get(
    "/validar/{codigo_verificacao}",
    response_model=ValidacaoPublicaLGPDResposta,
    status_code=status.HTTP_200_OK,
)
def validar_documento_publico(
    codigo_verificacao: str,
    service: DocumentoDiscenteService = Depends(get_service),
) -> ValidacaoPublicaLGPDResposta:
    """Validação pública sem autenticação via código verificador ou QR Code com minimização LGPD."""
    return service.validar_documento_publico(codigo_verificacao)


@router.get(
    "/auditoria",
    response_model=ListagemAuditoriaResposta,
    status_code=status.HTTP_200_OK,
)
def listar_auditoria(
    acao: Optional[str] = Query(default=None),
    pagina: int = Query(default=1, ge=1),
    limite: int = Query(default=20, ge=1, le=100),
    _operador: UsuarioAutenticado = Depends(require_secretaria_ou_admin),
    service: DocumentoDiscenteService = Depends(get_service),
) -> ListagemAuditoriaResposta:
    """Consulta paginada da trilha imutável de auditoria do módulo (restrita a Secretaria/Admin)."""
    return service.listar_auditoria(acao=acao, pagina=pagina, limite=limite)


@router.get(
    "",
    response_model=ListagemDocumentosResposta,
    status_code=status.HTTP_200_OK,
)
def listar_documentos(
    request: Request,
    aluno_matricula: Optional[int] = Query(default=None, gt=0),
    tipo_documento: Optional[TipoDocumentoDiscenteEnum] = Query(default=None),
    valido: Optional[bool] = Query(default=None),
    data_inicio: Optional[date] = Query(default=None),
    data_fim: Optional[date] = Query(default=None),
    pagina: int = Query(default=1, ge=1),
    limite: int = Query(default=20, ge=1, le=100),
    usuario: UsuarioAutenticado = Depends(require_usuario_autenticado),
    service: DocumentoDiscenteService = Depends(get_service),
) -> ListagemDocumentosResposta:
    """Lista documentos emitidos com filtros e paginação respeitando o isolamento RBAC."""
    return service.listar_documentos(
        usuario=usuario,
        ip_origem=extrair_ip_origem(request),
        aluno_matricula=aluno_matricula,
        tipo_documento=tipo_documento,
        valido=valido,
        data_inicio=data_inicio,
        data_fim=data_fim,
        pagina=pagina,
        limite=limite,
    )


@router.get(
    "/{id_documento}",
    response_model=DocumentoDiscenteResposta,
    status_code=status.HTTP_200_OK,
)
def obter_documento(
    id_documento: int,
    request: Request,
    usuario: UsuarioAutenticado = Depends(require_usuario_autenticado),
    service: DocumentoDiscenteService = Depends(get_service),
) -> DocumentoDiscenteResposta:
    """Detalha metadados, custódia MEC e conteúdo consolidado de um documento emitido."""
    return service.obter_documento(
        id_documento=id_documento,
        usuario=usuario,
        ip_origem=extrair_ip_origem(request),
    )


@router.get(
    "/{id_documento}/pdf",
    status_code=status.HTTP_200_OK,
)
def baixar_pdf_documento(
    id_documento: int,
    request: Request,
    usuario: UsuarioAutenticado = Depends(require_usuario_autenticado),
    service: DocumentoDiscenteService = Depends(get_service),
) -> Response:
    """Retorna o arquivo PDF 1.4 binário do documento emitido com QR Code vetorial embutido."""
    pdf_bytes, filename, pdf_hash = service.obter_pdf_documento(
        id_documento=id_documento,
        usuario=usuario,
        ip_origem=extrair_ip_origem(request),
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Document-SHA256": pdf_hash,
        },
    )


@router.get(
    "/{id_documento}/integridade",
    response_model=VerificacaoIntegridadeResposta,
    status_code=status.HTTP_200_OK,
)
def verificar_integridade_documento(
    id_documento: int,
    request: Request,
    usuario: UsuarioAutenticado = Depends(require_usuario_autenticado),
    service: DocumentoDiscenteService = Depends(get_service),
) -> VerificacaoIntegridadeResposta:
    """Verifica a integridade criptográfica do conteúdo, PDF e assinatura no Acervo Digital MEC."""
    return service.verificar_integridade(
        id_documento=id_documento,
        usuario=usuario,
        ip_origem=extrair_ip_origem(request),
    )


@router.post(
    "/{id_documento}/revogar",
    response_model=DocumentoDiscenteResposta,
    status_code=status.HTTP_200_OK,
)
def revogar_documento(
    id_documento: int,
    entrada: RevogacaoDocumentoEntrada,
    request: Request,
    operador: UsuarioAutenticado = Depends(require_secretaria_ou_admin),
    service: DocumentoDiscenteService = Depends(get_service),
) -> DocumentoDiscenteResposta:
    """Revoga documento emitido mediante justificativa obrigatória sem exclusão física."""
    return service.revogar_documento(
        id_documento=id_documento,
        entrada=entrada,
        usuario=operador,
        ip_origem=extrair_ip_origem(request),
    )


app = FastAPI(
    title="SGA-Edu | Histórico Escolar e Declarações com QR Code (SGA-30)",
    version="1.0.0",
)
app.include_router(router)
