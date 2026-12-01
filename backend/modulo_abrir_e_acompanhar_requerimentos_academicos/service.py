"""Regras de negócio para abertura, acompanhamento e despacho de requerimentos."""

from datetime import datetime, timezone
from typing import Dict, List, Optional, Set
from fastapi import HTTPException, status

from .audit_service import AuditService
from .repository import RequerimentoRepository
from .schemas import (
    AnexoCreate,
    AnexoResponse,
    DespachoUpdate,
    RequerimentoCreate,
    RequerimentoResponse,
    StatusRequerimento,
    TramitacaoResponse,
)
from .security import PAPEIS_ANALISE, UsuarioAutenticado, exigir_papel_analise

CONTENT_TYPES_PERMITIDOS: Set[str] = {
    "application/pdf",
    "image/png",
    "image/jpeg",
}
TAMANHO_MAXIMO_ANEXO_BYTES = 5 * 1024 * 1024  # 5 MB

TRANSICOES_VALIDAS: Dict[StatusRequerimento, Set[StatusRequerimento]] = {
    StatusRequerimento.ABERTO: {
        StatusRequerimento.EM_ANALISE,
        StatusRequerimento.EM_EXIGENCIA,
        StatusRequerimento.DEFERIDO,
        StatusRequerimento.INDEFERIDO,
    },
    StatusRequerimento.EM_ANALISE: {
        StatusRequerimento.EM_EXIGENCIA,
        StatusRequerimento.DEFERIDO,
        StatusRequerimento.INDEFERIDO,
    },
    StatusRequerimento.EM_EXIGENCIA: {
        StatusRequerimento.EM_ANALISE,
        StatusRequerimento.DEFERIDO,
        StatusRequerimento.INDEFERIDO,
    },
    StatusRequerimento.DEFERIDO: set(),
    StatusRequerimento.INDEFERIDO: set(),
}


class RequerimentoService:
    """Orquestra o ciclo de vida dos requerimentos acadêmicos."""

    def __init__(
        self,
        repository: RequerimentoRepository,
        audit_service: AuditService,
    ) -> None:
        self._repo = repository
        self._audit = audit_service

    def _validar_anexos(self, anexos: List[AnexoCreate]) -> List[AnexoResponse]:
        """Valida formato e tamanho dos anexos antes de persistir o protocolo."""
        resultado: List[AnexoResponse] = []
        for anexo in anexos:
            if anexo.content_type not in CONTENT_TYPES_PERMITIDOS:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Formato de anexo não suportado: {anexo.content_type}.",
                )
            if anexo.tamanho_bytes > TAMANHO_MAXIMO_ANEXO_BYTES:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Anexo '{anexo.nome_arquivo}' excede o limite de 5 MB.",
                )
            resultado.append(
                AnexoResponse(
                    id=self._repo.novo_id(),
                    nome_arquivo=anexo.nome_arquivo,
                    content_type=anexo.content_type,
                    tamanho_bytes=anexo.tamanho_bytes,
                )
            )
        return resultado

    def abrir_requerimento(
        self,
        payload: RequerimentoCreate,
        usuario: UsuarioAutenticado,
    ) -> RequerimentoResponse:
        """Registra um novo requerimento acadêmico com protocolo único."""
        if usuario.papel != "discente":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Apenas discentes podem abrir requerimentos acadêmicos.",
            )

        anexos_validados = self._validar_anexos(payload.anexos)
        agora = datetime.now(timezone.utc)
        protocolo = self._repo.gerar_protocolo()

        tramitacao_inicial = TramitacaoResponse(
            id=self._repo.novo_id(),
            status_anterior=None,
            status_novo=StatusRequerimento.ABERTO,
            despacho="Requerimento aberto pelo discente.",
            responsavel_id=usuario.id,
            responsavel_papel=usuario.papel,
            registrado_em=agora,
        )

        requerimento = RequerimentoResponse(
            id=self._repo.novo_id(),
            protocolo=protocolo,
            discente_id=usuario.id,
            tipo=payload.tipo,
            justificativa=payload.justificativa.strip(),
            status=StatusRequerimento.ABERTO,
            anexos=anexos_validados,
            tramitacoes=[tramitacao_inicial],
            criado_em=agora,
            atualizado_em=agora,
        )

        self._repo.salvar(requerimento)
        self._audit.registrar(
            acao="REQUERIMENTO_ABERTO",
            usuario_id=usuario.id,
            papel=usuario.papel,
            protocolo=protocolo,
            detalhes={"tipo": payload.tipo.value},
        )
        return requerimento

    def listar_requerimentos(
        self,
        usuario: UsuarioAutenticado,
        status_filtro: Optional[StatusRequerimento] = None,
    ) -> List[RequerimentoResponse]:
        """Lista requerimentos respeitando o escopo RBAC do usuário."""
        discente_id = None if usuario.papel in PAPEIS_ANALISE else usuario.id
        return self._repo.listar(discente_id=discente_id, status_filtro=status_filtro)

    def consultar_protocolo(
        self,
        protocolo: str,
        usuario: UsuarioAutenticado,
    ) -> RequerimentoResponse:
        """Consulta um protocolo específico validando posse ou papel de análise."""
        requerimento = self._repo.buscar_por_protocolo(protocolo)
        if requerimento is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Protocolo não encontrado.",
            )

        if usuario.papel not in PAPEIS_ANALISE and requerimento.discente_id != usuario.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Acesso negado ao protocolo informado.",
            )

        self._audit.registrar(
            acao="REQUERIMENTO_CONSULTADO",
            usuario_id=usuario.id,
            papel=usuario.papel,
            protocolo=protocolo,
        )
        return requerimento

    def registrar_despacho(
        self,
        protocolo: str,
        payload: DespachoUpdate,
        usuario: UsuarioAutenticado,
    ) -> RequerimentoResponse:
        """Atualiza o status e registra despacho com validação de máquina de estados."""
        exigir_papel_analise(usuario)

        requerimento = self._repo.buscar_por_protocolo(protocolo)
        if requerimento is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Protocolo não encontrado.",
            )

        permitidos = TRANSICOES_VALIDAS.get(requerimento.status, set())
        if payload.novo_status not in permitidos:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Transição inválida de {requerimento.status.value} para {payload.novo_status.value}.",
            )

        agora = datetime.now(timezone.utc)
        nova_tramitacao = TramitacaoResponse(
            id=self._repo.novo_id(),
            status_anterior=requerimento.status,
            status_novo=payload.novo_status,
            despacho=payload.despacho.strip(),
            responsavel_id=usuario.id,
            responsavel_papel=usuario.papel,
            registrado_em=agora,
        )

        atualizado = requerimento.model_copy(
            update={
                "status": payload.novo_status,
                "tramitacoes": [*requerimento.tramitacoes, nova_tramitacao],
                "atualizado_em": agora,
            }
        )
        self._repo.salvar(atualizado)

        self._audit.registrar(
            acao="REQUERIMENTO_DESPACHADO",
            usuario_id=usuario.id,
            papel=usuario.papel,
            protocolo=protocolo,
            detalhes={
                "status_anterior": requerimento.status.value,
                "status_novo": payload.novo_status.value,
            },
        )
        return atualizado
