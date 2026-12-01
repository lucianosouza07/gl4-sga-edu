"""Regras de negócio para lançamento de notas, faltas e diário de classe digital (SGA-32)."""

from typing import Optional
from fastapi import HTTPException, status

try:
    from .repository import DiarioClasseRepository, ErroNegocioDiario
    from .schemas import (
        AlertaFrequenciaEnum,
        AlunoDiarioSaida,
        AvaliacaoItemSaida,
        DiarioClasseTurmaSaida,
        EventoAuditoriaDiarioSaida,
        FREQUENCIA_ATENCAO_PERCENTUAL,
        FREQUENCIA_MINIMA_PERCENTUAL,
        FechamentoAlunoSaida,
        FechamentoDiarioSaida,
        FrequenciaItemSaida,
        LancamentoFrequenciaEntrada,
        LancamentoFrequenciaSaida,
        LancamentoNotasEntrada,
        LancamentoNotasSaida,
        ListaAuditoriaDiarioSaida,
        ListaTurmasDiarioSaida,
        PERFIL_PROFESSOR,
        ReaberturaDiarioEntrada,
        ReaberturaDiarioSaida,
        ResultadoFrequenciaAlunoSaida,
        ResultadoNotaAlunoSaida,
        SituacaoFinalDiarioEnum,
        TurmaDiarioResumoSaida,
    )
    from .security import UsuarioDiarioAutenticado
except ImportError:
    from repository import DiarioClasseRepository, ErroNegocioDiario
    from schemas import (
        AlertaFrequenciaEnum,
        AlunoDiarioSaida,
        AvaliacaoItemSaida,
        DiarioClasseTurmaSaida,
        EventoAuditoriaDiarioSaida,
        FREQUENCIA_ATENCAO_PERCENTUAL,
        FREQUENCIA_MINIMA_PERCENTUAL,
        FechamentoAlunoSaida,
        FechamentoDiarioSaida,
        FrequenciaItemSaida,
        LancamentoFrequenciaEntrada,
        LancamentoFrequenciaSaida,
        LancamentoNotasEntrada,
        LancamentoNotasSaida,
        ListaAuditoriaDiarioSaida,
        ListaTurmasDiarioSaida,
        PERFIL_PROFESSOR,
        ReaberturaDiarioEntrada,
        ReaberturaDiarioSaida,
        ResultadoFrequenciaAlunoSaida,
        ResultadoNotaAlunoSaida,
        SituacaoFinalDiarioEnum,
        TurmaDiarioResumoSaida,
    )
    from security import UsuarioDiarioAutenticado


def classificar_alerta_frequencia(percentual_frequencia: float) -> AlertaFrequenciaEnum:
    """Classifica o alerta de infrequência conforme limite institucional de 25% de faltas."""
    if percentual_frequencia < FREQUENCIA_MINIMA_PERCENTUAL:
        return AlertaFrequenciaEnum.LIMITE_FALTAS_ATINGIDO
    if percentual_frequencia < FREQUENCIA_ATENCAO_PERCENTUAL:
        return AlertaFrequenciaEnum.ALERTA_FREQUENCIA
    return AlertaFrequenciaEnum.REGULAR


