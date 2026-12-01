"""Regras de negócio para geração, emissão, consulta e cancelamento de cobranças."""

from datetime import datetime, timezone
from typing import List, Optional
import uuid
from fastapi import HTTPException, status

from .audit_service import AuditService
from .gateway_adapter import GatewayFinanceiroAdapter, GatewayIndisponivelError
from .repository import CobrancaRepository
from .schemas import (
    CobrancaResponse,
    EmitirCobrancaRequest,
    ModalidadeCobranca,
    StatusCobranca,
)
from .security import UsuarioAutenticado


class CobrancaService:
    """Orquestra validações, prevenção de duplicidade, gateway e auditoria."""

    def __init__(
        self,
        repository: CobrancaRepository,
        gateway: GatewayFinanceiroAdapter,
        audit: AuditService,
    ) -> None:
        self._repo = repository
        self._gateway = gateway
        self._audit = audit

    def emitir(
        self, payload: EmitirCobrancaRequest, usuario: UsuarioAutenticado
    ) -> CobrancaResponse:
        existentes = self._repo.buscar_por_referencia(payload.referencia_id)
        for item in existentes:
            if item.status == StatusCobranca.PAGA:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Não é possível emitir cobrança: título já se encontra pago.",
                )
            if item.status == StatusCobranca.PENDENTE:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Já existe uma cobrança ativa (pendente) para esta referência.",
                )

        cobranca_id = str(uuid.uuid4())
        try:
            transacao_id, novo_status, dados_pagamento = self._gateway.emitir_cobranca(payload)
        except GatewayIndisponivelError as exc:
            self._audit.registrar(
                acao="FALHA_EMISSAO",
                cobranca_id=cobranca_id,
                usuario_id=usuario.usuario_id,
                perfil=usuario.perfil,
                detalhes=str(exc),
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Gateway financeiro temporariamente indisponível. Tente novamente.",
            ) from exc

        agora = datetime.now(timezone.utc)
        cobranca = CobrancaResponse(
            id=cobranca_id,
            referencia_id=payload.referencia_id,
            aluno_id=payload.aluno_id,
            pagador=payload.pagador,
            valor=payload.valor,
            data_vencimento=payload.data_vencimento,
            modalidade=payload.modalidade,
            status=novo_status,
            gateway_transacao_id=transacao_id,
            dados_pagamento=dados_pagamento,
            criado_em=agora,
            atualizado_em=agora,
        )
        self._repo.salvar(cobranca)
        self._audit.registrar(
            acao="EMISSAO_COBRANCA",
            cobranca_id=cobranca.id,
            usuario_id=usuario.usuario_id,
            perfil=usuario.perfil,
            detalhes=f"modalidade={payload.modalidade.value}, status={novo_status.value}",
        )
        return cobranca

    def listar(
        self,
        aluno_id: Optional[str] = None,
        referencia_id: Optional[str] = None,
        status_filtro: Optional[StatusCobranca] = None,
        modalidade: Optional[ModalidadeCobranca] = None,
    ) -> List[CobrancaResponse]:
        return self._repo.listar(
            aluno_id=aluno_id,
            referencia_id=referencia_id,
            status=status_filtro,
            modalidade=modalidade,
        )

    def obter_por_id(self, cobranca_id: str) -> CobrancaResponse:
        cobranca = self._repo.buscar_por_id(cobranca_id)
        if not cobranca:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Cobrança não encontrada.",
            )
        return cobranca

    def cancelar(
        self, cobranca_id: str, usuario: UsuarioAutenticado
    ) -> CobrancaResponse:
        cobranca = self.obter_por_id(cobranca_id)
        if cobranca.status in (StatusCobranca.PAGA, StatusCobranca.CANCELADA):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cobrança com status '{cobranca.status.value}' não pode ser cancelada.",
            )

        atualizada = cobranca.model_copy(
            update={
                "status": StatusCobranca.CANCELADA,
                "atualizado_em": datetime.now(timezone.utc),
            }
        )
        self._repo.salvar(atualizada)
        self._audit.registrar(
            acao="CANCELAMENTO_COBRANCA",
            cobranca_id=atualizada.id,
            usuario_id=usuario.usuario_id,
            perfil=usuario.perfil,
        )
        return atualizada
