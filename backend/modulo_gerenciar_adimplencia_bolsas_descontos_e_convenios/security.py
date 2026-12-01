"""Autenticação Bearer HMAC-SHA256 e matriz RBAC multi-perfil para Adimplência e Benefícios (SGA-37)."""

import base64
from dataclasses import dataclass
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Any, Optional
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

try:
    from .audit_service import extrair_ip_origem
    from .repository import AdimplenciaBeneficiosRepository, get_repository
    from .schemas import (
        AcaoAuditoriaFinanceiraEnum,
        PERFIL_ALUNO_ID,
        PERFIL_SECRETARIA_ID,
        PERFIS_CONSULTA_ELEGIBILIDADE,
        PERFIS_GESTAO_FINANCEIRA,
    )
except ImportError:
    from audit_service import extrair_ip_origem
    from repository import AdimplenciaBeneficiosRepository, get_repository
    from schemas import (
        AcaoAuditoriaFinanceiraEnum,
        PERFIL_ALUNO_ID,
        PERFIL_SECRETARIA_ID,
        PERFIS_CONSULTA_ELEGIBILIDADE,
        PERFIS_GESTAO_FINANCEIRA,
    )

_EPHEMERAL_SECRET = secrets.token_hex(32)
_bearer_scheme = HTTPBearer(auto_error=False)


def _obter_segredo_sessao() -> bytes:
    segredo = os.getenv("SGA_SESSION_SECRET") or _EPHEMERAL_SECRET
    return segredo.encode("utf-8")


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(texto: str) -> bytes:
    padding = "=" * (-len(texto) % 4)
    return base64.urlsafe_b64decode((texto + padding).encode("ascii"))


def criar_token_sessao(usuario_id: int, perfil_id: int, ttl_segundos: int = 3600) -> str:
    """Emite token Bearer assinado via HMAC-SHA256 com expiração explícita."""
    payload = {
        "uid": int(usuario_id),
        "pid": int(perfil_id),
        "exp": int(time.time()) + ttl_segundos,
    }
    corpo = _b64url_encode(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    assinatura = hmac.new(
        _obter_segredo_sessao(), corpo.encode("ascii"), hashlib.sha256
    ).digest()
    return f"{corpo}.{_b64url_encode(assinatura)}"


def decodificar_token_sessao(token: str) -> Optional[dict[str, Any]]:
    """Valida assinatura HMAC-SHA256 e expiração do token Bearer."""
    try:
        corpo, assinatura_b64 = token.strip().split(".", 1)
        esperada = hmac.new(
            _obter_segredo_sessao(), corpo.encode("ascii"), hashlib.sha256
        ).digest()
        recebida = _b64url_decode(assinatura_b64)
        if not hmac.compare_digest(esperada, recebida):
            return None
        payload = json.loads(_b64url_decode(corpo).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


@dataclass(frozen=True)
class UsuarioAutenticado:
    """Identidade autenticada e vínculos RBAC resolvidos diretamente da base."""

    usuario_id: int
    login: str
    perfil_id: int
    perfil_nome: str
    status_conta: int
    aluno_matricula: Optional[int] = None

    @property
    def eh_gestor_financeiro(self) -> bool:
        return self.perfil_id in PERFIS_GESTAO_FINANCEIRA

    @property
    def eh_secretaria(self) -> bool:
        return self.perfil_id == PERFIL_SECRETARIA_ID

    @property
    def pode_consultar_elegibilidade_geral(self) -> bool:
        return self.perfil_id in PERFIS_CONSULTA_ELEGIBILIDADE

    @property
    def eh_aluno(self) -> bool:
        return self.perfil_id == PERFIL_ALUNO_ID


def require_usuario_autenticado(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    repo: AdimplenciaBeneficiosRepository = Depends(get_repository),
) -> UsuarioAutenticado:
    """Valida token Bearer e conta ativa, retornando o contexto RBAC completo."""
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autenticação obrigatória ou token inválido.",
        )

    payload = decodificar_token_sessao(credentials.credentials)
    if not payload or "uid" not in payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autenticação obrigatória ou token inválido.",
        )

    usuario = repo.buscar_usuario_por_id(int(payload["uid"]))
    if usuario is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autenticação obrigatória ou token inválido.",
        )

    if int(usuario["statusCONTA"]) != 1:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Conta de usuário inativa ou suspensa.",
        )

    return UsuarioAutenticado(
        usuario_id=int(usuario["id_usuario"]),
        login=str(usuario["login"]),
        perfil_id=int(usuario["perfil_RBAC"]),
        perfil_nome=str(usuario["nome_perfil"]),
        status_conta=int(usuario["statusCONTA"]),
        aluno_matricula=(
            int(usuario["aluno_matricula"])
            if usuario.get("aluno_matricula") is not None
            else None
        ),
    )