class DiarioClasseService:
    """Orquestrador das regras de diário de classe digital, notas, faltas e fechamento."""

    def __init__(self, repo: DiarioClasseRepository) -> None:
        self.repo = repo

    def _garantir_acesso_turma(
        self, turma_id: int, ator: UsuarioDiarioAutenticado
    ) -> dict:
        turma = self.repo.buscar_turma_por_id(turma_id)
        if turma is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Turma {turma_id} não encontrada.",
            )
        if ator.perfil_id == PERFIL_PROFESSOR:
            if turma.get("professor_id") != ator.professor_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Docentes só podem acessar ou operar o diário de suas próprias turmas.",
                )
        return turma

    def listar_turmas(
        self,
        ator: UsuarioDiarioAutenticado,
        periodo_letivo_id: Optional[int] = None,
        professor_id: Optional[int] = None,
    ) -> ListaTurmasDiarioSaida:
        prof_filtro = (
            ator.professor_id if ator.perfil_id == PERFIL_PROFESSOR else professor_id
        )
        turmas_raw = self.repo.listar_turmas(
            professor_id=prof_filtro, periodo_letivo_id=periodo_letivo_id
        )
        turmas = [TurmaDiarioResumoSaida(**t) for t in turmas_raw]
        return ListaTurmasDiarioSaida(total=len(turmas), turmas=turmas)

    def consultar_diario_turma(
        self, turma_id: int, ator: UsuarioDiarioAutenticado
    ) -> DiarioClasseTurmaSaida:
        turma = self._garantir_acesso_turma(turma_id, ator)
        alunos_raw = self.repo.listar_alunos_diario(turma_id)

        alunos_saida: list[AlunoDiarioSaida] = []
        for a in alunos_raw:
            total_aulas = sum(int(f["quantidade_aulas"]) for f in a["frequencias"])
            aulas_presentes = sum(
                int(f["quantidade_aulas"]) for f in a["frequencias"] if f["presente"]
            )
            total_faltas = total_aulas - aulas_presentes
            pct_freq = float(a["percentual_frequencia"])

            alunos_saida.append(
                AlunoDiarioSaida(
                    id_matricula_turma=int(a["id_matricula_turma"]),
                    aluno_matricula=int(a["aluno_matricula"]),
                    aluno_nome=str(a["aluno_nome"] or ""),
                    situacao=str(a["situacao"]),
                    media_final=float(a["media_final"]) if a["media_final"] is not None else None,
                    percentual_frequencia=pct_freq,
                    total_aulas=total_aulas,
                    total_faltas=total_faltas,
                    alerta_frequencia=classificar_alerta_frequencia(pct_freq),
                    avaliacoes=[AvaliacaoItemSaida(**av) for av in a["avaliacoes"]],
                    frequencias=[FrequenciaItemSaida(**fr) for fr in a["frequencias"]],
                )
            )

        return DiarioClasseTurmaSaida(
            turma=TurmaDiarioResumoSaida(**turma),
            alunos=alunos_saida,
        )

    def lancar_notas(
        self,
        turma_id: int,
        entrada: LancamentoNotasEntrada,
        ator: UsuarioDiarioAutenticado,
        ip_origem: str,
    ) -> LancamentoNotasSaida:
        self._garantir_acesso_turma(turma_id, ator)
        try:
            resultados_raw = self.repo.lancar_notas_transacional(
                turma_id=turma_id,
                lancamentos=[item.model_dump() for item in entrada.lancamentos],
                usuario_id=ator.usuario_id,
                ip_origem=ip_origem,
            )
        except ErroNegocioDiario as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

        return LancamentoNotasSaida(
            turma_id=turma_id,
            total_lancamentos=len(resultados_raw),
            resultados=[ResultadoNotaAlunoSaida(**r) for r in resultados_raw],
        )

    def registrar_frequencias(
        self,
        turma_id: int,
        entrada: LancamentoFrequenciaEntrada,
        ator: UsuarioDiarioAutenticado,
        ip_origem: str,
    ) -> LancamentoFrequenciaSaida:
        self._garantir_acesso_turma(turma_id, ator)
        try:
            resultados_raw = self.repo.registrar_frequencia_transacional(
                turma_id=turma_id,
                data_aula=entrada.data_aula,
                quantidade_aulas=entrada.quantidade_aulas,
                chamadas=[item.model_dump() for item in entrada.chamadas],
                usuario_id=ator.usuario_id,
                ip_origem=ip_origem,
            )
        except ErroNegocioDiario as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

        return LancamentoFrequenciaSaida(
            turma_id=turma_id,
            data_aula=entrada.data_aula,
            total_chamadas=len(resultados_raw),
            resultados=[
                ResultadoFrequenciaAlunoSaida(
                    **r,
                    alerta_frequencia=classificar_alerta_frequencia(
                        float(r["percentual_frequencia"])
                    ),
                )
                for r in resultados_raw
            ],
        )

    def fechar_diario(
        self, turma_id: int, ator: UsuarioDiarioAutenticado, ip_origem: str
    ) -> FechamentoDiarioSaida:
        self._garantir_acesso_turma(turma_id, ator)
        try:
            res = self.repo.fechar_diario_transacional(
                turma_id=turma_id,
                usuario_id=ator.usuario_id,
                ip_origem=ip_origem,
            )
        except ErroNegocioDiario as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

        return FechamentoDiarioSaida(
            turma_id=res["turma_id"],
            codigo_turma=res["codigo_turma"],
            status_turma=res["status_turma"],
            total_alunos_consolidados=res["total_alunos_consolidados"],
            alunos=[
                FechamentoAlunoSaida(
                    aluno_matricula=a["aluno_matricula"],
                    aluno_nome=a["aluno_nome"],
                    media_final=a["media_final"],
                    percentual_frequencia=a["percentual_frequencia"],
                    situacao_final=SituacaoFinalDiarioEnum(a["situacao_final"]),
                )
                for a in res["alunos"]
            ],
        )

    def reabrir_diario(
        self,
        turma_id: int,
        entrada: ReaberturaDiarioEntrada,
        ator: UsuarioDiarioAutenticado,
        ip_origem: str,
    ) -> ReaberturaDiarioSaida:
        try:
            res = self.repo.reabrir_diario_transacional(
                turma_id=turma_id,
                justificativa=entrada.justificativa,
                usuario_id=ator.usuario_id,
                ip_origem=ip_origem,
            )
        except ErroNegocioDiario as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
        return ReaberturaDiarioSaida(**res)

    def listar_auditoria(
        self,
        registro_id: Optional[str] = None,
        acao: Optional[str] = None,
        limite: int = 100,
    ) -> ListaAuditoriaDiarioSaida:
        eventos_raw = self.repo.listar_auditoria(
            registro_id=registro_id, acao=acao, limite=limite
        )
        eventos = [EventoAuditoriaDiarioSaida(**ev) for ev in eventos_raw]
        return ListaAuditoriaDiarioSaida(total=len(eventos), eventos=eventos)
