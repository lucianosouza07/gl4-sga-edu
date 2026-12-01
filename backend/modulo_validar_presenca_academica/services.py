from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple
from uuid import uuid4

from fastapi import HTTPException, status

try:
    from schemas import (
        AcaoAuditoriaPresenca,
        AuditoriaPresencaResponse,
        AulaMinistradaCreate,
        AulaMinistradaResponse,
        CanalValidacao,
        ConsolidadoFrequenciaResponse,
        PerfilUsuario,
        RegistroPresencaResponse,
        RetificacaoPresencaRequest,
        SituacaoFrequencia,
        StatusPresenca,
        StatusVinculoTurma,
        TurmaFrequenciaCreate,
        TurmaFrequenciaResponse,
        ValidacaoPresencaLoteRequest,
        ValidacaoPresencaLoteResponse,
        VinculoDiscenteRequest,
        VinculoDiscenteResponse,
    )
except ImportError:
    from .schemas import (
        AcaoAuditoriaPresenca,
        AuditoriaPresencaResponse,
        AulaMinistradaCreate,
        AulaMinistradaResponse,
        CanalValidacao,
        ConsolidadoFrequenciaResponse,
        PerfilUsuario,
        RegistroPresencaResponse,
        RetificacaoPresencaRequest,
        SituacaoFrequencia,
        StatusPresenca,
        StatusVinculoTurma,
        TurmaFrequenciaCreate,
        TurmaFrequenciaResponse,
        ValidacaoPresencaLoteRequest,
        ValidacaoPresencaLoteResponse,
        VinculoDiscenteRequest,
        VinculoDiscenteResponse,
    )

LIMITE_PERCENTUAL_FALTAS = 25.0


