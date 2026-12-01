from collections import defaultdict
from typing import Dict, List, Optional

from .repository import DesempenhoRepository
from .schemas import (
    DesempenhoDisciplina,
    QuadroAcademicoPeriodo,
    QuadroAcademicoResponse,
    SituacaoDisciplina,
    StatusAprovacao,
)


class DesempenhoService:
    """Serviço de negócio para consulta de desempenho e consolidação do quadro acadêmico."""

    def __init__(self, repository: DesempenhoRepository) -> None:
        self._repository = repository

    def consultar_desempenho(
        self,
        estudante_id: str,
        periodo_letivo: Optional[str] = None,
        disciplina_id: Optional[str] = None,
    ) -> List[DesempenhoDisciplina]:
        return self._repository.listar_desempenho_validado(
            estudante_id=estudante_id,
            periodo_letivo=periodo_letivo,
            disciplina_id=disciplina_id,
        )

    def consultar_quadro_academico(
        self,
        estudante_id: str,
        periodo_letivo: Optional[str] = None,
    ) -> QuadroAcademicoResponse:
        registros = self._repository.listar_desempenho_validado(
            estudante_id=estudante_id,
            periodo_letivo=periodo_letivo,
        )
        if not registros:
            return QuadroAcademicoResponse(
                estudante_id=estudante_id,
                periodos=[],
                coeficiente_rendimento_geral=0.0,
                carga_horaria_total=0,
            )

        agrupado: Dict[str, List[DesempenhoDisciplina]] = defaultdict(list)
        for item in registros:
            agrupado[item.periodo_letivo].append(item)

        periodos_consolidados: List[QuadroAcademicoPeriodo] = []
        for periodo in sorted(agrupado.keys()):
            disciplinas = agrupado[periodo]
            ch_periodo = sum(d.carga_horaria for d in disciplinas)
            cr_periodo = self._calcular_cr(disciplinas)
            status_periodo = self._determinar_status_periodo(disciplinas)
            periodos_consolidados.append(
                QuadroAcademicoPeriodo(
                    periodo_letivo=periodo,
                    carga_horaria_cursada=ch_periodo,
                    coeficiente_rendimento=cr_periodo,
                    status_aprovacao=status_periodo,
                    disciplinas=disciplinas,
                )
            )

        ch_total = sum(d.carga_horaria for d in registros)
        cr_geral = self._calcular_cr(registros)
        return QuadroAcademicoResponse(
            estudante_id=estudante_id,
            periodos=periodos_consolidados,
            coeficiente_rendimento_geral=cr_geral,
            carga_horaria_total=ch_total,
        )

    @staticmethod
    def _calcular_cr(disciplinas: List[DesempenhoDisciplina]) -> float:
        total_ch = sum(d.carga_horaria for d in disciplinas)
        if total_ch == 0:
            return 0.0
        soma_ponderada = sum(d.media_final * d.carga_horaria for d in disciplinas)
        return round(soma_ponderada / total_ch, 2)

    @staticmethod
    def _determinar_status_periodo(disciplinas: List[DesempenhoDisciplina]) -> StatusAprovacao:
        situacoes = {d.situacao for d in disciplinas}
        if SituacaoDisciplina.CURSANDO in situacoes:
            return StatusAprovacao.EM_ANDAMENTO
        if situacoes == {SituacaoDisciplina.APROVADO}:
            return StatusAprovacao.APROVADO
        if situacoes == {SituacaoDisciplina.REPROVADO}:
            return StatusAprovacao.REPROVADO
        return StatusAprovacao.PARCIAL
