"""Regras de negócio, validação de filtros e consolidação analítica dos Dashboards Acadêmicos."""

from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Optional

try:
    from .repository import DashboardsRepository, agora_iso_utc
    from .schemas import (
        AcaoAuditoriaDashboardEnum,
        AgrupamentoFrequenciaItem,
        AgrupamentoNotasItem,
        AlertaRiscoAcademicoItem,
        ClassificacaoFrequenciaEnum,
        DashboardAlunosResposta,
        DashboardFrequenciasResposta,
        DashboardNotasResposta,
        DashboardResumoResposta,
        DistribuicaoFrequenciaResumo,
        DistribuicaoStatusAlunos,
        EscopoVisibilidadeEnum,
        EventoAuditoriaDashboardResposta,
        EvolucaoAlunosPeriodoItem,
        EvolucaoIraPeriodoItem,
        FAIXAS_NOTA_PADRAO,
        FREQUENCIA_ATENCAO_PERCENTUAL,
        FREQUENCIA_MINIMA_PERCENTUAL,
        FaixaNotaItem,
        MEDIA_MINIMA_APROVACAO,
        PERIODO_CODIGO_REGEX,
        QuantidadePorCursoItem,
        QuantidadePorTurmaItem,
        QuantidadePorTurnoItem,
        RecorteFiltroDashboard,
        STATUS_ACADEMICOS_CANONICOS,
        SituacaoAcademicaEnum,
        TurnoEnum,
    )
    from .security import (
        EscopoResolvido,
        UsuarioAutenticado,
        resolver_escopo_e_validar_filtros,
    )
except ImportError:
    from repository import DashboardsRepository, agora_iso_utc
    from schemas import (
        AcaoAuditoriaDashboardEnum,
        AgrupamentoFrequenciaItem,
        AgrupamentoNotasItem,
        AlertaRiscoAcademicoItem,
        ClassificacaoFrequenciaEnum,
        DashboardAlunosResposta,
        DashboardFrequenciasResposta,
        DashboardNotasResposta,
        DashboardResumoResposta,
        DistribuicaoFrequenciaResumo,
        DistribuicaoStatusAlunos,
        EscopoVisibilidadeEnum,
        EventoAuditoriaDashboardResposta,
        EvolucaoAlunosPeriodoItem,
        EvolucaoIraPeriodoItem,
        FAIXAS_NOTA_PADRAO,
        FREQUENCIA_ATENCAO_PERCENTUAL,
        FREQUENCIA_MINIMA_PERCENTUAL,
        FaixaNotaItem,
        MEDIA_MINIMA_APROVACAO,
        PERIODO_CODIGO_REGEX,
        QuantidadePorCursoItem,
        QuantidadePorTurmaItem,
        QuantidadePorTurnoItem,
        RecorteFiltroDashboard,
        STATUS_ACADEMICOS_CANONICOS,
        SituacaoAcademicaEnum,
        TurnoEnum,
    )
    from security import (
        EscopoResolvido,
        UsuarioAutenticado,
        resolver_escopo_e_validar_filtros,
    )


