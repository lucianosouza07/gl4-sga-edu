"""Autenticação Bearer HMAC-SHA256 e guardiões RBAC multi-perfil para o módulo SGA-30."""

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
    from .repository import DocumentoDiscenteRepository, get_repository
    from .schemas import (
        PERFIS_ADMINISTRATIVOS_DOC,
        PERFIL_ALUNO_ID,
        PERFIL_PROFESSOR_ID,
    )
except ImportError:
    from audit_service import extrair_ip_origem
    from repository import DocumentoDiscenteRepository, get_repository
    from schemas import (
        PERFIS_ADMINISTRATIVOS_DOC,
        PERFIL_ALUNO_ID,
        PERFIL_PROFESSOR_ID,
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
    """Emite token Bearer assinado via HMAC-SHA256 com validade explícita."""
    payload = {
        "uid": int(usuario_id),
        "pid": int(perfil_id),
        "exp": int(time.time()) + ttl_segundos,
    }
    corpo = _b64url_encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    assinatura = hmac.new(_obter_segredo_sessao(), corpo.encode("ascii"), hashlib.sha256).digest()
    return f"{corpo}.{_b64url_encode(assinatura)}"


def decodificar_token_sessao(token: str) -> Optional[dict[str, Any]]:
    """Valida assinatura HMAC-SHA256 e expiração do token, retornando o payload ou None."""
    try:
        corpo, assinatura_b64 = token.strip().split(".", 1)
        esperada = hmac.new(_obter_segredo_sessao(), corpo.encode("ascii"), hashlib.sha256).digest()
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
    """Identidade autenticada e contexto RBAC resolvido a partir da base."""

    usuario_id: int
    login: str
    perfil_id: int
    perfil_nome: str
    status_conta: int
    aluno_matricula: Optional[int] = None
    professor_id: Optional[int] = None
    cursos_coordenados_ids: tuple[int, ...] = ()

    @property
    def eh_administrativo(self) -> bool:
        return self.perfil_id in PERFIS_ADMINISTRATIVOS_DOC

    @property
    def eh_aluno(self) -> bool:
        return self.perfil_id == PERFIL_ALUNO_ID

    @property
    def eh_coordenador(self) -> bool:
        return self.perfil_id == PERFIL_PROFESSOR_ID and len(self.cursos_coordenados_ids) > 0


def require_usuario_autenticado(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    repo: DocumentoDiscenteRepository = Depends(get_repository),
) -> UsuarioAutenticado:
    """Valida token Bearer e conta ativa, retornando o contexto completo do usuário."""
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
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
        aluno_matricula=usuario["aluno_matricula"],
        professor_id=usuario["professor_id"],
        cursos_coordenados_ids=tuple(usuario["cursos_coordenados_ids"]),
    )


def require_secretaria_ou_admin(
    request: Request,
    usuario: UsuarioAutenticado = Depends(require_usuario_autenticado),
    repo: DocumentoDiscenteRepository = Depends(get_repository),
) -> UsuarioAutenticado:
    """Exige perfil Secretaria ou Admin, auditando tentativas não autorizadas."""
    if not usuario.eh_administrativo:
        repo.registrar_auditoria(
            usuario_id=usuario.usuario_id,
            entidade_afetada="DocumentoAcademico",
            id_registro_afetado=None,
            acao="ACESSO_NEGADO_RBAC",
            ip_origem=extrair_ip_origem(request),
            dados_novos={
                "perfil": usuario.perfil_nome,
                "rota": str(request.url.path),
                "motivo": "Operação restrita aos perfis Secretaria e Admin.",
            },
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso restrito aos perfis Secretaria e Admin.",
        )
    return usuario


