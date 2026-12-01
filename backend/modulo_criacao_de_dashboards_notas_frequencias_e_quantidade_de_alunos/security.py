"""Autenticação Bearer HMAC-SHA256 e controle de acesso RBAC multi-perfil para Dashboards Acadêmicos."""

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
    from .repository import DashboardsRepository, get_repository
    from .schemas import (
        AcaoAuditoriaDashboardEnum,
        EscopoVisibilidadeEnum,
        PERFIL_ALUNO_ID,
        PERFIL_PROFESSOR_ID,
        PERFIS_INSTITUCIONAIS,
    )
except ImportError:
    from audit_service import extrair_ip_origem
    from repository import DashboardsRepository, get_repository
    from schemas import (
        AcaoAuditoriaDashboardEnum,
        EscopoVisibilidadeEnum,
        PERFIL_ALUNO_ID,
        PERFIL_PROFESSOR_ID,
        PERFIS_INSTITUCIONAIS,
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
    """Identidade autenticada e vínculos RBAC resolvidos diretamente da base."""

    usuario_id: int
    login: str
    perfil_id: int
    perfil_nome: str
    status_conta: int
    aluno_matricula: Optional[int] = None
    aluno_status_academico: Optional[str] = None
    professor_id: Optional[int] = None
    cursos_coordenados_ids: tuple[int, ...] = ()
    turmas_docente_ids: tuple[int, ...] = ()
    cursos_docente_ids: tuple[int, ...] = ()
    disciplinas_docente_ids: tuple[int, ...] = ()
    turmas_coordenacao_ids: tuple[int, ...] = ()
    disciplinas_coordenacao_ids: tuple[int, ...] = ()
    turmas_aluno_ids: tuple[int, ...] = ()
    disciplinas_aluno_ids: tuple[int, ...] = ()

    @property
    def eh_institucional(self) -> bool:
        return self.perfil_id in PERFIS_INSTITUCIONAIS

    @property
    def eh_coordenador(self) -> bool:
        return self.perfil_id == PERFIL_PROFESSOR_ID and len(self.cursos_coordenados_ids) > 0

    @property
    def eh_professor(self) -> bool:
        return self.perfil_id == PERFIL_PROFESSOR_ID

    @property
    def eh_aluno(self) -> bool:
        return self.perfil_id == PERFIL_ALUNO_ID


@dataclass(frozen=True)
class EscopoResolvido:
    """Restrições efetivas de visibilidade derivadas do perfil RBAC."""

    escopo: EscopoVisibilidadeEnum
    aluno_matricula_restrita: Optional[int] = None
    professor_id_restrito: Optional[int] = None
    cursos_permitidos_ids: Optional[tuple[int, ...]] = None
    turmas_permitidas_ids: Optional[tuple[int, ...]] = None


def require_usuario_autenticado(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    repo: DashboardsRepository = Depends(get_repository),
) -> UsuarioAutenticado:
    """Valida token Bearer e conta ativa, retornando o contexto RBAC completo."""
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
        aluno_status_academico=usuario.get("aluno_status_academico"),
        professor_id=usuario["professor_id"],
        cursos_coordenados_ids=tuple(usuario["cursos_coordenados_ids"]),
        turmas_docente_ids=tuple(usuario["turmas_docente_ids"]),
        cursos_docente_ids=tuple(usuario["cursos_docente_ids"]),
        disciplinas_docente_ids=tuple(usuario["disciplinas_docente_ids"]),
        turmas_coordenacao_ids=tuple(usuario["turmas_coordenacao_ids"]),
        disciplinas_coordenacao_ids=tuple(usuario["disciplinas_coordenacao_ids"]),
        turmas_aluno_ids=tuple(usuario["turmas_aluno_ids"]),
        disciplinas_aluno_ids=tuple(usuario["disciplinas_aluno_ids"]),
    )