class ErroNegocioDashboard(Exception):
    """Exceção de domínio traduzida para código HTTP apropriado no roteador."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


@dataclass(frozen=True)
class FiltrosValidados:
    """Conjunto normalizado e validado de filtros aplicados a uma consulta de dashboard."""

    escopo: EscopoResolvido
    periodo_letivo_id: Optional[int]
    periodo_letivo_codigo: Optional[str]
    curso_id: Optional[int]
    disciplina_id: Optional[int]
    turma_id: Optional[int]
    turno: Optional[TurnoEnum]
    situacao_academica: Optional[SituacaoAcademicaEnum]
    ultimos_periodos: Optional[int]
    periodos_janela_ids: Optional[tuple[int, ...]]


class DashboardsService:
    """Camada de serviço para consolidação determinística de dashboards acadêmicos."""

    def __init__(self, repo: DashboardsRepository) -> None:
        self.repo = repo

    def _normalizar_e_validar_filtros(
        self,
        *,
        usuario: UsuarioAutenticado,
        ip_origem: str,
        painel: str,
        permitir_discente: bool = True,
        periodo_letivo_id: Optional[int] = None,
        periodo_letivo_codigo: Optional[str] = None,
        curso_id: Optional[int] = None,
        disciplina_id: Optional[int] = None,
        turma_id: Optional[int] = None,
        turno: Optional[str] = None,
        situacao_academica: Optional[str] = None,
        ultimos_periodos: Optional[int] = None,
    ) -> FiltrosValidados:
        """Aplica RBAC primeiro, depois valida formato de parâmetros e existência das entidades."""
        escopo = resolver_escopo_e_validar_filtros(
            usuario=usuario,
            repo=self.repo,
            ip_origem=ip_origem,
            painel=painel,
            permitir_discente=permitir_discente,
            curso_id=curso_id,
            disciplina_id=disciplina_id,
            turma_id=turma_id,
            turno=turno.strip().upper() if turno is not None else None,
            situacao_academica=situacao_academica.strip().upper() if situacao_academica is not None else None,
        )

        turno_enum: Optional[TurnoEnum] = None
        if turno is not None:
            try:
                turno_enum = TurnoEnum(turno.strip().upper())
            except ValueError as exc:
                raise ErroNegocioDashboard(
                    422,
                    f"Turno inválido: '{turno}'. Valores permitidos: MATUTINO, VESPERTINO, NOTURNO, INTEGRAL.",
                ) from exc

        situacao_enum: Optional[SituacaoAcademicaEnum] = None
        if situacao_academica is not None:
            try:
                situacao_enum = SituacaoAcademicaEnum(situacao_academica.strip().upper())
            except ValueError as exc:
                raise ErroNegocioDashboard(
                    422,
                    "Situação acadêmica inválida. Valores permitidos: ATIVO, TRANCADO, TRANSFERIDO, CANCELADO, JUBILADO.",
                ) from exc

        periodo_codigo_limpo: Optional[str] = None
        if periodo_letivo_codigo is not None:
            periodo_codigo_limpo = periodo_letivo_codigo.strip()
            if not PERIODO_CODIGO_REGEX.match(periodo_codigo_limpo):
                raise ErroNegocioDashboard(
                    422,
                    "periodo_letivo_codigo deve seguir o formato YYYY.1 ou YYYY.2.",
                )

        if ultimos_periodos is not None and not (1 <= ultimos_periodos <= 12):
            raise ErroNegocioDashboard(422, "ultimos_periodos deve estar entre 1 e 12.")

        # Validação de existência de período letivo
        periodo_id_resolvido: Optional[int] = None
        periodo_cod_resolvido: Optional[str] = None
        if periodo_letivo_id is not None:
            p_por_id = self.repo.buscar_periodo_por_id(periodo_letivo_id)
            if p_por_id is None:
                raise ErroNegocioDashboard(404, "Período letivo não encontrado para o periodo_letivo_id informado.")
            periodo_id_resolvido = int(p_por_id["id_periodo"])
            periodo_cod_resolvido = str(p_por_id["codigo"])

        if periodo_codigo_limpo is not None:
            p_por_cod = self.repo.buscar_periodo_por_codigo(periodo_codigo_limpo)
            if p_por_cod is None:
                raise ErroNegocioDashboard(404, "Período letivo não encontrado para o periodo_letivo_codigo informado.")
            if periodo_id_resolvido is not None and int(p_por_cod["id_periodo"]) != periodo_id_resolvido:
                raise ErroNegocioDashboard(
                    422,
                    "periodo_letivo_id e periodo_letivo_codigo informados referem-se a períodos distintos.",
                )
            periodo_id_resolvido = int(p_por_cod["id_periodo"])
            periodo_cod_resolvido = str(p_por_cod["codigo"])

        # Validação de existência de curso/disciplina/turma no escopo institucional
        if escopo.escopo == EscopoVisibilidadeEnum.INSTITUCIONAL:
            if curso_id is not None and not self.repo.curso_existe(curso_id):
                raise ErroNegocioDashboard(404, "Curso não encontrado para o curso_id informado.")
            if disciplina_id is not None and not self.repo.disciplina_existe(disciplina_id):
                raise ErroNegocioDashboard(404, "Disciplina não encontrada para o disciplina_id informado.")
            if turma_id is not None and not self.repo.turma_existe(turma_id):
                raise ErroNegocioDashboard(404, "Turma não encontrada para o turma_id informado.")

        periodos_janela_ids: Optional[tuple[int, ...]] = None
        if ultimos_periodos is not None:
            todos_periodos = self.repo.listar_periodos_ordenados()
            if todos_periodos:
                periodos_janela_ids = tuple(int(p["id_periodo"]) for p in todos_periodos[-ultimos_periodos:])
            else:
                periodos_janela_ids = ()

        return FiltrosValidados(
            escopo=escopo,
            periodo_letivo_id=periodo_id_resolvido,
            periodo_letivo_codigo=periodo_cod_resolvido,
            curso_id=curso_id,
            disciplina_id=disciplina_id,
            turma_id=turma_id,
            turno=turno_enum,
            situacao_academica=situacao_enum,
            ultimos_periodos=ultimos_periodos,
            periodos_janela_ids=periodos_janela_ids,
        )

    def _construir_recorte(self, usuario: UsuarioAutenticado, filtros: FiltrosValidados) -> RecorteFiltroDashboard:
        return RecorteFiltroDashboard(
            escopo_visibilidade=filtros.escopo.escopo,
            perfil_nome=usuario.perfil_nome,
            periodo_letivo_id=filtros.periodo_letivo_id,
            periodo_letivo_codigo=filtros.periodo_letivo_codigo,
            curso_id=filtros.curso_id,
            disciplina_id=filtros.disciplina_id,
            turma_id=filtros.turma_id,
            turno=filtros.turno,
            situacao_academica=filtros.situacao_academica,
            ultimos_periodos=filtros.ultimos_periodos,
            gerado_em=agora_iso_utc(),
        )

    def _auditar_consulta_administrativa(
        self,
        *,
        usuario: UsuarioAutenticado,
        filtros: FiltrosValidados,
        ip_origem: str,
        painel: str,
        total_alertas: int = 0,
    ) -> None:
        """Registra auditoria automática em consultas de escopo institucional ou coordenação."""
        if filtros.escopo.escopo not in {
            EscopoVisibilidadeEnum.INSTITUCIONAL,
            EscopoVisibilidadeEnum.COORDENACAO,
        }:
            return
        self.repo.registrar_auditoria(
            usuario_id=usuario.usuario_id,
            acao=AcaoAuditoriaDashboardEnum.CONSULTA_DASHBOARD_ADMINISTRATIVO.value,
            ip_origem=ip_origem,
            id_registro_afetado=painel,
            dados_novos={
                "perfil": usuario.perfil_nome,
                "escopo": filtros.escopo.escopo.value,
                "painel": painel,
                "filtros": {
                    "periodo_letivo_id": filtros.periodo_letivo_id,
                    "periodo_letivo_codigo": filtros.periodo_letivo_codigo,
                    "curso_id": filtros.curso_id,
                    "disciplina_id": filtros.disciplina_id,
                    "turma_id": filtros.turma_id,
                    "turno": filtros.turno.value if filtros.turno else None,
                    "situacao_academica": (
                        filtros.situacao_academica.value if filtros.situacao_academica else None
                    ),
                    "ultimos_periodos": filtros.ultimos_periodos,
                },
                "total_alertas_expostos": total_alertas,
            },
        )

    # ------------------------------------------------------------------
    # Helpers determinísticos de consolidação (US1)
    # ------------------------------------------------------------------

    @staticmethod
    def _extrair_nota_efetiva(linha: dict[str, Any]) -> Optional[float]:
        """Prioriza MatriculaTurma.media_final; faz fallback para média ponderada de AvaliacaoNota."""
        if linha["media_final"] is not None:
            return round(float(linha["media_final"]), 2)
        if int(linha["qtd_avaliacoes"]) > 0 and linha["media_avaliacoes"] is not None:
            return round(float(linha["media_avaliacoes"]), 2)
        return None

    @staticmethod
    def _classificar_faixa_nota(nota: float) -> str:
        if nota < 4.00:
            return "0.0-3.9"
        if nota < 6.00:
            return "4.0-5.9"
        if nota < 8.00:
            return "6.0-7.9"
        return "8.0-10.0"

    def _buscar_matriculas_filtradas(self, filtros: FiltrosValidados) -> list[dict[str, Any]]:
        return self.repo.listar_matriculas_analiticas(
            escopo_tipo=filtros.escopo.escopo.value,
            aluno_matricula=filtros.escopo.aluno_matricula_restrita,
            professor_id=filtros.escopo.professor_id_restrito,
            cursos_permitidos_ids=filtros.escopo.cursos_permitidos_ids,
            periodo_letivo_id=filtros.periodo_letivo_id,
            periodos_janela_ids=filtros.periodos_janela_ids,
            curso_id=filtros.curso_id,
            disciplina_id=filtros.disciplina_id,
            turma_id=filtros.turma_id,
            turno=filtros.turno.value if filtros.turno else None,
            situacao_academica=(
                filtros.situacao_academica.value if filtros.situacao_academica else None
            ),
        )

    def _consolidar_notas_de_linhas(
        self,
        *,
        usuario: UsuarioAutenticado,
        filtros: FiltrosValidados,
        linhas: list[dict[str, Any]],
    ) -> DashboardNotasResposta:
        total_matriculas = len(linhas)
        notas_avaliadas: list[float] = []
        sem_lancamento = 0
        aprovados = 0
        reprovados = 0
        faixas_contador: dict[str, int] = {faixa: 0 for faixa in FAIXAS_NOTA_PADRAO}
        ira_por_aluno: dict[int, float] = {}

        grupos_curso: dict[tuple[int, str, str], list[Optional[float]]] = defaultdict(list)
        grupos_disciplina: dict[tuple[int, str, str], list[Optional[float]]] = defaultdict(list)
        grupos_turma: dict[tuple[int, str, str], list[Optional[float]]] = defaultdict(list)
        grupos_periodo: dict[tuple[int, int, int, str], list[tuple[float, int]]] = defaultdict(list)
        alertas: list[AlertaRiscoAcademicoItem] = []

        for linha in linhas:
            matricula = int(linha["aluno_matricula"])
            ira_aluno = round(float(linha["aluno_ira"]), 2)
            ira_por_aluno[matricula] = ira_aluno

            nota = self._extrair_nota_efetiva(linha)
            chave_curso = (int(linha["id_curso"]), str(linha["curso_codigo"]), str(linha["curso_nome"]))
            chave_disc = (
                int(linha["id_disciplina"]),
                str(linha["disciplina_codigo"]),
                str(linha["disciplina_nome"]),
            )
            chave_turma = (
                int(linha["id_turma"]),
                str(linha["codigo_turma"]),
                f"{linha['codigo_turma']} — {linha['disciplina_nome']}",
            )
            grupos_curso[chave_curso].append(nota)
            grupos_disciplina[chave_disc].append(nota)
            grupos_turma[chave_turma].append(nota)

            if nota is None:
                sem_lancamento += 1
                continue

            notas_avaliadas.append(nota)
            faixas_contador[self._classificar_faixa_nota(nota)] += 1
            if nota >= MEDIA_MINIMA_APROVACAO:
                aprovados += 1
            else:
                reprovados += 1
                motivos = ["MEDIA_ABAIXO_MINIMO"]
                if ira_aluno < MEDIA_MINIMA_APROVACAO:
                    motivos.append("IRA_ABAIXO_MINIMO")
                alertas.append(
                    AlertaRiscoAcademicoItem(
                        matricula=matricula,
                        nome=str(linha["aluno_nome"]),
                        curso_nome=str(linha["curso_nome"]),
                        turma_codigo=str(linha["codigo_turma"]),
                        disciplina_nome=str(linha["disciplina_nome"]),
                        media_final=nota,
                        ira=ira_aluno,
                        percentual_frequencia=None,
                        classificacao_frequencia=None,
                        motivos_alerta=motivos,
                    )
                )

            chave_periodo = (
                int(linha["periodo_ano"]),
                int(linha["periodo_semestre"]),
                int(linha["periodo_letivo_id"]),
                str(linha["periodo_letivo_codigo"]),
            )
            grupos_periodo[chave_periodo].append((nota, int(linha["disciplina_carga_horaria"])))

        total_avaliados = len(notas_avaliadas)
        media_geral = round(sum(notas_avaliadas) / total_avaliados, 2) if total_avaliados > 0 else None
        ira_medio = round(sum(ira_por_aluno.values()) / len(ira_por_aluno), 2) if ira_por_aluno else None
        taxa_aprovacao = round((aprovados / total_avaliados) * 100.0, 2) if total_avaliados > 0 else None
        taxa_reprovacao = round((reprovados / total_avaliados) * 100.0, 2) if total_avaliados > 0 else None

        distribuicao_faixas = [
            FaixaNotaItem(
                faixa=faixa,
                quantidade=faixas_contador[faixa],
                percentual=round((faixas_contador[faixa] / total_avaliados) * 100.0, 2)
                if total_avaliados > 0
                else 0.0,
            )
            for faixa in FAIXAS_NOTA_PADRAO
        ]

        def _montar_agrupamentos(
            grupos: dict[tuple[int, str, str], list[Optional[float]]],
        ) -> list[AgrupamentoNotasItem]:
            itens: list[AgrupamentoNotasItem] = []
            for (chave_id, codigo, nome), valores in sorted(grupos.items(), key=lambda x: x[0][0]):
                validos = [v for v in valores if v is not None]
                n_val = len(validos)
                n_aprov = sum(1 for v in validos if v >= MEDIA_MINIMA_APROVACAO)
                n_reprov = n_val - n_aprov
                itens.append(
                    AgrupamentoNotasItem(
                        chave_id=chave_id,
                        codigo=codigo,
                        nome=nome,
                        total_matriculas=len(valores),
                        total_avaliados=n_val,
                        sem_lancamento_nota=len(valores) - n_val,
                        media_notas=round(sum(validos) / n_val, 2) if n_val > 0 else None,
                        aprovados_nota=n_aprov,
                        reprovados_nota=n_reprov,
                        taxa_aprovacao_percentual=round((n_aprov / n_val) * 100.0, 2) if n_val > 0 else None,
                    )
                )
            return itens

        evolucao_periodos: list[EvolucaoIraPeriodoItem] = []
        for (_ano, _sem, p_id, p_cod), pares in sorted(grupos_periodo.items()):
            n_val = len(pares)
            soma_notas = sum(nota for nota, _ch in pares)
            soma_ch = sum(ch for _nota, ch in pares if ch > 0)
            ira_periodo = (
                round(sum(nota * ch for nota, ch in pares if ch > 0) / soma_ch, 2)
                if soma_ch > 0
                else (round(soma_notas / n_val, 2) if n_val > 0 else None)
            )
            evolucao_periodos.append(
                EvolucaoIraPeriodoItem(
                    periodo_letivo_id=p_id,
                    periodo_letivo_codigo=p_cod,
                    ira_medio=ira_periodo,
                    media_notas=round(soma_notas / n_val, 2) if n_val > 0 else None,
                    total_avaliados=n_val,
                )
            )

        alertas.sort(key=lambda item: (item.media_final if item.media_final is not None else 10.0, item.matricula))

        return DashboardNotasResposta(
            recorte=self._construir_recorte(usuario, filtros),
            total_matriculas_recorte=total_matriculas,
            total_avaliados=total_avaliados,
            sem_lancamento_nota=sem_lancamento,
            media_geral=media_geral,
            ira_medio=ira_medio,
            aprovados_nota=aprovados,
            reprovados_nota=reprovados,
            taxa_aprovacao_percentual=taxa_aprovacao,
            taxa_reprovacao_nota_percentual=taxa_reprovacao,
            distribuicao_faixas=distribuicao_faixas,
            por_curso=_montar_agrupamentos(grupos_curso),
            por_disciplina=_montar_agrupamentos(grupos_disciplina),
            por_turma=_montar_agrupamentos(grupos_turma),
            evolucao_periodos=evolucao_periodos,
            alertas_baixo_rendimento=alertas,
        )

    def obter_dashboard_notas(
        self,
        *,
        usuario: UsuarioAutenticado,
        ip_origem: str,
        periodo_letivo_id: Optional[int] = None,
        periodo_letivo_codigo: Optional[str] = None,
        curso_id: Optional[int] = None,
        disciplina_id: Optional[int] = None,
        turma_id: Optional[int] = None,
        turno: Optional[str] = None,
        situacao_academica: Optional[str] = None,
        ultimos_periodos: Optional[int] = None,
    ) -> DashboardNotasResposta:
        """Consolida o dashboard de notas e rendimento acadêmico (US1)."""
        filtros = self._normalizar_e_validar_filtros(
            usuario=usuario,
            ip_origem=ip_origem,
            painel="notas",
            permitir_discente=True,
            periodo_letivo_id=periodo_letivo_id,
            periodo_letivo_codigo=periodo_letivo_codigo,
            curso_id=curso_id,
            disciplina_id=disciplina_id,
            turma_id=turma_id,
            turno=turno,
            situacao_academica=situacao_academica,
            ultimos_periodos=ultimos_periodos,
        )
        linhas = self._buscar_matriculas_filtradas(filtros)
        resposta = self._consolidar_notas_de_linhas(usuario=usuario, filtros=filtros, linhas=linhas)
        self._auditar_consulta_administrativa(
            usuario=usuario,
            filtros=filtros,
            ip_origem=ip_origem,
            painel="notas",
            total_alertas=len(resposta.alertas_baixo_rendimento),
        )
        return resposta

    # ------------------------------------------------------------------
    # Consolidação de Frequências e Alertas de Infrequência (US2)
    # ------------------------------------------------------------------

    @staticmethod
    def _extrair_frequencia_efetiva(linha: dict[str, Any]) -> Optional[float]:
        """Calcula frequência real a partir de RegistroFrequencia ou consolidado; isola CURSANDO sem chamadas."""
        qtd_chamadas = int(linha["qtd_chamadas"])
        total_aulas = int(linha["total_aulas_chamada"])
        if qtd_chamadas > 0 and total_aulas > 0:
            presentes = int(linha["aulas_presentes_chamada"])
            return round((float(presentes) / float(total_aulas)) * 100.0, 2)

        situacao = str(linha["situacao"]).upper()
        perc = round(float(linha["percentual_frequencia"]), 2)
        if situacao != "CURSANDO" or perc < 100.00:
            return perc
        return None

    @staticmethod
    def _classificar_frequencia(percentual: float) -> ClassificacaoFrequenciaEnum:
        if percentual >= FREQUENCIA_ATENCAO_PERCENTUAL:
            return ClassificacaoFrequenciaEnum.REGULAR
        if percentual >= FREQUENCIA_MINIMA_PERCENTUAL:
            return ClassificacaoFrequenciaEnum.ALERTA_FREQUENCIA
        return ClassificacaoFrequenciaEnum.LIMITE_FALTAS_ATINGIDO

    def _consolidar_frequencias_de_linhas(
        self,
        *,
        usuario: UsuarioAutenticado,
        filtros: FiltrosValidados,
        linhas: list[dict[str, Any]],
    ) -> DashboardFrequenciasResposta:
        total_matriculas = len(linhas)
        frequencias_validas: list[float] = []
        regular = 0
        alerta_freq = 0
        limite_atingido = 0
        sem_lancamento = 0

        grupos_curso: dict[tuple[int, str, str], list[Optional[float]]] = defaultdict(list)
        grupos_disciplina: dict[tuple[int, str, str], list[Optional[float]]] = defaultdict(list)
        grupos_turma: dict[tuple[int, str, str], list[Optional[float]]] = defaultdict(list)
        alertas: list[AlertaRiscoAcademicoItem] = []

        for linha in linhas:
            freq = self._extrair_frequencia_efetiva(linha)
            chave_curso = (int(linha["id_curso"]), str(linha["curso_codigo"]), str(linha["curso_nome"]))
            chave_disc = (
                int(linha["id_disciplina"]),
                str(linha["disciplina_codigo"]),
                str(linha["disciplina_nome"]),
            )
            chave_turma = (
                int(linha["id_turma"]),
                str(linha["codigo_turma"]),
                f"{linha['codigo_turma']} — {linha['disciplina_nome']}",
            )
            grupos_curso[chave_curso].append(freq)
            grupos_disciplina[chave_disc].append(freq)
            grupos_turma[chave_turma].append(freq)

            if freq is None:
                sem_lancamento += 1
                continue

            frequencias_validas.append(freq)
            classificacao = self._classificar_frequencia(freq)
            if classificacao == ClassificacaoFrequenciaEnum.REGULAR:
                regular += 1
            elif classificacao == ClassificacaoFrequenciaEnum.ALERTA_FREQUENCIA:
                alerta_freq += 1
                alertas.append(
                    AlertaRiscoAcademicoItem(
                        matricula=int(linha["aluno_matricula"]),
                        nome=str(linha["aluno_nome"]),
                        curso_nome=str(linha["curso_nome"]),
                        turma_codigo=str(linha["codigo_turma"]),
                        disciplina_nome=str(linha["disciplina_nome"]),
                        media_final=self._extrair_nota_efetiva(linha),
                        ira=round(float(linha["aluno_ira"]), 2),
                        percentual_frequencia=freq,
                        classificacao_frequencia=classificacao,
                        motivos_alerta=[classificacao.value],
                    )
                )
            else:
                limite_atingido += 1
                alertas.append(
                    AlertaRiscoAcademicoItem(
                        matricula=int(linha["aluno_matricula"]),
                        nome=str(linha["aluno_nome"]),
                        curso_nome=str(linha["curso_nome"]),
                        turma_codigo=str(linha["codigo_turma"]),
                        disciplina_nome=str(linha["disciplina_nome"]),
                        media_final=self._extrair_nota_efetiva(linha),
                        ira=round(float(linha["aluno_ira"]), 2),
                        percentual_frequencia=freq,
                        classificacao_frequencia=classificacao,
                        motivos_alerta=[classificacao.value],
                    )
                )

        total_com_freq = len(frequencias_validas)
        taxa_media = round(sum(frequencias_validas) / total_com_freq, 2) if total_com_freq > 0 else None

        def _montar_agrupamentos_freq(
            grupos: dict[tuple[int, str, str], list[Optional[float]]],
        ) -> list[AgrupamentoFrequenciaItem]:
            itens: list[AgrupamentoFrequenciaItem] = []
            for (chave_id, codigo, nome), valores in sorted(grupos.items(), key=lambda x: x[0][0]):
                validos = [v for v in valores if v is not None]
                n_val = len(validos)
                c_reg = sum(1 for v in validos if v >= FREQUENCIA_ATENCAO_PERCENTUAL)
                c_alerta = sum(
                    1 for v in validos if FREQUENCIA_MINIMA_PERCENTUAL <= v < FREQUENCIA_ATENCAO_PERCENTUAL
                )
                c_lim = n_val - c_reg - c_alerta
                itens.append(
                    AgrupamentoFrequenciaItem(
                        chave_id=chave_id,
                        codigo=codigo,
                        nome=nome,
                        total_matriculas=len(valores),
                        total_com_frequencia=n_val,
                        sem_lancamento_frequencia=len(valores) - n_val,
                        taxa_media_presenca=round(sum(validos) / n_val, 2) if n_val > 0 else None,
                        regular=c_reg,
                        alerta_frequencia=c_alerta,
                        limite_faltas_atingido=c_lim,
                    )
                )
            return itens

        alertas.sort(
            key=lambda item: (
                item.percentual_frequencia if item.percentual_frequencia is not None else 100.0,
                item.matricula,
            )
        )

        return DashboardFrequenciasResposta(
            recorte=self._construir_recorte(usuario, filtros),
            total_matriculas_recorte=total_matriculas,
            total_com_frequencia=total_com_freq,
            sem_lancamento_frequencia=sem_lancamento,
            taxa_media_presenca=taxa_media,
            distribuicao=DistribuicaoFrequenciaResumo(
                regular=regular,
                alerta_frequencia=alerta_freq,
                limite_faltas_atingido=limite_atingido,
                sem_lancamento_frequencia=sem_lancamento,
            ),
            por_curso=_montar_agrupamentos_freq(grupos_curso),
            por_disciplina=_montar_agrupamentos_freq(grupos_disciplina),
            por_turma=_montar_agrupamentos_freq(grupos_turma),
            total_alertas_frequencia=len(alertas),
            alertas_frequencia=alertas,
        )

    def obter_dashboard_frequencias(
        self,
        *,
        usuario: UsuarioAutenticado,
        ip_origem: str,
        periodo_letivo_id: Optional[int] = None,
        periodo_letivo_codigo: Optional[str] = None,
        curso_id: Optional[int] = None,
        disciplina_id: Optional[int] = None,
        turma_id: Optional[int] = None,
        turno: Optional[str] = None,
        situacao_academica: Optional[str] = None,
        ultimos_periodos: Optional[int] = None,
    ) -> DashboardFrequenciasResposta:
        """Consolida o dashboard de frequências e alertas preventivos de infrequência (US2)."""
        filtros = self._normalizar_e_validar_filtros(
            usuario=usuario,
            ip_origem=ip_origem,
            painel="frequencias",
            permitir_discente=True,
            periodo_letivo_id=periodo_letivo_id,
            periodo_letivo_codigo=periodo_letivo_codigo,
            curso_id=curso_id,
            disciplina_id=disciplina_id,
            turma_id=turma_id,
            turno=turno,
            situacao_academica=situacao_academica,
            ultimos_periodos=ultimos_periodos,
        )
        linhas = self._buscar_matriculas_filtradas(filtros)
        resposta = self._consolidar_frequencias_de_linhas(usuario=usuario, filtros=filtros, linhas=linhas)
        self._auditar_consulta_administrativa(
            usuario=usuario,
            filtros=filtros,
            ip_origem=ip_origem,
            painel="frequencias",
            total_alertas=resposta.total_alertas_frequencia,
        )
        return resposta

    # ------------------------------------------------------------------
    # Consolidação de Quantidade de Alunos e Evolução de Vínculos (US3)
    # ------------------------------------------------------------------

    def _consolidar_alunos_de_dados(
        self,
        *,
        usuario: UsuarioAutenticado,
        filtros: FiltrosValidados,
        linhas_matriculas: list[dict[str, Any]],
    ) -> DashboardAlunosResposta:
        turmas = self.repo.listar_turmas_analiticas(
            escopo_tipo=filtros.escopo.escopo.value,
            aluno_matricula=filtros.escopo.aluno_matricula_restrita,
            professor_id=filtros.escopo.professor_id_restrito,
            cursos_permitidos_ids=filtros.escopo.cursos_permitidos_ids,
            periodo_letivo_id=filtros.periodo_letivo_id,
            periodos_janela_ids=filtros.periodos_janela_ids,
            curso_id=filtros.curso_id,
            disciplina_id=filtros.disciplina_id,
            turma_id=filtros.turma_id,
            turno=filtros.turno.value if filtros.turno else None,
        )
        evasoes_por_periodo = self.repo.contar_evasoes_deferidas_por_periodo(
            escopo_tipo=filtros.escopo.escopo.value,
            cursos_permitidos_ids=filtros.escopo.cursos_permitidos_ids,
            periodo_letivo_id=filtros.periodo_letivo_id,
            periodos_janela_ids=filtros.periodos_janela_ids,
            curso_id=filtros.curso_id,
            situacao_academica=(
                filtros.situacao_academica.value if filtros.situacao_academica else None
            ),
        )

        tem_filtro_de_turma = any(
            v is not None
            for v in (
                filtros.periodo_letivo_id,
                filtros.periodos_janela_ids,
                filtros.disciplina_id,
                filtros.turma_id,
                filtros.turno,
            )
        )
        usar_tabela_alunos_completa = (
            filtros.escopo.escopo in {EscopoVisibilidadeEnum.INSTITUCIONAL, EscopoVisibilidadeEnum.COORDENACAO}
            and not tem_filtro_de_turma
        )

        # Mapa de alunos únicos -> (status, curso_id, curso_codigo, curso_nome)
        alunos_unicos: dict[int, tuple[str, Optional[int], str, str]] = {}
        if usar_tabela_alunos_completa:
            rows_alunos = self.repo.listar_alunos_vinculados(
                escopo_tipo=filtros.escopo.escopo.value,
                cursos_permitidos_ids=filtros.escopo.cursos_permitidos_ids,
                curso_id=filtros.curso_id,
                situacao_academica=(
                    filtros.situacao_academica.value if filtros.situacao_academica else None
                ),
            )
            for row in rows_alunos:
                alunos_unicos[int(row["matricula"])] = (
                    str(row["status_academico"]).upper(),
                    int(row["curso_id"]) if row["curso_id"] is not None else None,
                    str(row["curso_codigo"] or ""),
                    str(row["curso_nome"] or ""),
                )
        else:
            for linha in linhas_matriculas:
                mat = int(linha["aluno_matricula"])
                if mat not in alunos_unicos:
                    alunos_unicos[mat] = (
                        str(linha["aluno_status_academico"]).upper(),
                        int(linha["id_curso"]),
                        str(linha["curso_codigo"]),
                        str(linha["curso_nome"]),
                    )

        contagem_status: dict[str, int] = {st: 0 for st in STATUS_ACADEMICOS_CANONICOS}
        for status_aluno, _cid, _ccod, _cnome in alunos_unicos.values():
            if status_aluno in contagem_status:
                contagem_status[status_aluno] += 1

        total_alunos_unicos = len(alunos_unicos)
        total_alunos_ativos = contagem_status["ATIVO"]
        total_matriculas_turmas = len(linhas_matriculas)

        # Matrículas por turma, curso, turno e período
        matriculas_por_turma: dict[int, set[int]] = defaultdict(set)
        matriculas_por_curso: dict[int, int] = defaultdict(int)
        alunos_por_curso: dict[tuple[int, str, str], dict[int, str]] = defaultdict(dict)
        alunos_por_turno: dict[str, set[int]] = defaultdict(set)
        matriculas_por_turno: dict[str, int] = defaultdict(int)
        alunos_por_periodo: dict[int, set[int]] = defaultdict(set)
        matriculas_por_periodo: dict[int, int] = defaultdict(int)

        if usar_tabela_alunos_completa:
            for mat, (st, cid, ccod, cnome) in alunos_unicos.items():
                if cid is not None:
                    alunos_por_curso[(cid, ccod, cnome)][mat] = st

        for linha in linhas_matriculas:
            mat = int(linha["aluno_matricula"])
            t_id = int(linha["id_turma"])
            c_id = int(linha["id_curso"])
            c_cod = str(linha["curso_codigo"])
            c_nome = str(linha["curso_nome"])
            turno_val = str(linha["turma_turno"]).upper()
            p_id = int(linha["periodo_letivo_id"])

            matriculas_por_turma[t_id].add(mat)
            matriculas_por_curso[c_id] += 1
            if not usar_tabela_alunos_completa:
                alunos_por_curso[(c_id, c_cod, c_nome)][mat] = str(linha["aluno_status_academico"]).upper()
            alunos_por_turno[turno_val].add(mat)
            matriculas_por_turno[turno_val] += 1
            alunos_por_periodo[p_id].add(mat)
            matriculas_por_periodo[p_id] += 1

        # Agrupamento por turma e turno
        por_turma: list[QuantidadePorTurmaItem] = []
        turmas_por_turno: dict[str, list[dict[str, Any]]] = defaultdict(list)
        turmas_por_periodo: dict[int, int] = defaultdict(int)
        periodos_meta: dict[int, tuple[int, int, str]] = {}

        soma_matriculados_turmas = 0
        soma_vagas_totais = 0

        for t in turmas:
            t_id = int(t["id_turma"])
            vagas = int(t["vagas_totais"])
            qtd_mat = len(matriculas_por_turma.get(t_id, set()))
            soma_matriculados_turmas += qtd_mat
            soma_vagas_totais += vagas
            taxa_ocup = round((qtd_mat / vagas) * 100.0, 2) if vagas > 0 else None

            por_turma.append(
                QuantidadePorTurmaItem(
                    turma_id=t_id,
                    codigo_turma=str(t["codigo_turma"]),
                    disciplina_nome=str(t["disciplina_nome"]),
                    curso_nome=str(t["curso_nome"]),
                    periodo_letivo_codigo=str(t["periodo_letivo_codigo"]),
                    turno=str(t["turno"]).upper(),
                    alunos_matriculados=qtd_mat,
                    vagas_totais=vagas,
                    taxa_ocupacao_percentual=taxa_ocup,
                )
            )
            turmas_por_turno[str(t["turno"]).upper()].append(t)
            p_id = int(t["periodo_letivo_id"])
            turmas_por_periodo[p_id] += 1
            periodos_meta[p_id] = (
                int(t["periodo_ano"]),
                int(t["periodo_semestre"]),
                str(t["periodo_letivo_codigo"]),
            )

        taxa_ocupacao_media = (
            round((soma_matriculados_turmas / soma_vagas_totais) * 100.0, 2)
            if soma_vagas_totais > 0
            else None
        )

        # Por curso
        por_curso: list[QuantidadePorCursoItem] = []
        for (c_id, c_cod, c_nome), mapa_alunos in sorted(alunos_por_curso.items(), key=lambda x: x[0][0]):
            ativos_curso = sum(1 for st in mapa_alunos.values() if st == "ATIVO")
            por_curso.append(
                QuantidadePorCursoItem(
                    curso_id=c_id,
                    codigo_mec=c_cod,
                    curso_nome=c_nome,
                    total_alunos_unicos=len(mapa_alunos),
                    total_alunos_ativos=ativos_curso,
                    total_matriculas_turmas=matriculas_por_curso.get(c_id, 0),
                )
            )

        # Por turno
        por_turno: list[QuantidadePorTurnoItem] = []
        for turno_chave in sorted(turmas_por_turno.keys()):
            lista_t = turmas_por_turno[turno_chave]
            vagas_turno = sum(int(item["vagas_totais"]) for item in lista_t)
            mats_turno = matriculas_por_turno.get(turno_chave, 0)
            por_turno.append(
                QuantidadePorTurnoItem(
                    turno=turno_chave,
                    total_turmas=len(lista_t),
                    total_alunos_unicos=len(alunos_por_turno.get(turno_chave, set())),
                    total_matriculas_turmas=mats_turno,
                    vagas_totais=vagas_turno,
                    taxa_ocupacao_percentual=round((mats_turno / vagas_turno) * 100.0, 2)
                    if vagas_turno > 0
                    else None,
                )
            )

        # Evolução histórica por período letivo
        periodos_evasao_ids = set(evasoes_por_periodo.keys())
        if periodos_evasao_ids - set(periodos_meta.keys()):
            for p_row in self.repo.listar_periodos_ordenados():
                p_id = int(p_row["id_periodo"])
                if p_id in periodos_evasao_ids and p_id not in periodos_meta:
                    periodos_meta[p_id] = (int(p_row["ano"]), int(p_row["semestre"]), str(p_row["codigo"]))

        evolucao_periodos: list[EvolucaoAlunosPeriodoItem] = []
        for p_id, (_ano, _sem, p_cod) in sorted(periodos_meta.items(), key=lambda x: (x[1][0], x[1][1], x[0])):
            evolucao_periodos.append(
                EvolucaoAlunosPeriodoItem(
                    periodo_letivo_id=p_id,
                    periodo_letivo_codigo=p_cod,
                    total_alunos_unicos=len(alunos_por_periodo.get(p_id, set())),
                    total_matriculas_turmas=matriculas_por_periodo.get(p_id, 0),
                    total_turmas=turmas_por_periodo.get(p_id, 0),
                    movimentacoes_evasao_deferidas=evasoes_por_periodo.get(p_id, 0),
                )
            )

        return DashboardAlunosResposta(
            recorte=self._construir_recorte(usuario, filtros),
            total_alunos_unicos=total_alunos_unicos,
            total_alunos_ativos=total_alunos_ativos,
            total_matriculas_turmas=total_matriculas_turmas,
            total_turmas=len(turmas),
            taxa_ocupacao_media_percentual=taxa_ocupacao_media,
            distribuicao_status=DistribuicaoStatusAlunos(**contagem_status),
            por_curso=por_curso,
            por_turno=por_turno,
            por_turma=por_turma,
            evolucao_periodos=evolucao_periodos,
        )

    def obter_dashboard_alunos(
        self,
        *,
        usuario: UsuarioAutenticado,
        ip_origem: str,
        periodo_letivo_id: Optional[int] = None,
        periodo_letivo_codigo: Optional[str] = None,
        curso_id: Optional[int] = None,
        disciplina_id: Optional[int] = None,
        turma_id: Optional[int] = None,
        turno: Optional[str] = None,
        situacao_academica: Optional[str] = None,
        ultimos_periodos: Optional[int] = None,
    ) -> DashboardAlunosResposta:
        """Consolida o dashboard de quantidade de alunos, ocupação e evolução de vínculos (US3)."""
        filtros = self._normalizar_e_validar_filtros(
            usuario=usuario,
            ip_origem=ip_origem,
            painel="alunos",
            permitir_discente=False,
            periodo_letivo_id=periodo_letivo_id,
            periodo_letivo_codigo=periodo_letivo_codigo,
            curso_id=curso_id,
            disciplina_id=disciplina_id,
            turma_id=turma_id,
            turno=turno,
            situacao_academica=situacao_academica,
            ultimos_periodos=ultimos_periodos,
        )
        linhas = self._buscar_matriculas_filtradas(filtros)
        resposta = self._consolidar_alunos_de_dados(usuario=usuario, filtros=filtros, linhas_matriculas=linhas)
        self._auditar_consulta_administrativa(
            usuario=usuario,
            filtros=filtros,
            ip_origem=ip_origem,
            painel="alunos",
            total_alertas=0,
        )
        return resposta

    # ------------------------------------------------------------------
    # Visão Executiva Unificada e Consulta de Auditoria (US4)
    # ------------------------------------------------------------------

    def obter_resumo_executivo(
        self,
        *,
        usuario: UsuarioAutenticado,
        ip_origem: str,
        periodo_letivo_id: Optional[int] = None,
        periodo_letivo_codigo: Optional[str] = None,
        curso_id: Optional[int] = None,
        disciplina_id: Optional[int] = None,
        turma_id: Optional[int] = None,
        turno: Optional[str] = None,
        situacao_academica: Optional[str] = None,
        ultimos_periodos: Optional[int] = None,
    ) -> DashboardResumoResposta:
        """Consolida o resumo executivo unificado coerente com os três painéis temáticos (US4)."""
        filtros = self._normalizar_e_validar_filtros(
            usuario=usuario,
            ip_origem=ip_origem,
            painel="resumo",
            permitir_discente=True,
            periodo_letivo_id=periodo_letivo_id,
            periodo_letivo_codigo=periodo_letivo_codigo,
            curso_id=curso_id,
            disciplina_id=disciplina_id,
            turma_id=turma_id,
            turno=turno,
            situacao_academica=situacao_academica,
            ultimos_periodos=ultimos_periodos,
        )
        linhas = self._buscar_matriculas_filtradas(filtros)
        notas = self._consolidar_notas_de_linhas(usuario=usuario, filtros=filtros, linhas=linhas)
        frequencias = self._consolidar_frequencias_de_linhas(usuario=usuario, filtros=filtros, linhas=linhas)

        chaves_risco: set[tuple[int, Optional[str]]] = set()
        for item in notas.alertas_baixo_rendimento:
            chaves_risco.add((item.matricula, item.turma_codigo))
        for item in frequencias.alertas_frequencia:
            chaves_risco.add((item.matricula, item.turma_codigo))
        total_alertas_risco = len(chaves_risco)

        if filtros.escopo.escopo == EscopoVisibilidadeEnum.DISCENTE:
            turmas_discente = {int(l["id_turma"]) for l in linhas}
            status_real = (usuario.aluno_status_academico or "").upper()
            eh_ativo = (
                status_real == "ATIVO"
                if status_real
                else any(str(l["aluno_status_academico"]).upper() == "ATIVO" for l in linhas)
            )
            resposta = DashboardResumoResposta(
                recorte=self._construir_recorte(usuario, filtros),
                total_alunos_unicos=1,
                total_alunos_ativos=1 if eh_ativo else 0,
                total_matriculas_turmas=len(linhas),
                total_turmas=len(turmas_discente),
                taxa_ocupacao_media_percentual=None,
                media_geral_notas=notas.media_geral,
                ira_medio=notas.ira_medio,
                taxa_aprovacao_percentual=notas.taxa_aprovacao_percentual,
                taxa_media_presenca=frequencias.taxa_media_presenca,
                total_em_alerta_frequencia=frequencias.distribuicao.alerta_frequencia,
                total_limite_faltas_atingido=frequencias.distribuicao.limite_faltas_atingido,
                total_alertas_risco=total_alertas_risco,
                distribuicao_status_alunos=None,
            )
            return resposta

        alunos = self._consolidar_alunos_de_dados(usuario=usuario, filtros=filtros, linhas_matriculas=linhas)
        resposta = DashboardResumoResposta(
            recorte=self._construir_recorte(usuario, filtros),
            total_alunos_unicos=alunos.total_alunos_unicos,
            total_alunos_ativos=alunos.total_alunos_ativos,
            total_matriculas_turmas=alunos.total_matriculas_turmas,
            total_turmas=alunos.total_turmas,
            taxa_ocupacao_media_percentual=alunos.taxa_ocupacao_media_percentual,
            media_geral_notas=notas.media_geral,
            ira_medio=notas.ira_medio,
            taxa_aprovacao_percentual=notas.taxa_aprovacao_percentual,
            taxa_media_presenca=frequencias.taxa_media_presenca,
            total_em_alerta_frequencia=frequencias.distribuicao.alerta_frequencia,
            total_limite_faltas_atingido=frequencias.distribuicao.limite_faltas_atingido,
            total_alertas_risco=total_alertas_risco,
            distribuicao_status_alunos=alunos.distribuicao_status,
        )
        self._auditar_consulta_administrativa(
            usuario=usuario,
            filtros=filtros,
            ip_origem=ip_origem,
            painel="resumo",
            total_alertas=total_alertas_risco,
        )
        return resposta

    def listar_auditoria(
        self,
        *,
        acao: Optional[str] = None,
        limite: int = 50,
    ) -> list[EventoAuditoriaDashboardResposta]:
        """Retorna eventos imutáveis da trilha de auditoria do módulo de dashboards."""
        if acao is not None:
            try:
                acao_validada = AcaoAuditoriaDashboardEnum(acao.strip().upper()).value
            except ValueError as exc:
                raise ErroNegocioDashboard(
                    422,
                    "Ação de auditoria inválida. Valores permitidos: CONSULTA_DASHBOARD_ADMINISTRATIVO, ACESSO_NEGADO_RBAC.",
                ) from exc
        else:
            acao_validada = None

        rows = self.repo.listar_auditoria(acao=acao_validada, limite=limite)
        return [EventoAuditoriaDashboardResposta(**row) for row in rows]