def negar_acesso_com_auditoria(
    *,
    repo: AdimplenciaBeneficiosRepository,
    usuario: UsuarioAutenticado,
    ip_origem: str,
    detalhe: str,
    recurso: str,
    registro_id: Optional[str] = None,
) -> None:
    """Registra tentativa de acesso bloqueada por RBAC na trilha imutável e lança HTTP 403."""
    repo.registrar_auditoria(
        usuario_id=usuario.usuario_id,
        acao=AcaoAuditoriaFinanceiraEnum.ACESSO_NEGADO_RBAC.value,
        ip_origem=ip_origem,
        id_registro_afetado=registro_id,
        dados_novos={
            "perfil": usuario.perfil_nome,
            "recurso": recurso,
            "motivo": detalhe,
        },
    )
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detalhe)


def require_gestao_financeira(
    request: Request,
    usuario: UsuarioAutenticado = Depends(require_usuario_autenticado),
    repo: AdimplenciaBeneficiosRepository = Depends(get_repository),
) -> UsuarioAutenticado:
    """Exige perfil Financeiro (4) ou Admin (5)."""
    if not usuario.eh_gestor_financeiro:
        negar_acesso_com_auditoria(
            repo=repo,
            usuario=usuario,
            ip_origem=extrair_ip_origem(request),
            detalhe="Acesso restrito aos perfis Financeiro e Admin.",
            recurso=f"{request.method} {request.url.path}",
        )
    return usuario


def require_aluno(
    request: Request,
    usuario: UsuarioAutenticado = Depends(require_usuario_autenticado),
    repo: AdimplenciaBeneficiosRepository = Depends(get_repository),
) -> UsuarioAutenticado:
    """Exige perfil Aluno (1) com matrícula vinculada."""
    if not usuario.eh_aluno or usuario.aluno_matricula is None:
        negar_acesso_com_auditoria(
            repo=repo,
            usuario=usuario,
            ip_origem=extrair_ip_origem(request),
            detalhe="Acesso exclusivo para discentes autenticados com matrícula vinculada.",
            recurso=f"{request.method} {request.url.path}",
        )
    return usuario


def verificar_leitura_contrato_ou_proprio(
    *,
    usuario: UsuarioAutenticado,
    repo: AdimplenciaBeneficiosRepository,
    contrato: Optional[dict[str, Any]],
    id_contrato: int,
    ip_origem: str,
    recurso: str,
) -> dict[str, Any]:
    """Autoriza Financeiro/Admin ou o Aluno exclusivamente se for titular do contrato."""
    if usuario.eh_gestor_financeiro:
        if contrato is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Contrato financeiro não encontrado.",
            )
        return contrato

    if usuario.eh_aluno:
        if (
            usuario.aluno_matricula is None
            or contrato is None
            or int(contrato["aluno_matricula"]) != usuario.aluno_matricula
        ):
            negar_acesso_com_auditoria(
                repo=repo,
                usuario=usuario,
                ip_origem=ip_origem,
                detalhe="Acesso negado: discentes só podem consultar os próprios contratos financeiros.",
                recurso=recurso,
                registro_id=f"contrato:{id_contrato}",
            )
        assert contrato is not None
        return contrato

    negar_acesso_com_auditoria(
        repo=repo,
        usuario=usuario,
        ip_origem=ip_origem,
        detalhe="Perfil sem permissão para consultar detalhes contratuais financeiros.",
        recurso=recurso,
        registro_id=f"contrato:{id_contrato}",
    )
    raise AssertionError("unreachable")


def verificar_consulta_elegibilidade(
    *,
    usuario: UsuarioAutenticado,
    repo: AdimplenciaBeneficiosRepository,
    aluno_matricula: int,
    ip_origem: str,
    recurso: str,
) -> None:
    """Autoriza Financeiro/Admin/Secretaria ou o próprio Aluno (sem vazar existência de terceiros)."""
    if usuario.pode_consultar_elegibilidade_geral:
        return

    if usuario.eh_aluno and usuario.aluno_matricula == aluno_matricula:
        return

    detalhe = (
        "Acesso negado: discentes só podem consultar a própria elegibilidade financeira."
        if usuario.eh_aluno
        else "Perfil sem permissão para consultar elegibilidade financeira."
    )
    negar_acesso_com_auditoria(
        repo=repo,
        usuario=usuario,
        ip_origem=ip_origem,
        detalhe=detalhe,
        recurso=recurso,
        registro_id=f"aluno:{aluno_matricula}",
    )
