from enum import Enum
from typing import Optional

from fastapi import Header, HTTPException, status
from pydantic import BaseModel

from .repository import DesempenhoRepository


class PerfilUsuario(str, Enum):
    ESTUDANTE = "ESTUDANTE"
    DOCENTE = "DOCENTE"
    COORDENACAO = "COORDENACAO"
    ADMIN = "ADMIN"


class UsuarioAutenticado(BaseModel):
    user_id: str
    perfil: PerfilUsuario


def obter_usuario_atual(
    x_user_id: Optional[str] = Header(default=None),
    x_user_role: Optional[str] = Header(default=None),
) -> UsuarioAutenticado:
    if not x_user_id or not x_user_role:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autenticação necessária para consultar dados acadêmicos.",
        )
    try:
        perfil = PerfilUsuario(x_user_role.upper())
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Perfil de usuário inválido.",
        ) from exc
    return UsuarioAutenticado(user_id=x_user_id, perfil=perfil)


def verificar_permissao_consulta(
    usuario: UsuarioAutenticado,
    estudante_id: str,
    repository: DesempenhoRepository,
) -> None:
    if usuario.perfil in (PerfilUsuario.COORDENACAO, PerfilUsuario.ADMIN):
        return
    if usuario.perfil == PerfilUsuario.ESTUDANTE:
        if usuario.user_id != estudante_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Estudante só pode consultar o próprio desempenho acadêmico.",
            )
        return
    if usuario.perfil == PerfilUsuario.DOCENTE:
        if not repository.docente_possui_vinculo(usuario.user_id, estudante_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Docente sem vínculo com o estudante informado.",
            )
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Perfil sem permissão para consultar dados acadêmicos.",
    )