class ServicoPresencaAcademica:
    """Serviço de domínio para validação, consolidação e auditoria de presença acadêmica."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        """Reinicializa os repositórios em memória para estado limpo."""
        self._turmas: Dict[str, TurmaFrequenciaResponse] = {}
        self._vinculos: Dict[Tuple[str, str], VinculoDiscenteResponse] = {}
        self._aulas: Dict[str, AulaMinistradaResponse] = {}
        self._registros: Dict[str, RegistroPresencaResponse] = {}
        self._indice_aula_discente: Dict[Tuple[str, str], str] = {}
        self._auditoria: List[AuditoriaPresencaResponse] = []

    def _obter_turma(self, turma_id: str) -> TurmaFrequenciaResponse:
        turma = self._turmas.get(turma_id)
        if not turma:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Turma '{turma_id}' não encontrada.",
            )
        return turma

    def _obter_aula(self, aula_id: str) -> AulaMinistradaResponse:
        aula = self._aulas.get(aula_id)
        if not aula:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Aula '{aula_id}' não encontrada.",
            )
        return aula

    def _obter_vinculo(self, turma_id: str, discente_id: str) -> VinculoDiscenteResponse:
        vinculo = self._vinculos.get((turma_id, discente_id))
        if not vinculo:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Discente '{discente_id}' não possui vínculo registrado na turma '{turma_id}'.",
            )
        return vinculo

    @staticmethod
    def _validar_permissao_operacional(
        turma: TurmaFrequenciaResponse,
        usuario_id: str,
        perfil_usuario: PerfilUsuario,
    ) -> None:
        if perfil_usuario in (PerfilUsuario.SECRETARIA, PerfilUsuario.ADMIN):
            return
        if perfil_usuario == PerfilUsuario.DOCENTE and usuario_id == turma.docente_id:
            return
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Usuário sem permissão para operar registros de presença nesta turma.",
        )

    @staticmethod
    def _validar_vinculo_ativo_para_aula(
        vinculo: VinculoDiscenteResponse,
        aula: AulaMinistradaResponse,
    ) -> None:
        encerrado_por_data = (
            vinculo.data_encerramento is not None and aula.data_aula > vinculo.data_encerramento
        )
        if vinculo.status != StatusVinculoTurma.ATIVO or encerrado_por_data:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Discente '{vinculo.discente_id}' possui vínculo '{vinculo.status.value}' "
                    f"na turma '{vinculo.turma_id}'; lançamentos para esta aula estão bloqueados."
                ),
            )

    def _registrar_auditoria(
        self,
        registro: RegistroPresencaResponse,
        acao: AcaoAuditoriaPresenca,
        usuario_id: str,
        perfil_usuario: PerfilUsuario,
        canal: CanalValidacao,
        status_anterior: Optional[StatusPresenca],
        status_novo: StatusPresenca,
        justificativa: Optional[str] = None,
        data_hora: Optional[datetime] = None,
    ) -> None:
        evento = AuditoriaPresencaResponse(
            id=str(uuid4()),
            registro_presenca_id=registro.id,
            turma_id=registro.turma_id,
            aula_id=registro.aula_id,
            discente_id=registro.discente_id,
            acao=acao,
            usuario_id=usuario_id,
            perfil_usuario=perfil_usuario,
            canal=canal,
            data_hora=data_hora or datetime.now(timezone.utc),
            status_anterior=status_anterior,
            status_novo=status_novo,
            justificativa=justificativa,
        )
        self._auditoria.append(evento)

    def _calcular_consolidado_discente(
        self,
        turma: TurmaFrequenciaResponse,
        vinculo: VinculoDiscenteResponse,
    ) -> ConsolidadoFrequenciaResponse:
        if turma.total_aulas_previstas <= 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"Turma '{turma.turma_id}' não possui carga horária prevista válida "
                    "(total_aulas_previstas deve ser maior que zero)."
                ),
            )

        total_presencas = 0
        total_faltas = 0
        for reg in self._registros.values():
            if reg.turma_id == turma.turma_id and reg.discente_id == vinculo.discente_id:
                aula = self._aulas[reg.aula_id]
                if reg.status == StatusPresenca.PRESENTE:
                    total_presencas += aula.quantidade_aulas
                else:
                    total_faltas += aula.quantidade_aulas

        total_aulas_registradas = total_presencas + total_faltas
        percentual_faltas = round((total_faltas / turma.total_aulas_previstas) * 100.0, 2)
        percentual_frequencia = round(max(0.0, 100.0 - percentual_faltas), 2)
        alerta_limite_25 = percentual_faltas >= LIMITE_PERCENTUAL_FALTAS
        situacao = (
            SituacaoFrequencia.REPROVADO_POR_INFREQUENCIA_ALERTA
            if alerta_limite_25
            else SituacaoFrequencia.REGULAR
        )

        return ConsolidadoFrequenciaResponse(
            turma_id=turma.turma_id,
            discente_id=vinculo.discente_id,
            matricula=vinculo.matricula,
            nome_discente=vinculo.nome_discente,
            status_vinculo=vinculo.status,
            total_aulas_previstas=turma.total_aulas_previstas,
            total_aulas_registradas=total_aulas_registradas,
            total_presencas=total_presencas,
            total_faltas=total_faltas,
            percentual_frequencia=percentual_frequencia,
            percentual_faltas=percentual_faltas,
            alerta_limite_25=alerta_limite_25,
            situacao=situacao,
        )

    def cadastrar_turma(self, dados: TurmaFrequenciaCreate) -> TurmaFrequenciaResponse:
        turma = TurmaFrequenciaResponse(**dados.model_dump())
        self._turmas[turma.turma_id] = turma
        return turma

    def registrar_vinculo(
        self,
        turma_id: str,
        dados: VinculoDiscenteRequest,
    ) -> VinculoDiscenteResponse:
        self._obter_turma(turma_id)
        vinculo = VinculoDiscenteResponse(turma_id=turma_id, **dados.model_dump())
        self._vinculos[(turma_id, dados.discente_id)] = vinculo
        return vinculo

    def registrar_aula(self, dados: AulaMinistradaCreate) -> AulaMinistradaResponse:
        turma = self._obter_turma(dados.turma_id)
        self._validar_permissao_operacional(turma, dados.usuario_id, dados.perfil_usuario)
        aula = AulaMinistradaResponse(
            id=str(uuid4()),
            turma_id=dados.turma_id,
            data_aula=dados.data_aula,
            quantidade_aulas=dados.quantidade_aulas,
            docente_id=turma.docente_id,
            conteudo_resumo=dados.conteudo_resumo,
        )
        self._aulas[aula.id] = aula
        return aula

    def validar_presencas_aula(
        self,
        aula_id: str,
        req: ValidacaoPresencaLoteRequest,
    ) -> ValidacaoPresencaLoteResponse:
        aula = self._obter_aula(aula_id)
        turma = self._obter_turma(aula.turma_id)
        self._validar_permissao_operacional(turma, req.usuario_id, req.perfil_usuario)

        if turma.total_aulas_previstas <= 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"Turma '{turma.turma_id}' não possui carga horária prevista válida "
                    "para consolidação da frequência."
                ),
            )

        # Valida todo o lote antes de persistir para evitar gravação parcial.
        vistos_no_lote = set()
        vinculos_validados: List[Tuple[VinculoDiscenteResponse, StatusPresenca]] = []
        for item in req.registros:
            if item.discente_id in vistos_no_lote:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Discente '{item.discente_id}' duplicado no mesmo lote de validação.",
                )
            vistos_no_lote.add(item.discente_id)

            vinculo = self._obter_vinculo(turma.turma_id, item.discente_id)
            self._validar_vinculo_ativo_para_aula(vinculo, aula)

            if (aula_id, item.discente_id) in self._indice_aula_discente:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        f"Já existe presença validada para o discente '{item.discente_id}' "
                        f"na aula '{aula_id}'. Utilize o fluxo de retificação para alterar."
                    ),
                )
            vinculos_validados.append((vinculo, item.status))

        agora = datetime.now(timezone.utc)
        registros_criados: List[RegistroPresencaResponse] = []
        consolidados: List[ConsolidadoFrequenciaResponse] = []

        for vinculo, status_presenca in vinculos_validados:
            registro = RegistroPresencaResponse(
                id=str(uuid4()),
                aula_id=aula_id,
                turma_id=turma.turma_id,
                discente_id=vinculo.discente_id,
                status=status_presenca,
                canal=req.canal,
                validado_por=req.usuario_id,
                perfil_operador=req.perfil_usuario,
                data_hora_validacao=agora,
            )
            self._registros[registro.id] = registro
            self._indice_aula_discente[(aula_id, vinculo.discente_id)] = registro.id
            self._registrar_auditoria(
                registro=registro,
                acao=AcaoAuditoriaPresenca.VALIDACAO_INICIAL,
                usuario_id=req.usuario_id,
                perfil_usuario=req.perfil_usuario,
                canal=req.canal,
                status_anterior=None,
                status_novo=status_presenca,
                data_hora=agora,
            )
            registros_criados.append(registro)

        for vinculo, _ in vinculos_validados:
            consolidados.append(self._calcular_consolidado_discente(turma, vinculo))

        return ValidacaoPresencaLoteResponse(
            aula_id=aula_id,
            turma_id=turma.turma_id,
            registros_validados=registros_criados,
            consolidado_atualizado=consolidados,
        )

    def retificar_registro(
        self,
        registro_id: str,
        req: RetificacaoPresencaRequest,
    ) -> RegistroPresencaResponse:
        registro = self._registros.get(registro_id)
        if not registro:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Registro de presença '{registro_id}' não encontrado.",
            )

        turma = self._obter_turma(registro.turma_id)
        aula = self._obter_aula(registro.aula_id)
        self._validar_permissao_operacional(turma, req.usuario_id, req.perfil_usuario)

        vinculo = self._obter_vinculo(turma.turma_id, registro.discente_id)
        self._validar_vinculo_ativo_para_aula(vinculo, aula)

        status_anterior = registro.status
        agora = datetime.now(timezone.utc)
        atualizado = registro.model_copy(
            update={
                "status": req.novo_status,
                "canal": req.canal,
                "validado_por": req.usuario_id,
                "perfil_operador": req.perfil_usuario,
                "justificativa_retificacao": req.justificativa,
                "atualizado_em": agora,
            }
        )
        self._registros[registro_id] = atualizado
        self._registrar_auditoria(
            registro=atualizado,
            acao=AcaoAuditoriaPresenca.RETIFICACAO,
            usuario_id=req.usuario_id,
            perfil_usuario=req.perfil_usuario,
            canal=req.canal,
            status_anterior=status_anterior,
            status_novo=req.novo_status,
            justificativa=req.justificativa,
            data_hora=agora,
        )
        return atualizado

    def listar_registros_aula(
        self,
        aula_id: str,
        usuario_id: str,
        perfil_usuario: PerfilUsuario,
    ) -> List[RegistroPresencaResponse]:
        aula = self._obter_aula(aula_id)
        turma = self._obter_turma(aula.turma_id)
        self._validar_permissao_operacional(turma, usuario_id, perfil_usuario)
        return sorted(
            (reg for reg in self._registros.values() if reg.aula_id == aula_id),
            key=lambda reg: reg.discente_id,
        )

    def consultar_consolidado_turma(
        self,
        turma_id: str,
        usuario_id: str,
        perfil_usuario: PerfilUsuario,
    ) -> List[ConsolidadoFrequenciaResponse]:
        turma = self._obter_turma(turma_id)
        self._validar_permissao_operacional(turma, usuario_id, perfil_usuario)

        vinculos_turma = sorted(
            (v for (t_id, _), v in self._vinculos.items() if t_id == turma_id),
            key=lambda v: v.matricula,
        )
        return [self._calcular_consolidado_discente(turma, v) for v in vinculos_turma]

    def consultar_frequencia_discente(
        self,
        discente_id: str,
        turma_id: str,
        usuario_id: str,
        perfil_usuario: PerfilUsuario,
    ) -> ConsolidadoFrequenciaResponse:
        turma = self._obter_turma(turma_id)
        if perfil_usuario == PerfilUsuario.ALUNO:
            if usuario_id != discente_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Discente não autorizado a consultar frequência de outro aluno.",
                )
        else:
            self._validar_permissao_operacional(turma, usuario_id, perfil_usuario)

        vinculo = self._obter_vinculo(turma_id, discente_id)
        return self._calcular_consolidado_discente(turma, vinculo)

    def listar_auditoria(
        self,
        usuario_id: str,
        perfil_usuario: PerfilUsuario,
        turma_id: Optional[str] = None,
        discente_id: Optional[str] = None,
    ) -> List[AuditoriaPresencaResponse]:
        if perfil_usuario == PerfilUsuario.ALUNO:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Perfil discente não possui acesso à trilha de auditoria.",
            )

        if perfil_usuario == PerfilUsuario.DOCENTE:
            if turma_id is not None:
                turma = self._obter_turma(turma_id)
                self._validar_permissao_operacional(turma, usuario_id, perfil_usuario)
            turmas_docente = {
                t.turma_id for t in self._turmas.values() if t.docente_id == usuario_id
            }
        elif perfil_usuario not in (PerfilUsuario.SECRETARIA, PerfilUsuario.ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Perfil não autorizado a consultar trilha de auditoria.",
            )
        else:
            turmas_docente = None

        resultado: List[AuditoriaPresencaResponse] = []
        for evento in self._auditoria:
            if turmas_docente is not None and evento.turma_id not in turmas_docente:
                continue
            if turma_id is not None and evento.turma_id != turma_id:
                continue
            if discente_id is not None and evento.discente_id != discente_id:
                continue
            resultado.append(evento)
        return resultado


servico_presenca = ServicoPresencaAcademica()
