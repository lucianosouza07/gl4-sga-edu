import unicodedata
from datetime import datetime, timezone
from typing import Dict, List, Optional, Set, Tuple
from uuid import uuid4

from fastapi import HTTPException, status

try:
    from schemas import (
        AcaoAuditoriaComunicado,
        AuditoriaComunicadoResponse,
        ComunicadoCreate,
        ComunicadoResponse,
        ComunicadoUpdate,
        PerfilUsuario,
        StatusComunicado,
        StatusTurma,
        StatusVinculoDiscente,
        TurmaComunicadoCreate,
        TurmaComunicadoResponse,
        VinculoDiscenteRequest,
        VinculoDiscenteResponse,
    )
except ImportError:
    from .schemas import (
        AcaoAuditoriaComunicado,
        AuditoriaComunicadoResponse,
        ComunicadoCreate,
        ComunicadoResponse,
        ComunicadoUpdate,
        PerfilUsuario,
        StatusComunicado,
        StatusTurma,
        StatusVinculoDiscente,
        TurmaComunicadoCreate,
        TurmaComunicadoResponse,
        VinculoDiscenteRequest,
        VinculoDiscenteResponse,
    )

PERFIS_ADMINISTRATIVOS = frozenset(
    {PerfilUsuario.SECRETARIA, PerfilUsuario.COORDENACAO, PerfilUsuario.ADMIN}
)


def _normalizar_texto(texto: str) -> str:
    """Remove acentuação e padroniza em minúsculas para busca textual tolerante."""
    decomposed = unicodedata.normalize("NFD", texto)
    sem_acentos = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return sem_acentos.lower().strip()