def negar_acesso_com_auditoria(
    *,
    repo: DocumentoDiscenteRepository,
    usuario: UsuarioAutenticado,
    ip_origem: str,
    detalhe: str,
    registro_id: Optional[str] = None,
    acao_tentada: str = "OPERACAO_DOCUMENTO",
) -> None:
    """Registra tentativa negada na trilha imutável de auditoria e lança HTTP 403."""
    repo.registrar_auditoria(
        usuario_id=usuario.usuario_id,
        entidade_afetada="DocumentoAcademico",
        id_registro_afetado=registro_id,
        acao="ACESSO_NEGADO_RBAC",
        ip_origem=ip_origem,
        dados_novos={
            "perfil": usuario.perfil_nome,
            "acao_tentada": acao_tentada,
            "motivo": detalhe,
        },
    )
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detalhe)


def resolver_matricula_autorizada(
    *,
    usuario: UsuarioAutenticado,
    aluno_matricula_solicitada: Optional[int],
    repo: DocumentoDiscenteRepository,
    ip_origem: str,
    acao_tentada: str,
) -> int:
    """Resolve a matrícula alvo e valida autorização RBAC (Aluno próprio, Coordenador, Secretaria ou Admin)."""
    if usuario.eh_aluno:
        if usuario.aluno_matricula is None:
            negar_acesso_com_auditoria(
                repo=repo,
                usuario=usuario,
                ip_origem=ip_origem,
                detalhe="Usuário com perfil Aluno sem matrícula discente vinculada.",
                acao_tentada=acao_tentada,
            )
        if aluno_matricula_solicitada is not None and aluno_matricula_solicitada != usuario.aluno_matricula:
            negar_acesso_com_auditoria(
                repo=repo,
                usuario=usuario,
                ip_origem=ip_origem,
                registro_id=str(aluno_matricula_solicitada),
                detalhe="Discentes podem emitir e consultar exclusivamente seus próprios documentos.",
                acao_tentada=acao_tentada,
            )
        return int(usuario.aluno_matricula)

    if usuario.eh_administrativo:
        if aluno_matricula_solicitada is None:
            raise HTTPException(
                status_code=422,
                detail="Informe aluno_matricula para emitir documentos em perfil administrativo.",
            )
        return int(aluno_matricula_solicitada)

    if usuario.eh_coordenador:
        if aluno_matricula_solicitada is None:
            raise HTTPException(
                status_code=422,
                detail="Informe aluno_matricula para emitir documentos como Coordenação.",
            )
        aluno = repo.buscar_aluno_completo(int(aluno_matricula_solicitada))
        if aluno is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Discente não localizado para a matrícula informada.",
            )
        if aluno["curso_id"] not in usuario.cursos_coordenados_ids:
            negar_acesso_com_auditoria(
                repo=repo,
                usuario=usuario,
                ip_origem=ip_origem,
                registro_id=str(aluno_matricula_solicitada),
                detalhe="Coordenação só possui acesso a discentes vinculados aos cursos sob sua alçada.",
                acao_tentada=acao_tentada,
            )
        return int(aluno_matricula_solicitada)

    negar_acesso_com_auditoria(
        repo=repo,
        usuario=usuario,
        ip_origem=ip_origem,
        registro_id=str(aluno_matricula_solicitada) if aluno_matricula_solicitada else None,
        detalhe="Perfil sem permissão para emitir ou acessar documentos acadêmicos discentes.",
        acao_tentada=acao_tentada,
    )
    raise AssertionError("unreachable")


def verificar_permissao_sobre_documento(
    *,
    usuario: UsuarioAutenticado,
    documento: dict[str, Any],
    repo: DocumentoDiscenteRepository,
    ip_origem: str,
    acao_tentada: str,
    permitir_aluno: bool = True,
) -> None:
    """Valida se o usuário pode acessar um documento já emitido."""
    doc_id = str(documento["id_documento"])
    if usuario.eh_administrativo:
        return
    if usuario.eh_coordenador and documento.get("curso_id") in usuario.cursos_coordenados_ids:
        return
    if permitir_aluno and usuario.eh_aluno and usuario.aluno_matricula == documento["aluno_matricula"]:
        return

    negar_acesso_com_auditoria(
        repo=repo,
        usuario=usuario,
        ip_origem=ip_origem,
        registro_id=doc_id,
        detalhe="Permissão insuficiente para acessar ou operar sobre este documento acadêmico.",
        acao_tentada=acao_tentada,
    )
