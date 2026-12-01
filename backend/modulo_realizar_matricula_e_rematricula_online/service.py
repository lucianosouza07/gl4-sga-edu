"""Motor de regras de negócio para Matrícula e Rematrícula Online (SGA-28)."""

from datetime import date, datetime, timezone
import hmac
from typing import Any, Optional
from fastapi import HTTPException, status

try:
    from .crypto_service import calcular_hash_sha256
    from .repository import (
        ErroTransacionalConflito,
        MatriculaOnlineRepository,
    )
    from .schemas import (
        CancelamentoMatriculaEntrada,
        CancelamentoMatriculaSaida,
        CodigoImpedimentoEnum,
        ComprovanteMatriculaSaida,
        ComprovanteResumoSaida,
        ComprovanteTurmaItemSaida,
        ConfirmacaoMatriculaEntrada,
        ConfirmacaoMatriculaSaida,
        EventoAuditoriaMatriculaSaida,
        GradeMatriculadaSaida,
        HorarioItemSaida,
        ImpedimentoSaida,
        ListaAuditoriaMatriculaSaida,
        ListaComprovantesSaida,
        MatriculaEfetivadaItemSaida,
        MatriculaGradeItemSaida,
        OfertaMatriculaSaida,
        OfertaTurmaItemSaida,
        PERFIL_ALUNO,
        PendenciaFinanceiraItemSaida,
        SITUACOES_CUMPRIDAS,
        STATUS_ADIMPLENCIA_IMPEDITIVO,
        STATUS_ADIMPLENCIA_LIBERADO,
        STATUS_COBRANCA_IMPEDITIVO,
        STATUS_PERIODO_ABERTO,
        SituacaoFinanceiraSaida,
        SolicitacaoMatriculaEntrada,
        TipoOperacaoMatriculaEnum,
        TurmaAvaliadaSaida,
        ValidacaoMatriculaSaida,
        ValidacaoPublicaComprovanteSaida,
    )
    from .security import UsuarioAutenticado
except ImportError:
    from crypto_service import calcular_hash_sha256
    from repository import (
        ErroTransacionalConflito,
        MatriculaOnlineRepository,
    )
    from schemas import (
        CancelamentoMatriculaEntrada,
        CancelamentoMatriculaSaida,
        CodigoImpedimentoEnum,
        ComprovanteMatriculaSaida,
        ComprovanteResumoSaida,
        ComprovanteTurmaItemSaida,
        ConfirmacaoMatriculaEntrada,
        ConfirmacaoMatriculaSaida,
        EventoAuditoriaMatriculaSaida,
        GradeMatriculadaSaida,
        HorarioItemSaida,
        ImpedimentoSaida,
        ListaAuditoriaMatriculaSaida,
        ListaComprovantesSaida,
        MatriculaEfetivadaItemSaida,
        MatriculaGradeItemSaida,
        OfertaMatriculaSaida,
        OfertaTurmaItemSaida,
        PERFIL_ALUNO,
        PendenciaFinanceiraItemSaida,
        SITUACOES_CUMPRIDAS,
        STATUS_ADIMPLENCIA_IMPEDITIVO,
        STATUS_ADIMPLENCIA_LIBERADO,
        STATUS_COBRANCA_IMPEDITIVO,
        STATUS_PERIODO_ABERTO,
        SituacaoFinanceiraSaida,
        SolicitacaoMatriculaEntrada,
        TipoOperacaoMatriculaEnum,
        TurmaAvaliadaSaida,
        ValidacaoMatriculaSaida,
        ValidacaoPublicaComprovanteSaida,
    )
    from security import UsuarioAutenticado

HTTP_422 = getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422)


def _minutos(hhmm: str) -> int:
    horas_str, minutos_str = hhmm.strip().split(":", 1)
    return int(horas_str) * 60 + int(minutos_str)


def horarios_colidem(h1: dict[str, Any], h2: dict[str, Any]) -> bool:
    """Detecta interseção estrita [inicio, fim) no mesmo dia da semana (contíguos não colidem)."""
    if int(h1["dia_semana"]) != int(h2["dia_semana"]):
        return False
    ini1, fim1 = _minutos(str(h1["hora_inicio"])), _minutos(str(h1["hora_fim"]))
    ini2, fim2 = _minutos(str(h2["hora_inicio"])), _minutos(str(h2["hora_fim"]))
    return ini1 < fim2 and ini2 < fim1


def expandir_disciplinas_cumpridas(
    cumpridas_diretas: set[int], equivalencias_ativas: list[tuple[int, int]]
) -> set[int]:
    """Expande disciplinas concluídas/dispensadas aplicando o fecho de equivalências ativas."""
    expandido = set(cumpridas_diretas)
    alterou = True
    while alterou:
        alterou = False
        for origem_id, equiv_id in equivalencias_ativas:
            if origem_id in expandido and equiv_id not in expandido:
                expandido.add(equiv_id)
                alterou = True
            if equiv_id in expandido and origem_id not in expandido:
                expandido.add(origem_id)
                alterou = True
    return expandido


