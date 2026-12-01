"""Schemas Pydantic para geração, emissão e consulta de cobranças."""

from datetime import date, datetime
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field, field_validator, model_validator


class ModalidadeCobranca(str, Enum):
    BOLETO = "boleto"
    PIX = "pix"
    CARTAO = "cartao"


class StatusCobranca(str, Enum):
    PENDENTE = "pendente"
    PAGA = "paga"
    EXPIRADA = "expirada"
    CANCELADA = "cancelada"
    RECUSADA = "recusada"


class PagadorInput(BaseModel):
    nome: str = Field(..., min_length=2, max_length=150)
    documento: str = Field(..., min_length=11, max_length=18)
    email: str = Field(..., min_length=5, max_length=150)

    @field_validator("documento")
    @classmethod
    def validar_documento(cls, v: str) -> str:
        digitos = "".join(ch for ch in v if ch.isdigit())
        if len(digitos) not in (11, 14):
            raise ValueError("Documento do pagador deve conter 11 (CPF) ou 14 (CNPJ) dígitos.")
        return digitos


class DadosCartaoInput(BaseModel):
    token_cartao: str = Field(..., min_length=4)
    ultimos_digitos: str = Field(..., min_length=4, max_length=4)
    bandeira: str = Field(..., min_length=2, max_length=30)
    parcelas: int = Field(default=1, ge=1, le=12)


class EmitirCobrancaRequest(BaseModel):
    referencia_id: str = Field(..., min_length=1, max_length=80)
    aluno_id: str = Field(..., min_length=1, max_length=80)
    pagador: PagadorInput
    valor: float = Field(..., gt=0)
    data_vencimento: date
    modalidade: ModalidadeCobranca
    dados_cartao: Optional[DadosCartaoInput] = None

    @field_validator("data_vencimento")
    @classmethod
    def validar_vencimento(cls, v: date) -> date:
        if v < date.today():
            raise ValueError("A data de vencimento não pode estar no passado.")
        return v

    @model_validator(mode="after")
    def validar_dados_cartao(self) -> "EmitirCobrancaRequest":
        if self.modalidade == ModalidadeCobranca.CARTAO and self.dados_cartao is None:
            raise ValueError("dados_cartao é obrigatório para cobranças na modalidade cartão.")
        return self


class DadosPagamentoBoleto(BaseModel):
    codigo_barras: str
    linha_digitavel: str
    url_boleto: Optional[str] = None


class DadosPagamentoPix(BaseModel):
    chave_copia_cola: str
    qr_code: str
    expira_em: datetime


class DadosPagamentoCartao(BaseModel):
    autorizacao_id: Optional[str] = None
    bandeira: Optional[str] = None
    motivo_recusa: Optional[str] = None


class DadosPagamentoResponse(BaseModel):
    boleto: Optional[DadosPagamentoBoleto] = None
    pix: Optional[DadosPagamentoPix] = None
    cartao: Optional[DadosPagamentoCartao] = None


class CobrancaResponse(BaseModel):
    id: str
    referencia_id: str
    aluno_id: str
    pagador: PagadorInput
    valor: float
    data_vencimento: date
    modalidade: ModalidadeCobranca
    status: StatusCobranca
    gateway_transacao_id: str
    dados_pagamento: DadosPagamentoResponse
    criado_em: datetime
    atualizado_em: datetime