class ServicoComunicadosTurmas:
    """Serviço de domínio para emissão, consulta, gestão e auditoria de comunicados por turma."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        """Reinicializa os repositórios em memória para estado limpo."""
        self._turmas: Dict[str, TurmaComunicadoResponse] = {}
        self._vinculos: Dict[Tuple[str, str], VinculoDiscenteResponse] = {}
        self._comunicados: Dict[str, ComunicadoResponse] = {}
        self._auditoria: List[AuditoriaComunicadoResponse] = []

    def _obter_turma(self, turma_id: str) -> TurmaComunicadoResponse:
        turma = self._turmas.get(turma_id)
        if not turma:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Turma '{turma_id}' não encontrada.",
            )
        return turma

    def _obter_comunicado_ou_404(self, comunicado_id: str) -> ComunicadoResponse:
        comunicado = self._comunicados.get(comunicado_id)
        if not comunicado:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Comunicado '{comunicado_id}' não encontrado.",
            )
        return comunicado

    def _turmas_ativas_do_discente(self, discente_id: str) -> Set[str]:
        return {
            turma_id
            for (turma_id, aluno_id), vinculo in self._vinculos.items()
            if aluno_id == discente_id and vinculo.status == StatusVinculoDiscente.ATIVO
        }

    def _turmas_do_docente(self, docente_id: str) -> Set[str]:
        return {
            turma.turma_id
            for turma in self._turmas.values()
            if turma.docente_id == docente_id
        }

    def _usuario_pode_visualizar(
        self,
        comunicado: ComunicadoResponse,
        usuario_id: str,
        perfil_usuario: PerfilUsuario,
    ) -> bool:
        if perfil_usuario in PERFIS_ADMINISTRATIVOS:
            return True
        if perfil_usuario == PerfilUsuario.DOCENTE:
            return comunicado.emissor_id == usuario_id or bool(
                set(comunicado.turma_ids) & self._turmas_do_docente(usuario_id)
            )
        if comunicado.status != StatusComunicado.ATIVO:
            return False
        return bool(set(comunicado.turma_ids) & self._turmas_ativas_do_discente(usuario_id))

    @staticmethod
    def _validar_permissao_edicao_remocao(
        comunicado: ComunicadoResponse,
        usuario_id: str,
        perfil_usuario: PerfilUsuario,
    ) -> None:
        if perfil_usuario in PERFIS_ADMINISTRATIVOS:
            return
        if perfil_usuario == PerfilUsuario.DOCENTE and comunicado.emissor_id == usuario_id:
            return
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Usuário sem permissão para editar ou remover este comunicado.",
        )

    def _registrar_auditoria(
        self,
        *,
        comunicado_id: str,
        acao: AcaoAuditoriaComunicado,
        usuario_id: str,
        perfil_usuario: PerfilUsuario,
        turma_ids: List[str],
        titulo_anterior: Optional[str] = None,
        titulo_novo: Optional[str] = None,
        conteudo_anterior: Optional[str] = None,
        conteudo_novo: Optional[str] = None,
        motivo: Optional[str] = None,
        data_hora: Optional[datetime] = None,
    ) -> None:
        self._auditoria.append(
            AuditoriaComunicadoResponse(
                id=str(uuid4()),
                comunicado_id=comunicado_id,
                acao=acao,
                usuario_id=usuario_id,
                perfil_usuario=perfil_usuario,
                data_hora=data_hora or datetime.now(timezone.utc),
                turma_ids=list(turma_ids),
                titulo_anterior=titulo_anterior,
                titulo_novo=titulo_novo,
                conteudo_anterior=conteudo_anterior,
                conteudo_novo=conteudo_novo,
                motivo=motivo,
            )
        )

    def cadastrar_turma(self, dados: TurmaComunicadoCreate) -> TurmaComunicadoResponse:
        """Registra ou atualiza os parâmetros de uma turma ofertada."""
        turma = TurmaComunicadoResponse(**dados.model_dump())
        self._turmas[turma.turma_id] = turma
        return turma

    def registrar_vinculo(
        self,
        turma_id: str,
        dados: VinculoDiscenteRequest,
    ) -> VinculoDiscenteResponse:
        """Registra ou atualiza o vínculo de matrícula de um discente em uma turma."""
        self._obter_turma(turma_id)
        vinculo = VinculoDiscenteResponse(turma_id=turma_id, **dados.model_dump())
        self._vinculos[(turma_id, dados.discente_id)] = vinculo
        return vinculo

    def publicar_comunicado(self, dados: ComunicadoCreate) -> ComunicadoResponse:
        """Publica um comunicado para uma ou mais turmas após validação atômica de escopo e RBAC."""
        if dados.perfil_usuario == PerfilUsuario.ALUNO:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Perfil ALUNO não possui permissão para emitir comunicados.",
            )

        turmas_nao_autorizadas: List[str] = []
        for turma_id in dados.turma_ids:
            turma = self._obter_turma(turma_id)
            if turma.status != StatusTurma.ATIVA:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Turma '{turma_id}' está '{turma.status.value}' e não aceita comunicados.",
                )
            if (
                dados.perfil_usuario == PerfilUsuario.DOCENTE
                and turma.docente_id != dados.usuario_id
            ):
                turmas_nao_autorizadas.append(turma_id)

        if turmas_nao_autorizadas:
            lista = ", ".join(turmas_nao_autorizadas)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Docente sem vínculo de responsabilidade nas turmas: {lista}.",
            )

        agora = datetime.now(timezone.utc)
        comunicado = ComunicadoResponse(
            id=str(uuid4()),
            titulo=dados.titulo,
            conteudo=dados.conteudo,
            turma_ids=list(dados.turma_ids),
            emissor_id=dados.usuario_id,
            perfil_emissor=dados.perfil_usuario,
            status=StatusComunicado.ATIVO,
            publicado_em=agora,
        )
        self._comunicados[comunicado.id] = comunicado
        self._registrar_auditoria(
            comunicado_id=comunicado.id,
            acao=AcaoAuditoriaComunicado.PUBLICACAO,
            usuario_id=dados.usuario_id,
            perfil_usuario=dados.perfil_usuario,
            turma_ids=comunicado.turma_ids,
            titulo_novo=comunicado.titulo,
            conteudo_novo=comunicado.conteudo,
            data_hora=agora,
        )
        return comunicado

    def listar_comunicados(
        self,
        *,
        usuario_id: str,
        perfil_usuario: PerfilUsuario,
        turma_id: Optional[str] = None,
        busca: Optional[str] = None,
        apenas_ativos: bool = True,
    ) -> List[ComunicadoResponse]:
        """Lista comunicados visíveis ao usuário, ordenados do mais recente ao mais antigo."""
        termo_normalizado = _normalizar_texto(busca) if busca and busca.strip() else None
        exigir_ativos = apenas_ativos or perfil_usuario == PerfilUsuario.ALUNO

        resultados: List[ComunicadoResponse] = []
        for comunicado in self._comunicados.values():
            if exigir_ativos and comunicado.status != StatusComunicado.ATIVO:
                continue
            if turma_id and turma_id not in comunicado.turma_ids:
                continue
            if not self._usuario_pode_visualizar(comunicado, usuario_id, perfil_usuario):
                continue
            if termo_normalizado:
                texto_alvo = (
                    f"{_normalizar_texto(comunicado.titulo)} "
                    f"{_normalizar_texto(comunicado.conteudo)}"
                )
                if termo_normalizado not in texto_alvo:
                    continue
            resultados.append(comunicado)

        resultados.sort(key=lambda c: (c.publicado_em, c.id), reverse=True)
        return resultados

    def listar_avisos_recentes(
        self,
        *,
        usuario_id: str,
        perfil_usuario: PerfilUsuario,
        limite: int = 5,
    ) -> List[ComunicadoResponse]:
        """Retorna os avisos ativos mais recentes visíveis ao usuário."""
        return self.listar_comunicados(
            usuario_id=usuario_id,
            perfil_usuario=perfil_usuario,
            apenas_ativos=True,
        )[:limite]

    def obter_comunicado(
        self,
        comunicado_id: str,
        *,
        usuario_id: str,
        perfil_usuario: PerfilUsuario,
    ) -> ComunicadoResponse:
        """Retorna um comunicado específico validando permissão de visualização."""
        comunicado = self._obter_comunicado_ou_404(comunicado_id)
        if not self._usuario_pode_visualizar(comunicado, usuario_id, perfil_usuario):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Usuário não autorizado a visualizar este comunicado.",
            )
        return comunicado

    def editar_comunicado(
        self,
        comunicado_id: str,
        dados: ComunicadoUpdate,
    ) -> ComunicadoResponse:
        """Atualiza título e/ou conteúdo de um comunicado ativo com registro em auditoria."""
        comunicado = self._obter_comunicado_ou_404(comunicado_id)
        self._validar_permissao_edicao_remocao(
            comunicado,
            dados.usuario_id,
            dados.perfil_usuario,
        )
        if comunicado.status == StatusComunicado.REMOVIDO:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Comunicado já removido não pode ser editado.",
            )

        agora = datetime.now(timezone.utc)
        titulo_anterior = comunicado.titulo
        conteudo_anterior = comunicado.conteudo
        atualizado = comunicado.model_copy(
            update={
                "titulo": dados.titulo if dados.titulo is not None else comunicado.titulo,
                "conteudo": dados.conteudo if dados.conteudo is not None else comunicado.conteudo,
                "atualizado_em": agora,
                "atualizado_por": dados.usuario_id,
            }
        )
        self._comunicados[comunicado_id] = atualizado
        self._registrar_auditoria(
            comunicado_id=comunicado_id,
            acao=AcaoAuditoriaComunicado.EDICAO,
            usuario_id=dados.usuario_id,
            perfil_usuario=dados.perfil_usuario,
            turma_ids=atualizado.turma_ids,
            titulo_anterior=titulo_anterior,
            titulo_novo=atualizado.titulo,
            conteudo_anterior=conteudo_anterior,
            conteudo_novo=atualizado.conteudo,
            motivo=dados.motivo,
            data_hora=agora,
        )
        return atualizado

    def remover_comunicado(
        self,
        comunicado_id: str,
        *,
        usuario_id: str,
        perfil_usuario: PerfilUsuario,
        motivo: Optional[str] = None,
    ) -> ComunicadoResponse:
        """Realiza exclusão lógica de um comunicado ativo e grava evento na auditoria."""
        comunicado = self._obter_comunicado_ou_404(comunicado_id)
        self._validar_permissao_edicao_remocao(comunicado, usuario_id, perfil_usuario)
        if comunicado.status == StatusComunicado.REMOVIDO:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Comunicado já foi removido anteriormente.",
            )

        agora = datetime.now(timezone.utc)
        motivo_limpo = motivo.strip() if motivo and motivo.strip() else None
        removido = comunicado.model_copy(
            update={
                "status": StatusComunicado.REMOVIDO,
                "removido_em": agora,
                "removido_por": usuario_id,
            }
        )
        self._comunicados[comunicado_id] = removido
        self._registrar_auditoria(
            comunicado_id=comunicado_id,
            acao=AcaoAuditoriaComunicado.REMOCAO,
            usuario_id=usuario_id,
            perfil_usuario=perfil_usuario,
            turma_ids=removido.turma_ids,
            titulo_anterior=comunicado.titulo,
            conteudo_anterior=comunicado.conteudo,
            motivo=motivo_limpo,
            data_hora=agora,
        )
        return removido

    def listar_auditoria(
        self,
        *,
        usuario_id: str,
        perfil_usuario: PerfilUsuario,
        comunicado_id: Optional[str] = None,
        turma_id: Optional[str] = None,
    ) -> List[AuditoriaComunicadoResponse]:
        """Consulta a trilha de auditoria de comunicados (restrita a perfis administrativos)."""
        if perfil_usuario not in PERFIS_ADMINISTRATIVOS:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Perfil sem permissão para consultar a trilha de auditoria.",
            )

        eventos = self._auditoria
        if comunicado_id:
            eventos = [e for e in eventos if e.comunicado_id == comunicado_id]
        if turma_id:
            eventos = [e for e in eventos if turma_id in e.turma_ids]
        return list(eventos)


servico_comunicados = ServicoComunicadosTurmas()