class MatriculaOnlineService:
    """Orquestrador das regras de oferta, elegibilidade, efetivação, ajuste e comprovantes."""

    def __init__(self, repo: MatriculaOnlineRepository) -> None:
        self.repo = repo

    def _obter_aluno_e_periodo(
        self, aluno_matricula: int, periodo_letivo_id: int
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        aluno = self.repo.buscar_aluno_por_matricula(aluno_matricula)
        if aluno is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Estudante com matrícula {aluno_matricula} não encontrado.",
            )
        periodo = self.repo.buscar_periodo_letivo(periodo_letivo_id)
        if periodo is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Período letivo {periodo_letivo_id} não encontrado.",
            )
        return aluno, periodo

    def _avaliar_situacao_financeira(
        self,
        aluno_matricula: int,
        tipo_operacao: TipoOperacaoMatriculaEnum,
        data_referencia: Optional[date] = None,
    ) -> SituacaoFinanceiraSaida:
        hoje_iso = (data_referencia or datetime.now(timezone.utc).date()).isoformat()
        contratos, cobrancas = self.repo.listar_contratos_e_cobrancas_aluno(
            aluno_matricula
        )

        if not contratos:
            if tipo_operacao == TipoOperacaoMatriculaEnum.MATRICULA_INICIAL:
                return SituacaoFinanceiraSaida(
                    elegivel=True,
                    status="SEM_CONTRATO_ANTERIOR",
                    pendencias=[],
                )
            return SituacaoFinanceiraSaida(
                elegivel=True,
                status="ADIMPLENTE",
                pendencias=[],
            )

        pendencias: list[PendenciaFinanceiraItemSaida] = []
        existe_desbloqueio = False

        for contrato in contratos:
            situacao = str(contrato["situacao_adimplencia"]).upper()
            if situacao in STATUS_ADIMPLENCIA_LIBERADO:
                existe_desbloqueio = True
            if situacao in STATUS_ADIMPLENCIA_IMPEDITIVO:
                pendencias.append(
                    PendenciaFinanceiraItemSaida(
                        numero_contrato=str(contrato["numero_contrato"]),
                        situacao_adimplencia=situacao,
                        motivo=(
                            f"Contrato {contrato['numero_contrato']} encontra-se em situação "
                            f"{situacao}, impedindo a efetivação até regularização ou desbloqueio."
                        ),
                    )
                )

        if tipo_operacao == TipoOperacaoMatriculaEnum.REMATRICULA:
            for cobranca in cobrancas:
                sit_contrato = str(cobranca["situacao_adimplencia"]).upper()
                if sit_contrato in STATUS_ADIMPLENCIA_LIBERADO:
                    continue
                status_cob = str(cobranca["status_cobranca"]).upper()
                vencimento = str(cobranca["data_vencimento"])
                if status_cob in STATUS_COBRANCA_IMPEDITIVO or (
                    status_cob == "PENDENTE" and vencimento < hoje_iso
                ):
                    pendencias.append(
                        PendenciaFinanceiraItemSaida(
                            numero_contrato=str(cobranca["numero_contrato"]),
                            situacao_adimplencia=sit_contrato,
                            competencia=str(cobranca["competencia"]),
                            numero_parcela=int(cobranca["numero_parcela"]),
                            data_vencimento=vencimento,
                            status_cobranca=status_cob,
                            motivo=(
                                f"Parcela {cobranca['numero_parcela']} ({cobranca['competencia']}) "
                                f"com vencimento em {vencimento} encontra-se em situação {status_cob}."
                            ),
                        )
                    )

        if pendencias:
            return SituacaoFinanceiraSaida(
                elegivel=False,
                status="INADIMPLENTE",
                pendencias=pendencias,
            )

        return SituacaoFinanceiraSaida(
            elegivel=True,
            status="DESBLOQUEADO" if existe_desbloqueio else "ADIMPLENTE",
            pendencias=[],
        )

    def _carregar_contexto_academico(
        self, aluno_matricula: int, periodo_letivo_id: int
    ) -> dict[str, Any]:
        historico = self.repo.listar_historico_matriculas_aluno(aluno_matricula)
        equivalencias = self.repo.listar_equivalencias_ativas()

        cumpridas_diretas: set[int] = set()
        cursando_periodo: list[dict[str, Any]] = []
        turmas_cursando_ids: set[int] = set()
        disciplinas_cursando_ids: set[int] = set()

        for item in historico:
            sit = str(item["situacao"]).upper()
            disc_id = int(item["disciplina_id"])
            if sit in SITUACOES_CUMPRIDAS:
                cumpridas_diretas.add(disc_id)
            if int(item["periodo_letivo_id"]) == periodo_letivo_id and sit == "CURSANDO":
                cursando_periodo.append(item)
                turmas_cursando_ids.add(int(item["turma_id"]))
                disciplinas_cursando_ids.add(disc_id)

        cumpridas_expandidas = expandir_disciplinas_cumpridas(
            cumpridas_diretas, equivalencias
        )

        return {
            "historico": historico,
            "cumpridas_diretas": cumpridas_diretas,
            "cumpridas_expandidas": cumpridas_expandidas,
            "cursando_periodo": cursando_periodo,
            "turmas_cursando_ids": turmas_cursando_ids,
            "disciplinas_cursando_ids": disciplinas_cursando_ids,
        }

    def _verificar_impedimentos_gerais(
        self,
        aluno: dict[str, Any],
        periodo: dict[str, Any],
        situacao_financeira: SituacaoFinanceiraSaida,
    ) -> list[ImpedimentoSaida]:
        impedimentos: list[ImpedimentoSaida] = []
        status_acad = str(aluno["status_academico"]).upper()
        if status_acad != "ATIVO":
            impedimentos.append(
                ImpedimentoSaida(
                    codigo=CodigoImpedimentoEnum.ALUNO_INATIVO,
                    mensagem=(
                        f"Estudante com situação acadêmica '{status_acad}' não está apto "
                        "a realizar matrícula ou rematrícula."
                    ),
                )
            )
        if aluno.get("curso_id") is None:
            impedimentos.append(
                ImpedimentoSaida(
                    codigo=CodigoImpedimentoEnum.ALUNO_INATIVO,
                    mensagem="Estudante não possui curso vinculado para oferta de matrícula.",
                )
            )
        status_periodo = str(periodo["status_periodo"]).upper()
        if status_periodo not in STATUS_PERIODO_ABERTO:
            impedimentos.append(
                ImpedimentoSaida(
                    codigo=CodigoImpedimentoEnum.PERIODO_FECHADO,
                    mensagem=(
                        f"Período letivo {periodo['codigo']} está em situação '{status_periodo}' "
                        "e não aceita operações de matrícula."
                    ),
                )
            )
        if not situacao_financeira.elegivel:
            impedimentos.append(
                ImpedimentoSaida(
                    codigo=CodigoImpedimentoEnum.PENDENCIA_FINANCEIRA,
                    mensagem=(
                        f"Existem {len(situacao_financeira.pendencias)} pendência(s) financeira(s) "
                        "impeditiva(s) para a operação solicitada."
                    ),
                )
            )
        return impedimentos

    # ------------------------------------------------------------------
    # US1: Consulta de Oferta Elegível e Pré-Validação
    # ------------------------------------------------------------------

    def consultar_oferta(
        self,
        aluno_matricula: int,
        periodo_letivo_id: int,
        tipo_operacao: TipoOperacaoMatriculaEnum = TipoOperacaoMatriculaEnum.REMATRICULA,
        disciplina_id: Optional[int] = None,
        turno: Optional[str] = None,
        semestre_ideal: Optional[int] = None,
        codigo_turma: Optional[str] = None,
    ) -> OfertaMatriculaSaida:
        aluno, periodo = self._obter_aluno_e_periodo(aluno_matricula, periodo_letivo_id)
        situacao_financeira = self._avaliar_situacao_financeira(
            aluno_matricula, tipo_operacao
        )
        impedimentos_gerais = self._verificar_impedimentos_gerais(
            aluno, periodo, situacao_financeira
        )

        if aluno.get("curso_id") is None:
            return OfertaMatriculaSaida(
                aluno_matricula=int(aluno["matricula"]),
                aluno_nome=str(aluno["nome"] or ""),
                curso_id=None,
                curso_nome=None,
                status_academico=str(aluno["status_academico"]),
                periodo_letivo_id=int(periodo["id_periodo"]),
                periodo_codigo=str(periodo["codigo"]),
                periodo_status=str(periodo["status_periodo"]),
                tipo_operacao=tipo_operacao,
                situacao_financeira=situacao_financeira,
                total_turmas=0,
                turmas=[],
            )

        todas_ofertas_curso = self.repo.listar_turmas_oferta_curso(
            curso_id=int(aluno["curso_id"]),
            periodo_letivo_id=periodo_letivo_id,
        )
        disciplinas_ofertadas_abertas = {
            int(t["disciplina_id"])
            for t in todas_ofertas_curso
            if str(t["status_turma"]).upper() == "ABERTA"
            and int(t["vagas_ocupadas"]) < int(t["vagas_totais"])
        }

        turmas_filtradas = self.repo.listar_turmas_oferta_curso(
            curso_id=int(aluno["curso_id"]),
            periodo_letivo_id=periodo_letivo_id,
            disciplina_id=disciplina_id,
            turno=turno,
            semestre_ideal=semestre_ideal,
            codigo_turma=codigo_turma,
        )
        ctx = self._carregar_contexto_academico(aluno_matricula, periodo_letivo_id)
        prereq_map = self.repo.listar_prerequisitos_por_disciplinas(
            [int(t["disciplina_id"]) for t in turmas_filtradas]
        )

        itens_saida: list[OfertaTurmaItemSaida] = []
        for turma in turmas_filtradas:
            tid = int(turma["id_turma"])
            did = int(turma["disciplina_id"])
            vagas_totais = int(turma["vagas_totais"])
            vagas_ocupadas = int(turma["vagas_ocupadas"])
            vagas_disp = max(0, vagas_totais - vagas_ocupadas)
            ja_matriculado = tid in ctx["turmas_cursando_ids"]
            bloqueios: list[ImpedimentoSaida] = list(impedimentos_gerais)

            if str(turma["status_turma"]).upper() != "ABERTA":
                bloqueios.append(
                    ImpedimentoSaida(
                        codigo=CodigoImpedimentoEnum.TURMA_NAO_ABERTA,
                        mensagem=f"Turma {turma['codigo_turma']} está com situação {turma['status_turma']}.",
                    )
                )
            if vagas_disp <= 0 and not ja_matriculado:
                bloqueios.append(
                    ImpedimentoSaida(
                        codigo=CodigoImpedimentoEnum.SEM_VAGAS,
                        mensagem=f"Turma {turma['codigo_turma']} não possui vagas disponíveis.",
                    )
                )
            if ja_matriculado:
                bloqueios.append(
                    ImpedimentoSaida(
                        codigo=CodigoImpedimentoEnum.TURMA_DUPLICADA,
                        mensagem=f"Estudante já está matriculado na turma {turma['codigo_turma']}.",
                    )
                )
            elif did in ctx["disciplinas_cursando_ids"]:
                bloqueios.append(
                    ImpedimentoSaida(
                        codigo=CodigoImpedimentoEnum.DISCIPLINA_DUPLICADA,
                        mensagem=f"Estudante já cursa outra turma da disciplina {turma['disciplina_nome']} neste período.",
                    )
                )

            if did in ctx["cumpridas_expandidas"]:
                bloqueios.append(
                    ImpedimentoSaida(
                        codigo=CodigoImpedimentoEnum.DISCIPLINA_JA_CUMPRIDA,
                        mensagem=f"Disciplina {turma['disciplina_nome']} já foi concluída ou dispensada.",
                    )
                )

            for req in prereq_map.get(did, []):
                req_id = int(req["requisito_disciplina_id"])
                tipo_req = str(req["tipo_requisito"]).upper()
                if tipo_req == "PRE_REQUISITO":
                    if req_id not in ctx["cumpridas_expandidas"]:
                        bloqueios.append(
                            ImpedimentoSaida(
                                codigo=CodigoImpedimentoEnum.PREREQUISITO_PENDENTE,
                                mensagem=(
                                    f"Pré-requisito pendente: {req['requisito_codigo']} - "
                                    f"{req['requisito_nome']}."
                                ),
                            )
                        )
                elif tipo_req == "CORREQUISITO":
                    if (
                        req_id not in ctx["cumpridas_expandidas"]
                        and req_id not in ctx["disciplinas_cursando_ids"]
                        and req_id not in disciplinas_ofertadas_abertas
                    ):
                        bloqueios.append(
                            ImpedimentoSaida(
                                codigo=CodigoImpedimentoEnum.CORREQUISITO_PENDENTE,
                                mensagem=(
                                    f"Correquisito obrigatório indisponível na oferta do período: "
                                    f"{req['requisito_codigo']} - {req['requisito_nome']}."
                                ),
                            )
                        )

            if not ja_matriculado:
                for ativa in ctx["cursando_periodo"]:
                    for h_of in turma["horarios"]:
                        for h_at in ativa["horarios"]:
                            if horarios_colidem(h_of, h_at):
                                bloqueios.append(
                                    ImpedimentoSaida(
                                        codigo=CodigoImpedimentoEnum.CHOQUE_HORARIO,
                                        mensagem=(
                                            f"Choque de horário no dia {h_of['dia_semana']} "
                                            f"({h_of['hora_inicio']}-{h_of['hora_fim']}) com a turma "
                                            f"já matriculada {ativa['codigo_turma']} "
                                            f"({h_at['hora_inicio']}-{h_at['hora_fim']})."
                                        ),
                                    )
                                )

            itens_saida.append(
                OfertaTurmaItemSaida(
                    id_turma=tid,
                    codigo_turma=str(turma["codigo_turma"]),
                    disciplina_id=did,
                    disciplina_codigo=str(turma["disciplina_codigo"]),
                    disciplina_nome=str(turma["disciplina_nome"]),
                    semestre_ideal=int(turma["semestre_ideal"]),
                    carga_horaria=int(turma["carga_horaria"]),
                    creditos=int(turma["creditos"]),
                    natureza=str(turma["natureza"]),
                    turno=str(turma["turno"]),
                    status_turma=str(turma["status_turma"]),
                    professor_nome=turma["professor_nome"],
                    sala_codigo=turma["sala_codigo"],
                    vagas_totais=vagas_totais,
                    vagas_ocupadas=vagas_ocupadas,
                    vagas_disponiveis=vagas_disp,
                    horarios=[HorarioItemSaida(**h) for h in turma["horarios"]],
                    ja_matriculado=ja_matriculado,
                    elegivel=len(bloqueios) == 0,
                    motivos_bloqueio=bloqueios,
                )
            )

        return OfertaMatriculaSaida(
            aluno_matricula=int(aluno["matricula"]),
            aluno_nome=str(aluno["nome"] or ""),
            curso_id=int(aluno["curso_id"]),
            curso_nome=aluno["curso_nome"],
            status_academico=str(aluno["status_academico"]),
            periodo_letivo_id=int(periodo["id_periodo"]),
            periodo_codigo=str(periodo["codigo"]),
            periodo_status=str(periodo["status_periodo"]),
            tipo_operacao=tipo_operacao,
            situacao_financeira=situacao_financeira,
            total_turmas=len(itens_saida),
            turmas=itens_saida,
        )

    def _avaliar_lote(
        self,
        aluno: dict[str, Any],
        periodo: dict[str, Any],
        tipo_operacao: TipoOperacaoMatriculaEnum,
        turmas_ids: list[int],
    ) -> tuple[ValidacaoMatriculaSaida, list[dict[str, Any]], list[int]]:
        aluno_matricula = int(aluno["matricula"])
        periodo_id = int(periodo["id_periodo"])

        situacao_financeira = self._avaliar_situacao_financeira(
            aluno_matricula, tipo_operacao
        )
        impedimentos_gerais = self._verificar_impedimentos_gerais(
            aluno, periodo, situacao_financeira
        )
        ctx = self._carregar_contexto_academico(aluno_matricula, periodo_id)
        turmas_map = self.repo.buscar_turmas_por_ids(turmas_ids)
        turmas_inexistentes = [tid for tid in dict.fromkeys(turmas_ids) if tid not in turmas_map]

        disciplinas_presentes = [
            int(t["disciplina_id"]) for t in turmas_map.values()
        ]
        prereq_map = self.repo.listar_prerequisitos_por_disciplinas(
            disciplinas_presentes
        )

        # Conjunto de disciplinas candidatas válidas no lote para satisfazer correquisitos simultâneos
        disciplinas_no_lote: set[int] = {
            int(t["disciplina_id"])
            for t in turmas_map.values()
            if int(t["periodo_letivo_id"]) == periodo_id
            and str(t["status_turma"]).upper() == "ABERTA"
            and aluno.get("curso_id") is not None
            and int(t["curso_id"]) == int(aluno["curso_id"])
            and bool(t["matriz_ativa"])
        }

        # Contagem de duplicidades de turma_id e disciplina_id no próprio lote
        contagem_turmas: dict[int, int] = {}
        turmas_por_disciplina_lote: dict[int, list[int]] = {}
        for tid in turmas_ids:
            contagem_turmas[tid] = contagem_turmas.get(tid, 0) + 1
            if tid in turmas_map:
                did = int(turmas_map[tid]["disciplina_id"])
                lista_d = turmas_por_disciplina_lote.setdefault(did, [])
                if tid not in lista_d:
                    lista_d.append(tid)

        turmas_unicas_presentes = [
            turmas_map[tid] for tid in dict.fromkeys(turmas_ids) if tid in turmas_map
        ]

        avaliacoes: list[TurmaAvaliadaSaida] = []
        vistos_no_lote: set[int] = set()

        for tid in turmas_ids:
            turma = turmas_map.get(tid)
            impedimentos: list[ImpedimentoSaida] = []

            if tid in vistos_no_lote:
                impedimentos.append(
                    ImpedimentoSaida(
                        codigo=CodigoImpedimentoEnum.TURMA_DUPLICADA,
                        mensagem=f"Identificador de turma {tid} repetido na mesma solicitação.",
                    )
                )
                avaliacoes.append(
                    TurmaAvaliadaSaida(
                        turma_id=tid,
                        codigo_turma=str(turma["codigo_turma"]) if turma else None,
                        disciplina_nome=str(turma["disciplina_nome"]) if turma else None,
                        elegivel=False,
                        impedimentos=impedimentos,
                    )
                )
                continue
            vistos_no_lote.add(tid)

            if turma is None:
                impedimentos.append(
                    ImpedimentoSaida(
                        codigo=CodigoImpedimentoEnum.TURMA_NAO_ENCONTRADA,
                        mensagem=f"Turma {tid} não encontrada.",
                    )
                )
                avaliacoes.append(
                    TurmaAvaliadaSaida(
                        turma_id=tid,
                        elegivel=False,
                        impedimentos=impedimentos,
                    )
                )
                continue

            did = int(turma["disciplina_id"])
            codigo_turma = str(turma["codigo_turma"])

            if int(turma["periodo_letivo_id"]) != periodo_id:
                impedimentos.append(
                    ImpedimentoSaida(
                        codigo=CodigoImpedimentoEnum.PERIODO_DIVERGENTE,
                        mensagem=f"Turma {codigo_turma} não pertence ao período letivo {periodo['codigo']}.",
                    )
                )
            if (
                aluno.get("curso_id") is None
                or int(turma["curso_id"]) != int(aluno["curso_id"])
                or not bool(turma["matriz_ativa"])
            ):
                impedimentos.append(
                    ImpedimentoSaida(
                        codigo=CodigoImpedimentoEnum.FORA_DA_MATRIZ,
                        mensagem=(
                            f"Turma {codigo_turma} não pertence à matriz curricular ativa "
                            "do curso do estudante."
                        ),
                    )
                )
            if str(turma["status_turma"]).upper() != "ABERTA":
                impedimentos.append(
                    ImpedimentoSaida(
                        codigo=CodigoImpedimentoEnum.TURMA_NAO_ABERTA,
                        mensagem=f"Turma {codigo_turma} está com situação '{turma['status_turma']}'.",
                    )
                )
            if int(turma["vagas_ocupadas"]) >= int(turma["vagas_totais"]):
                impedimentos.append(
                    ImpedimentoSaida(
                        codigo=CodigoImpedimentoEnum.SEM_VAGAS,
                        mensagem=f"Turma {codigo_turma} não possui vagas disponíveis.",
                    )
                )
            if tid in ctx["turmas_cursando_ids"]:
                impedimentos.append(
                    ImpedimentoSaida(
                        codigo=CodigoImpedimentoEnum.TURMA_DUPLICADA,
                        mensagem=f"Estudante já possui matrícula ativa na turma {codigo_turma}.",
                    )
                )
            elif did in ctx["disciplinas_cursando_ids"]:
                impedimentos.append(
                    ImpedimentoSaida(
                        codigo=CodigoImpedimentoEnum.DISCIPLINA_DUPLICADA,
                        mensagem=(
                            f"Estudante já está cursando outra turma da disciplina "
                            f"{turma['disciplina_nome']} neste período letivo."
                        ),
                    )
                )
            if len(turmas_por_disciplina_lote.get(did, [])) > 1:
                impedimentos.append(
                    ImpedimentoSaida(
                        codigo=CodigoImpedimentoEnum.DISCIPLINA_DUPLICADA,
                        mensagem=(
                            f"Solicitação contém mais de uma turma para a mesma disciplina "
                            f"({turma['disciplina_nome']})."
                        ),
                    )
                )
            if did in ctx["cumpridas_expandidas"]:
                impedimentos.append(
                    ImpedimentoSaida(
                        codigo=CodigoImpedimentoEnum.DISCIPLINA_JA_CUMPRIDA,
                        mensagem=(
                            f"Disciplina {turma['disciplina_nome']} já foi concluída ou dispensada "
                            "pelo estudante."
                        ),
                    )
                )

            # Pré-requisitos e correquisitos
            for req in prereq_map.get(did, []):
                req_id = int(req["requisito_disciplina_id"])
                tipo_req = str(req["tipo_requisito"]).upper()
                if tipo_req == "PRE_REQUISITO":
                    if req_id not in ctx["cumpridas_expandidas"]:
                        impedimentos.append(
                            ImpedimentoSaida(
                                codigo=CodigoImpedimentoEnum.PREREQUISITO_PENDENTE,
                                mensagem=(
                                    f"Pré-requisito não cumprido: {req['requisito_codigo']} - "
                                    f"{req['requisito_nome']}."
                                ),
                            )
                        )
                elif tipo_req == "CORREQUISITO":
                    if (
                        req_id not in ctx["cumpridas_expandidas"]
                        and req_id not in ctx["disciplinas_cursando_ids"]
                        and req_id not in disciplinas_no_lote
                    ):
                        impedimentos.append(
                            ImpedimentoSaida(
                                codigo=CodigoImpedimentoEnum.CORREQUISITO_PENDENTE,
                                mensagem=(
                                    f"Correquisito obrigatório ausente: {req['requisito_codigo']} - "
                                    f"{req['requisito_nome']} deve ser cursado simultaneamente."
                                ),
                            )
                        )

            # Choques de horário contra turmas já CURSANDO no período
            for ativa in ctx["cursando_periodo"]:
                if int(ativa["turma_id"]) == tid:
                    continue
                for h_sel in turma["horarios"]:
                    for h_at in ativa["horarios"]:
                        if horarios_colidem(h_sel, h_at):
                            impedimentos.append(
                                ImpedimentoSaida(
                                    codigo=CodigoImpedimentoEnum.CHOQUE_HORARIO,
                                    mensagem=(
                                        f"Choque de horário no dia {h_sel['dia_semana']} "
                                        f"({h_sel['hora_inicio']}-{h_sel['hora_fim']}) com a turma "
                                        f"já matriculada {ativa['codigo_turma']} "
                                        f"({h_at['hora_inicio']}-{h_at['hora_fim']})."
                                    ),
                                )
                            )

            # Choques de horário contra outras turmas do mesmo lote
            for outra in turmas_unicas_presentes:
                outra_id = int(outra["id_turma"])
                if outra_id == tid:
                    continue
                for h_sel in turma["horarios"]:
                    for h_outra in outra["horarios"]:
                        if horarios_colidem(h_sel, h_outra):
                            impedimentos.append(
                                ImpedimentoSaida(
                                    codigo=CodigoImpedimentoEnum.CHOQUE_HORARIO,
                                    mensagem=(
                                        f"Choque de horário no dia {h_sel['dia_semana']} "
                                        f"({h_sel['hora_inicio']}-{h_sel['hora_fim']}) com a turma "
                                        f"{outra['codigo_turma']} "
                                        f"({h_outra['hora_inicio']}-{h_outra['hora_fim']})."
                                    ),
                                )
                            )

            avaliacoes.append(
                TurmaAvaliadaSaida(
                    turma_id=tid,
                    codigo_turma=codigo_turma,
                    disciplina_nome=str(turma["disciplina_nome"]),
                    elegivel=len(impedimentos) == 0,
                    impedimentos=impedimentos,
                )
            )

        lote_valido = len(impedimentos_gerais) == 0 and all(a.elegivel for a in avaliacoes)
        resultado = ValidacaoMatriculaSaida(
            valido=lote_valido,
            aluno_matricula=aluno_matricula,
            periodo_letivo_id=periodo_id,
            tipo_operacao=tipo_operacao,
            situacao_financeira=situacao_financeira,
            impedimentos_gerais=impedimentos_gerais,
            turmas_avaliadas=avaliacoes,
        )
        return resultado, turmas_unicas_presentes, turmas_inexistentes

    def validar_solicitacao(
        self, aluno_matricula: int, entrada: SolicitacaoMatriculaEntrada
    ) -> ValidacaoMatriculaSaida:
        aluno, periodo = self._obter_aluno_e_periodo(
            aluno_matricula, entrada.periodo_letivo_id
        )
        resultado, _, _ = self._avaliar_lote(
            aluno=aluno,
            periodo=periodo,
            tipo_operacao=entrada.tipo_operacao,
            turmas_ids=entrada.turmas_ids,
        )
        return resultado

    # ------------------------------------------------------------------
    # US2: Efetivação Transacional Atômica
    # ------------------------------------------------------------------

    def confirmar_matricula(
        self,
        aluno_matricula: int,
        entrada: ConfirmacaoMatriculaEntrada,
        ator: UsuarioAutenticado,
        ip_origem: str,
    ) -> ConfirmacaoMatriculaSaida:
        aluno, periodo = self._obter_aluno_e_periodo(
            aluno_matricula, entrada.periodo_letivo_id
        )
        validacao, turmas_unicas, turmas_inexistentes = self._avaliar_lote(
            aluno=aluno,
            periodo=periodo,
            tipo_operacao=entrada.tipo_operacao,
            turmas_ids=entrada.turmas_ids,
        )

        if turmas_inexistentes:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Turma(s) não encontrada(s): {turmas_inexistentes}.",
            )

        if not validacao.valido:
            todos_codigos = [imp.codigo for imp in validacao.impedimentos_gerais]
            for aval in validacao.turmas_avaliadas:
                todos_codigos.extend(imp.codigo for imp in aval.impedimentos)

            status_http = (
                status.HTTP_409_CONFLICT
                if todos_codigos
                and all(c == CodigoImpedimentoEnum.SEM_VAGAS for c in todos_codigos)
                else HTTP_422
            )
            raise HTTPException(
                status_code=status_http,
                detail={
                    "mensagem": "Não foi possível efetivar a matrícula. Nenhuma turma do lote foi gravada.",
                    "impedimentos_gerais": [
                        imp.model_dump(mode="json")
                        for imp in validacao.impedimentos_gerais
                    ],
                    "situacao_financeira": validacao.situacao_financeira.model_dump(
                        mode="json"
                    ),
                    "turmas_avaliadas": [
                        aval.model_dump(mode="json")
                        for aval in validacao.turmas_avaliadas
                    ],
                },
            )

        try:
            resultado_tx = self.repo.confirmar_lote_transacional(
                aluno=aluno,
                periodo=periodo,
                turmas_ordenadas=turmas_unicas,
                tipo_operacao=entrada.tipo_operacao.value,
                emitir_comprovante=entrada.emitir_comprovante,
                usuario_id=ator.usuario_id,
                ip_origem=ip_origem,
            )
        except ErroTransacionalConflito as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "mensagem": exc.mensagem,
                    "codigo": exc.codigo,
                },
            ) from exc

        comp_raw = resultado_tx["comprovante"]
        comp_resumo = (
            ComprovanteResumoSaida(
                id_documento=int(comp_raw["id_documento"]),
                tipo_documento=str(comp_raw["tipo_documento"]),
                codigo_verificacao=str(comp_raw["codigo_verificacao"]),
                hash_sha256=str(comp_raw["hash_sha256"]),
                url_validacao_qrcode=str(comp_raw["url_validacao_qrcode"]),
                emitido_em=str(comp_raw["emitido_em"]),
                valido=bool(comp_raw["valido"]),
            )
            if comp_raw is not None
            else None
        )

        return ConfirmacaoMatriculaSaida(
            status="CONFIRMADA",
            tipo_operacao=entrada.tipo_operacao,
            aluno_matricula=int(aluno["matricula"]),
            aluno_nome=str(aluno["nome"] or ""),
            periodo_letivo_id=int(periodo["id_periodo"]),
            periodo_codigo=str(periodo["codigo"]),
            matriculas_efetivadas=[
                MatriculaEfetivadaItemSaida(
                    id_matricula_turma=int(m["id_matricula_turma"]),
                    turma_id=int(m["turma_id"]),
                    codigo_turma=str(m["codigo_turma"]),
                    disciplina_codigo=str(m["disciplina_codigo"]),
                    disciplina_nome=str(m["disciplina_nome"]),
                    carga_horaria=int(m["carga_horaria"]),
                    situacao=str(m["situacao"]),
                    reativada=bool(m["reativada"]),
                    data_matricula=str(m["data_matricula"]),
                    horarios=[HorarioItemSaida(**h) for h in m["horarios"]],
                )
                for m in resultado_tx["efetivadas"]
            ],
            carga_horaria_total_periodo=int(resultado_tx["carga_horaria_total_periodo"]),
            comprovante=comp_resumo,
        )

    # ------------------------------------------------------------------
    # US4: Consulta de Grade Consolidada e Cancelamento de Turma
    # ------------------------------------------------------------------

    def consultar_grade(
        self,
        aluno_matricula: int,
        periodo_letivo_id: int,
        incluir_canceladas: bool = False,
    ) -> GradeMatriculadaSaida:
        aluno, periodo = self._obter_aluno_e_periodo(aluno_matricula, periodo_letivo_id)
        historico = self.repo.listar_historico_matriculas_aluno(aluno_matricula)
        filtradas = [
            item
            for item in historico
            if int(item["periodo_letivo_id"]) == periodo_letivo_id
            and (incluir_canceladas or str(item["situacao"]).upper() != "CANCELADA")
        ]
        ativas = [
            item for item in filtradas if str(item["situacao"]).upper() == "CURSANDO"
        ]

        return GradeMatriculadaSaida(
            aluno_matricula=int(aluno["matricula"]),
            aluno_nome=str(aluno["nome"] or ""),
            curso_nome=aluno["curso_nome"],
            periodo_letivo_id=int(periodo["id_periodo"]),
            periodo_codigo=str(periodo["codigo"]),
            total_turmas_ativas=len(ativas),
            carga_horaria_total_ativa=sum(int(i["carga_horaria"]) for i in ativas),
            matriculas=[
                MatriculaGradeItemSaida(
                    id_matricula_turma=int(item["id_matricula_turma"]),
                    turma_id=int(item["turma_id"]),
                    codigo_turma=str(item["codigo_turma"]),
                    disciplina_id=int(item["disciplina_id"]),
                    disciplina_codigo=str(item["disciplina_codigo"]),
                    disciplina_nome=str(item["disciplina_nome"]),
                    carga_horaria=int(item["carga_horaria"]),
                    creditos=int(item["creditos"]),
                    professor_nome=item["professor_nome"],
                    sala_codigo=item["sala_codigo"],
                    turno=str(item["turno"]),
                    situacao=str(item["situacao"]),
                    data_matricula=str(item["data_matricula"]),
                    horarios=[HorarioItemSaida(**h) for h in item["horarios"]],
                )
                for item in filtradas
            ],
        )

    def cancelar_matricula_turma(
        self,
        id_matricula_turma: int,
        entrada: Optional[CancelamentoMatriculaEntrada],
        ator: UsuarioAutenticado,
        ip_origem: str,
    ) -> CancelamentoMatriculaSaida:
        mat = self.repo.buscar_matricula_turma_por_id(id_matricula_turma)
        if mat is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Matrícula em turma {id_matricula_turma} não encontrada.",
            )

        aluno_matricula = int(mat["aluno_matricula"])
        if ator.perfil_id == PERFIL_ALUNO and ator.aluno_matricula != aluno_matricula:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Estudantes não têm permissão para cancelar matrículas de terceiros.",
            )

        status_academico = str(mat["aluno_status_academico"]).upper()
        if status_academico != "ATIVO":
            raise HTTPException(
                status_code=HTTP_422,
                detail=(
                    f"Estudante com situação acadêmica '{status_academico}' não está apto "
                    "a realizar ajustes ou cancelamentos de matrícula."
                ),
            )

        status_periodo = str(mat["status_periodo"]).upper()
        if status_periodo not in STATUS_PERIODO_ABERTO:
            raise HTTPException(
                status_code=HTTP_422,
                detail=(
                    f"Período letivo {mat['periodo_codigo']} encontra-se '{status_periodo}' "
                    "e não permite cancelamento de turma."
                ),
            )

        if str(mat["situacao"]).upper() != "CURSANDO":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Matrícula {id_matricula_turma} já está em situação "
                    f"'{mat['situacao']}' e não pode ser cancelada."
                ),
            )

        # Proteção de correquisito: impedir remoção isolada se outra turma CURSANDO depender desta
        periodo_id = int(mat["periodo_letivo_id"])
        disc_cancelada_id = int(mat["disciplina_id"])
        ctx = self._carregar_contexto_academico(aluno_matricula, periodo_id)
        outras_cursando = [
            item
            for item in ctx["cursando_periodo"]
            if int(item["id_matricula_turma"]) != id_matricula_turma
        ]
        if outras_cursando and disc_cancelada_id not in ctx["cumpridas_expandidas"]:
            prereq_outras = self.repo.listar_prerequisitos_por_disciplinas(
                [int(o["disciplina_id"]) for o in outras_cursando]
            )
            dependentes: list[str] = []
            for outra in outras_cursando:
                for req in prereq_outras.get(int(outra["disciplina_id"]), []):
                    if (
                        str(req["tipo_requisito"]).upper() == "CORREQUISITO"
                        and int(req["requisito_disciplina_id"]) == disc_cancelada_id
                    ):
                        dependentes.append(
                            f"{outra['codigo_turma']} ({outra['disciplina_nome']})"
                        )
            if dependentes:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={
                        "codigo": "CORREQUISITO_DEPENDENTE",
                        "mensagem": (
                            f"Não é possível cancelar isoladamente a turma {mat['codigo_turma']}, "
                            f"pois ela é correquisito obrigatório ativo de: {', '.join(dependentes)}."
                        ),
                        "turmas_dependentes": dependentes,
                    },
                )

        motivo = entrada.motivo if entrada is not None else None
        try:
            resultado = self.repo.cancelar_matricula_turma_transacional(
                id_matricula_turma=id_matricula_turma,
                motivo=motivo,
                usuario_id=ator.usuario_id,
                ip_origem=ip_origem,
            )
        except ErroTransacionalConflito as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"codigo": exc.codigo, "mensagem": exc.mensagem},
            ) from exc

        return CancelamentoMatriculaSaida(**resultado)

    # ------------------------------------------------------------------
    # US3: Comprovantes Digitais e Validação Pública QR Code
    # ------------------------------------------------------------------

    def _mapear_comprovante_saida(
        self, raw: dict[str, Any]
    ) -> ComprovanteMatriculaSaida:
        return ComprovanteMatriculaSaida(
            id_documento=int(raw["id_documento"]),
            tipo_documento=str(raw["tipo_documento"]),
            codigo_verificacao=str(raw["codigo_verificacao"]),
            hash_sha256=str(raw["hash_sha256"]),
            url_validacao_qrcode=str(raw["url_validacao_qrcode"]),
            emitido_em=str(raw["emitido_em"]),
            valido=bool(raw["valido"]),
            aluno_matricula=int(raw["aluno_matricula"]),
            aluno_nome=str(raw["aluno_nome"] or ""),
            curso_nome=raw.get("curso_nome"),
            periodo_letivo_id=int(raw["periodo_letivo_id"]),
            periodo_codigo=str(raw["periodo_codigo"]),
            tipo_operacao=str(raw["tipo_operacao"]),
            total_turmas=int(raw["total_turmas"]),
            carga_horaria_total=int(raw["carga_horaria_total"]),
            turmas=[
                ComprovanteTurmaItemSaida(
                    codigo_turma=str(t["codigo_turma"]),
                    disciplina_codigo=str(t["disciplina_codigo"]),
                    disciplina_nome=str(t["disciplina_nome"]),
                    carga_horaria=int(t["carga_horaria"]),
                    turno=str(t["turno"]),
                    professor_nome=t.get("professor_nome"),
                    sala_codigo=t.get("sala_codigo"),
                    horarios=[HorarioItemSaida(**h) for h in t.get("horarios", [])],
                )
                for t in raw.get("turmas", [])
            ],
        )

    def emitir_comprovante(
        self,
        aluno_matricula: int,
        periodo_letivo_id: int,
        ator: UsuarioAutenticado,
        ip_origem: str,
    ) -> ComprovanteMatriculaSaida:
        aluno, periodo = self._obter_aluno_e_periodo(aluno_matricula, periodo_letivo_id)
        try:
            comprovante = self.repo.registrar_comprovante_transacional(
                aluno=aluno,
                periodo=periodo,
                tipo_operacao="REEMISSAO",
                usuario_id=ator.usuario_id,
                ip_origem=ip_origem,
            )
        except ErroTransacionalConflito as exc:
            raise HTTPException(
                status_code=HTTP_422,
                detail=exc.mensagem,
            ) from exc
        return self._mapear_comprovante_saida(comprovante)

    def listar_comprovantes(
        self, aluno_matricula: int, periodo_letivo_id: Optional[int] = None
    ) -> ListaComprovantesSaida:
        aluno = self.repo.buscar_aluno_por_matricula(aluno_matricula)
        if aluno is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Estudante com matrícula {aluno_matricula} não encontrado.",
            )
        if periodo_letivo_id is not None:
            periodo = self.repo.buscar_periodo_letivo(periodo_letivo_id)
            if periodo is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Período letivo {periodo_letivo_id} não encontrado.",
                )

        registros = self.repo.listar_comprovantes_aluno(
            aluno_matricula, periodo_letivo_id
        )
        itens = [self._mapear_comprovante_saida(r) for r in registros]
        return ListaComprovantesSaida(
            aluno_matricula=aluno_matricula,
            total=len(itens),
            comprovantes=itens,
        )

    def validar_comprovante_publico(
        self, codigo_verificacao: str
    ) -> ValidacaoPublicaComprovanteSaida:
        doc = self.repo.buscar_comprovante_por_codigo(codigo_verificacao)
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Comprovante de matrícula não encontrado ou código de verificação inválido.",
            )

        hash_recalculado = calcular_hash_sha256(str(doc["conteudo_canonico_json"]))
        integridade_ok = hmac.compare_digest(hash_recalculado, str(doc["hash_sha256"]))
        valido_final = bool(doc["valido"]) and integridade_ok
        mensagem = (
            "Comprovante de matrícula autêntico e íntegro."
            if valido_final
            else "Comprovante revogado ou com inconsistência de integridade."
        )

        return ValidacaoPublicaComprovanteSaida(
            valido=valido_final,
            codigo_verificacao=str(doc["codigo_verificacao"]),
            tipo_documento=str(doc["tipo_documento"]),
            aluno_matricula=int(doc["aluno_matricula"]),
            aluno_nome=str(doc["aluno_nome"] or ""),
            curso_nome=doc.get("curso_nome"),
            periodo_codigo=str(doc["periodo_codigo"]),
            total_turmas=int(doc["total_turmas"]),
            carga_horaria_total=int(doc["carga_horaria_total"]),
            emitido_em=str(doc["emitido_em"]),
            hash_sha256=str(doc["hash_sha256"]),
            integridade_verificada=integridade_ok,
            mensagem=mensagem,
        )

    # ------------------------------------------------------------------
    # US5: Trilha de Auditoria
    # ------------------------------------------------------------------

    def listar_auditoria(
        self,
        registro_id: Optional[str] = None,
        acao: Optional[str] = None,
        limite: int = 100,
    ) -> ListaAuditoriaMatriculaSaida:
        eventos_raw = self.repo.listar_auditoria(
            registro_id=registro_id, acao=acao, limite=limite
        )
        eventos = [EventoAuditoriaMatriculaSaida(**ev) for ev in eventos_raw]
        return ListaAuditoriaMatriculaSaida(total=len(eventos), eventos=eventos)