def negar_acesso_com_auditoria(
    *,
    repo: DashboardsRepository,
    usuario: UsuarioAutenticado,
    ip_origem: str,
    detalhe: str,
    painel: str,
    registro_id: Optional[str] = None,
    filtros_tentados: Optional[dict[str, Any]] = None,
) -> None:
    """Registra tentativa de acesso negada em LogAuditoriaSistema e lança HTTP 403."""
    repo.registrar_auditoria(
        usuario_id=usuario.usuario_id,
        acao=AcaoAuditoriaDashboardEnum.ACESSO_NEGADO_RBAC.value,
        ip_origem=ip_origem,
        id_registro_afetado=registro_id,
        dados_novos={
            "perfil": usuario.perfil_nome,
            "painel": painel,
            "motivo": detalhe,
            "filtros_tentados": filtros_tentados or {},
        },
    )
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detalhe)


def require_secretaria_ou_admin(
    request: Request,
    usuario: UsuarioAutenticado = Depends(require_usuario_autenticado),
    repo: DashboardsRepository = Depends(get_repository),
) -> UsuarioAutenticado:
    """Exige perfil Secretaria ou Admin para consulta da trilha de auditoria."""
    if not usuario.eh_institucional:
        negar_acesso_com_auditoria(
            repo=repo,
            usuario=usuario,
            ip_origem=extrair_ip_origem(request),
            detalhe="Acesso restrito aos perfis Secretaria e Admin.",
            painel="auditoria",
        )
    return usuario


