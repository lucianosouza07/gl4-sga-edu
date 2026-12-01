"""Adaptador de gateway financeiro para boleto, Pix e cartão."""

from datetime import datetime, timedelta, timezone
from typing import Tuple
import uuid

from .schemas import (
    DadosPagamentoBoleto,
    DadosPagamentoCartao,
    DadosPagamentoPix,
    DadosPagamentoResponse,
    EmitirCobrancaRequest,
    ModalidadeCobranca,
    StatusCobranca,
)


class GatewayIndisponivelError(Exception):
    """Erro lançado quando o gateway financeiro está indisponível."""


class GatewayFinanceiroAdapter:
    """Abstrai a comunicação com o gateway bancário/pagamentos."""

    def emitir_cobranca(
        self, payload: EmitirCobrancaRequest
    ) -> Tuple[str, StatusCobranca, DadosPagamentoResponse]:
        transacao_id = f"gw_{uuid.uuid4().hex[:12]}"

        if payload.modalidade == ModalidadeCobranca.BOLETO:
            dados = DadosPagamentoResponse(
                boleto=DadosPagamentoBoleto(
                    codigo_barras="34191790010104351004791020150008291070026000",
                    linha_digitavel="34191.79001 01043.510047 91020.150008 2 91070026000",
                    url_boleto=f"https://gateway.sga-edu.local/boletos/{transacao_id}.pdf",
                )
            )
            return transacao_id, StatusCobranca.PENDENTE, dados

        if payload.modalidade == ModalidadeCobranca.PIX:
            expira = datetime.now(timezone.utc) + timedelta(hours=24)
            dados = DadosPagamentoResponse(
                pix=DadosPagamentoPix(
                    chave_copia_cola=f"00020126580014br.gov.bcb.pix0136{transacao_id}5204000053039865802BR",
                    qr_code=f"data:image/png;base64,QR_{transacao_id}",
                    expira_em=expira,
                )
            )
            return transacao_id, StatusCobranca.PENDENTE, dados

        # Modalidade CARTAO
        assert payload.dados_cartao is not None
        if payload.dados_cartao.token_cartao.startswith("recusar"):
            dados = DadosPagamentoResponse(
                cartao=DadosPagamentoCartao(
                    autorizacao_id=None,
                    bandeira=payload.dados_cartao.bandeira,
                    motivo_recusa="Transação não autorizada pela operadora do cartão.",
                )
            )
            return transacao_id, StatusCobranca.RECUSADA, dados

        dados = DadosPagamentoResponse(
            cartao=DadosPagamentoCartao(
                autorizacao_id=f"auth_{uuid.uuid4().hex[:8]}",
                bandeira=payload.dados_cartao.bandeira,
                motivo_recusa=None,
            )
        )
        return transacao_id, StatusCobranca.PENDENTE, dados