def resolver_escopo_e_validar_filtros(
    *,
    usuario: UsuarioAutenticado,
    repo: DashboardsRepository,
    ip_origem: str,
    painel: str,
    permitir_discente: bool,
    curso_id: Optional[int],
    disciplina_id: Optional[int],
    turma_id: Optional[int],
    turno: Optional[str],
    situacao_academica: Optional[str],
) -> EscopoResolvido:
    """Resolve o escopo RBAC do usuário e bloqueia com auditoria qualquer filtro fora de alçada."""
    filtros_tentados = {
        "curso_id": curso_id,
        "disciplina_id": disciplina_id,
        "turma_id": turma_id,
        "turno": turno,
        "situacao_academica": situacao_academica,
    }

    if usuario.eh_institucional:
        return EscopoResolvido(escopo=EscopoVisibilidadeEnum.INSTITUCIONAL)

    if usuario.eh_coordenador:
        cursos_permitidos = tuple(sorted(set(usuario.cursos_coordenados_ids) | set(usuario.cursos_docente_ids)))
        turmas_permitidas = tuple(sorted(set(usuario.turmas_coordenacao_ids) | set(usuario.turmas_docente_ids)))
        disciplinas_permitidas = set(usuario.disciplinas_coordenacao_ids) | set(usuario.disciplinas_docente_ids)

        if curso_id is not None and curso_id not in cursos_permitidos:
            negar_acesso_com_auditoria(
                repo=repo,
                usuario=usuario,
                ip_origem=ip_origem,
                detalhe="Coordenação só possui acesso a cursos sob sua alçada.",
                painel=painel,
                registro_id=f"curso:{curso_id}",
                filtros_tentados=filtros_tentados,
            )
        if turma_id is not None and turma_id not in turmas_permitidas:
            negar_acesso_com_auditoria(
                repo=repo,
                usuario=usuario,
                ip_origem=ip_origem,
                detalhe="Coordenação só possui acesso a turmas vinculadas aos cursos sob sua alçada.",
                painel=painel,
                registro_id=f"turma:{turma_id}",
                filtros_tentados=filtros_tentados,
            )
        if disciplina_id is not None and disciplina_id not in disciplinas_permitidas:
            negar_acesso_com_auditoria(
                repo=repo,
                usuario=usuario,
                ip_origem=ip_origem,
                detalhe="Coordenação só possui acesso a disciplinas vinculadas aos cursos sob sua alçada.",
                painel=painel,
                registro_id=f"disciplina:{disciplina_id}",
                filtros_tentados=filtros_tentados,
            )
        return EscopoResolvido(
            escopo=EscopoVisibilidadeEnum.COORDENACAO,
            professor_id_restrito=usuario.professor_id,
            cursos_permitidos_ids=cursos_permitidos,
            turmas_permitidas_ids=turmas_permitidas,
        )

    if usuario.eh_professor:
        if usuario.professor_id is None:
            negar_acesso_com_auditoria(
                repo=repo,
                usuario=usuario,
                ip_origem=ip_origem,
                detalhe="Usuário com perfil Professor sem cadastro docente vinculado.",
                painel=painel,
                filtros_tentados=filtros_tentados,
            )
        if turma_id is not None and turma_id not in usuario.turmas_docente_ids:
            negar_acesso_com_auditoria(
                repo=repo,
                usuario=usuario,
                ip_origem=ip_origem,
                detalhe="Docentes só podem consultar indicadores das turmas sob sua responsabilidade.",
                painel=painel,
                registro_id=f"turma:{turma_id}",
                filtros_tentados=filtros_tentados,
            )
        if curso_id is not None and curso_id not in usuario.cursos_docente_ids:
            negar_acesso_com_auditoria(
                repo=repo,
                usuario=usuario,
                ip_origem=ip_origem,
                detalhe="Docentes só podem filtrar cursos vinculados às suas turmas alocadas.",
                painel=painel,
                registro_id=f"curso:{curso_id}",
                filtros_tentados=filtros_tentados,
            )
        if disciplina_id is not None and disciplina_id not in usuario.disciplinas_docente_ids:
            negar_acesso_com_auditoria(
                repo=repo,
                usuario=usuario,
                ip_origem=ip_origem,
                detalhe="Docentes só podem filtrar disciplinas vinculadas às suas turmas alocadas.",
                painel=painel,
                registro_id=f"disciplina:{disciplina_id}",
                filtros_tentados=filtros_tentados,
            )
        return EscopoResolvido(
            escopo=EscopoVisibilidadeEnum.DOCENTE,
            professor_id_restrito=usuario.professor_id,
            turmas_permitidas_ids=usuario.turmas_docente_ids,
        )

    if usuario.eh_aluno:
        if not permitir_discente:
            negar_acesso_com_auditoria(
                repo=repo,
                usuario=usuario,
                ip_origem=ip_origem,
                detalhe="Discentes não possuem permissão para consultar o painel de quantidade de alunos.",
                painel=painel,
                filtros_tentados=filtros_tentados,
            )
        if usuario.aluno_matricula is None:
            negar_acesso_com_auditoria(
                repo=repo,
                usuario=usuario,
                ip_origem=ip_origem,
                detalhe="Usuário com perfil Aluno sem matrícula discente vinculada.",
                painel=painel,
                filtros_tentados=filtros_tentados,
            )
        if curso_id is not None or turno is not None or situacao_academica is not None:
            negar_acesso_com_auditoria(
                repo=repo,
                usuario=usuario,
                ip_origem=ip_origem,
                detalhe="Discentes não podem aplicar filtros administrativos institucionais nos dashboards.",
                painel=painel,
                filtros_tentados=filtros_tentados,
            )
        if turma_id is not None and turma_id not in usuario.turmas_aluno_ids:
            negar_acesso_com_auditoria(
                repo=repo,
                usuario=usuario,
                ip_origem=ip_origem,
                detalhe="Discentes só podem consultar indicadores das turmas em que estão matriculados.",
                painel=painel,
                registro_id=f"turma:{turma_id}",
                filtros_tentados=filtros_tentados,
            )
        if disciplina_id is not None and disciplina_id not in usuario.disciplinas_aluno_ids:
            negar_acesso_com_auditoria(
                repo=repo,
                usuario=usuario,
                ip_origem=ip_origem,
                detalhe="Discentes só podem consultar indicadores das disciplinas em que estão matriculados.",
                painel=painel,
                registro_id=f"disciplina:{disciplina_id}",
                filtros_tentados=filtros_tentados,
            )
        return EscopoResolvido(
            escopo=EscopoVisibilidadeEnum.DISCENTE,
            aluno_matricula_restrita=usuario.aluno_matricula,
        )

    negar_acesso_com_auditoria(
        repo=repo,
        usuario=usuario,
        ip_origem=ip_origem,
        detalhe="Perfil sem permissão para acessar os dashboards acadêmicos.",
        painel=painel,
        filtros_tentados=filtros_tentados,
    )
    raise AssertionError("unreachable")
