"""Camada de serviço e regras de negócio para emissão de histórico e declarações com QR Code (SGA-30)."""

from datetime import date
import json
from typing import Any, Optional
from fastapi import HTTPException, status

try:
    from . import pdf_qrcode_service
    from .crypto_service import (
        calcular_hash_sha256,
        gerar_assinatura_icp_brasil,
        gerar_codigo_verificacao,
        gerar_url_validacao_qrcode,
        mascarar_nome_lgpd,
        normalizar_codigo_verificacao,
        serializar_conteudo_canonico,
        verificar_assinatura_icp_brasil,
    )
    from .repository import DocumentoDiscenteRepository, utc_now_iso
    from .schemas import (
        FORMATO_ACERVO_PADRAO,
        PERCENTUAL_PROVAVEL_CONCLUINTE,
        PRAZO_GUARDA_DECLARACAO,
        PRAZO_GUARDA_HISTORICO,
        CustodiaMECResposta,
        DeclaracaoAcademicaEntrada,
        DocumentoDiscenteResposta,
        DocumentoDiscenteResumo,
        HistoricoEscolarEntrada,
        ListagemAuditoriaResposta,
        ListagemDocumentosResposta,
        PortariaMECEnum,
        RevogacaoDocumentoEntrada,
        StatusCustodiaEnum,
        StatusValidacaoPublicaEnum,
        TipoDeclaracaoEnum,
        TipoDocumentoDiscenteEnum,
        ValidacaoPublicaLGPDResposta,
        VerificacaoIntegridadeResposta,
        _chave_ordenacao_periodo,
    )
    from .security import (
        UsuarioAutenticado,
        negar_acesso_com_auditoria,
        resolver_matricula_autorizada,
        verificar_permissao_sobre_documento,
    )
except ImportError:
    import pdf_qrcode_service
    from crypto_service import (
        calcular_hash_sha256,
        gerar_assinatura_icp_brasil,
        gerar_codigo_verificacao,
        gerar_url_validacao_qrcode,
        mascarar_nome_lgpd,
        normalizar_codigo_verificacao,
        serializar_conteudo_canonico,
        verificar_assinatura_icp_brasil,
    )
    from repository import DocumentoDiscenteRepository, utc_now_iso
    from schemas import (
        FORMATO_ACERVO_PADRAO,
        PERCENTUAL_PROVAVEL_CONCLUINTE,
        PRAZO_GUARDA_DECLARACAO,
        PRAZO_GUARDA_HISTORICO,
        CustodiaMECResposta,
        DeclaracaoAcademicaEntrada,
        DocumentoDiscenteResposta,
        DocumentoDiscenteResumo,
        HistoricoEscolarEntrada,
        ListagemAuditoriaResposta,
        ListagemDocumentosResposta,
        PortariaMECEnum,
        RevogacaoDocumentoEntrada,
        StatusCustodiaEnum,
        StatusValidacaoPublicaEnum,
        TipoDeclaracaoEnum,
        TipoDocumentoDiscenteEnum,
        ValidacaoPublicaLGPDResposta,
        VerificacaoIntegridadeResposta,
        _chave_ordenacao_periodo,
    )
    from security import (
        UsuarioAutenticado,
        negar_acesso_com_auditoria,
        resolver_matricula_autorizada,
        verificar_permissao_sobre_documento,
    )

_SITUACOES_APROVADAS: frozenset[str] = frozenset({"APROVADO", "APROVEITAMENTO", "DISPENSADO"})
_SITUACOES_IRA: frozenset[str] = frozenset({"APROVADO", "REPROVADO", "REPROVADO_NOTA", "REPROVADO_FALTA"})
_SITUACOES_CURSANDO: frozenset[str] = frozenset({"CURSANDO", "MATRICULADO"})


class DocumentoDiscenteService:
    """Orquestra consolidação acadêmica, PDF/QR Code, custódia MEC, validação LGPD e auditoria."""

    def __init__(self, repo: DocumentoDiscenteRepository) -> None:
        self._repo = repo

    # -------------------------------------------------------------------------
    # Auxiliares de Consolidação Acadêmica e Serialização
    # -------------------------------------------------------------------------

    def _carregar_aluno_com_curso(self, aluno_matricula: int) -> dict[str, Any]:
        aluno = self._repo.buscar_aluno_completo(aluno_matricula)
        if aluno is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Discente não localizado para a matrícula informada.",
            )
        if aluno.get("curso_id") is None or not aluno.get("curso_nome"):
            raise HTTPException(
                status_code=422,
                detail="Discente sem vínculo de curso ativo para emissão documental.",
            )
        return aluno

    def _calcular_resumo_academico(
        self,
        *,
        aluno: dict[str, Any],
        todas_matriculas: list[dict[str, Any]],
        matriculas_escopo: list[dict[str, Any]],
    ) -> dict[str, Any]:
        # IRA ponderado por carga horária sobre disciplinas finalizadas do escopo
        soma_ponderada = 0.0
        soma_pesos = 0
        for item in matriculas_escopo:
            situacao = str(item["situacao"]).upper()
            media = item.get("media_final")
            ch = int(item["carga_horaria"])
            if media is not None and situacao in _SITUACOES_IRA and ch > 0:
                soma_ponderada += float(media) * ch
                soma_pesos += ch
        ira = round(soma_ponderada / soma_pesos, 2) if soma_pesos > 0 else 0.0

        # Carga horária integralizada acumulada do curso (disciplinas distintas aprovadas/aproveitadas)
        ch_por_disciplina_aprovada: dict[str, int] = {}
        for item in todas_matriculas:
            situacao = str(item["situacao"]).upper()
            if situacao in _SITUACOES_APROVADAS:
                codigo = str(item["codigo_disciplina"])
                ch_por_disciplina_aprovada[codigo] = int(item["carga_horaria"])
        ch_integralizada = sum(ch_por_disciplina_aprovada.values())

        ch_minima = int(aluno.get("carga_horaria_minima") or aluno.get("carga_horaria_total") or 0)
        percentual = (
            min(100.0, round((ch_integralizada / ch_minima) * 100.0, 2))
            if ch_minima > 0
            else 0.0
        )

        aprovadas_escopo = sum(
            1 for item in matriculas_escopo if str(item["situacao"]).upper() in _SITUACOES_APROVADAS
        )
        em_curso_escopo = sum(
            1 for item in matriculas_escopo if str(item["situacao"]).upper() in _SITUACOES_CURSANDO
        )
        status_acad = str(aluno["status_academico"]).upper()
        provavel_concluinte = (
            status_acad == "CONCLUIDO"
            or (status_acad == "ATIVO" and percentual >= PERCENTUAL_PROVAVEL_CONCLUINTE)
        )

        return {
            "ira": ira,
            "carga_horaria_integralizada": ch_integralizada,
            "carga_horaria_minima": ch_minima,
            "percentual_integralizacao": percentual,
            "total_disciplinas": len(matriculas_escopo),
            "disciplinas_aprovadas": aprovadas_escopo,
            "disciplinas_em_curso": em_curso_escopo,
            "provavel_concluinte": provavel_concluinte,
        }

    def _montar_resposta_documento(self, doc: dict[str, Any]) -> DocumentoDiscenteResposta:
        conteudo = json.loads(doc["conteudo_canonico_json"])
        doc_id = int(doc["id_documento"])
        return DocumentoDiscenteResposta(
            id_documento=doc_id,
            aluno_matricula=int(doc["aluno_matricula"]),
            aluno_nome=str(doc["aluno_nome"] or "Discente"),
            curso_nome=str(doc["curso_nome"]),
            tipo_documento=TipoDocumentoDiscenteEnum(doc["tipo_documento"]),
            escopo_referencia=str(doc["escopo_referencia"]),
            codigo_verificacao=str(doc["codigo_verificacao"]),
            hash_sha256=str(doc["hash_sha256"]),
            pdf_hash_sha256=str(doc["pdf_hash_sha256"]),
            url_validacao_qrcode=str(doc["url_validacao_qrcode"]),
            url_download_pdf=f"/api/documentos-discentes/{doc_id}/pdf",
            emitido_em=str(doc["emitido_em"]),
            valido=bool(doc["valido"]),
            revogado_em=doc.get("revogado_em"),
            motivo_revogacao=doc.get("motivo_revogacao"),
            custodia_mec=CustodiaMECResposta(
                id_acervo=int(doc["id_acervo"]),
                portaria_referencia=PortariaMECEnum(doc["portaria_referencia"]),
                formato_arquivo=str(doc["formato_arquivo"]),
                assinatura_icp_brasil=str(doc["assinatura_icp_brasil"]),
                carimbo_tempo=str(doc["carimbo_tempo"]),
                prazo_guarda=str(doc["prazo_guarda"]),
                status_custodia=StatusCustodiaEnum(doc["status_custodia"]),
            ),
            conteudo_consolidado=conteudo,
        )

    # -------------------------------------------------------------------------
    # US1 — Emissão de Histórico Escolar Digital com QR Code
    # -------------------------------------------------------------------------

    def emitir_historico_escolar(
        self,
        *,
        entrada: HistoricoEscolarEntrada,
        usuario: UsuarioAutenticado,
        ip_origem: str,
    ) -> DocumentoDiscenteResposta:
        matricula = resolver_matricula_autorizada(
            usuario=usuario,
            aluno_matricula_solicitada=entrada.aluno_matricula,
            repo=self._repo,
            ip_origem=ip_origem,
            acao_tentada="EMISSAO_HISTORICO_ESCOLAR",
        )
        aluno = self._carregar_aluno_com_curso(matricula)
        todas_matriculas = self._repo.listar_matriculas_discente(matricula)

        # Filtragem opcional para histórico parcial
        if entrada.periodo_inicio or entrada.periodo_fim:
            chave_ini = _chave_ordenacao_periodo(entrada.periodo_inicio) if entrada.periodo_inicio else None
            chave_fim = _chave_ordenacao_periodo(entrada.periodo_fim) if entrada.periodo_fim else None
            matriculas_escopo = []
            for item in todas_matriculas:
                chave_item = (int(item["ano"]), int(item["semestre"]))
                if chave_ini and chave_item < chave_ini:
                    continue
                if chave_fim and chave_item > chave_fim:
                    continue
                matriculas_escopo.append(item)

            if entrada.periodo_inicio and entrada.periodo_fim:
                escopo_ref = (
                    f"PARCIAL:{entrada.periodo_inicio}"
                    if entrada.periodo_inicio == entrada.periodo_fim
                    else f"PARCIAL:{entrada.periodo_inicio}-{entrada.periodo_fim}"
                )
            elif entrada.periodo_inicio:
                escopo_ref = f"PARCIAL:{entrada.periodo_inicio}+"
            else:
                escopo_ref = f"PARCIAL:ATE-{entrada.periodo_fim}"
        else:
            matriculas_escopo = todas_matriculas
            escopo_ref = "COMPLETO"

        resumo = self._calcular_resumo_academico(
            aluno=aluno,
            todas_matriculas=todas_matriculas,
            matriculas_escopo=matriculas_escopo,
        )

        disciplinas_payload = [
            {
                "periodo_letivo": str(item["periodo_letivo"]),
                "codigo_disciplina": str(item["codigo_disciplina"]),
                "nome_disciplina": str(item["nome_disciplina"]),
                "carga_horaria": int(item["carga_horaria"]),
                "creditos": int(item["creditos"]),
                "natureza": str(item["natureza"]),
                "media_final": round(float(item["media_final"]), 2) if item["media_final"] is not None else None,
                "percentual_frequencia": round(float(item["percentual_frequencia"]), 2),
                "situacao": str(item["situacao"]).upper(),
            }
            for item in matriculas_escopo
        ]

        emitido_em = utc_now_iso()
        tipo_doc = TipoDocumentoDiscenteEnum.HISTORICO_ESCOLAR.value
        codigo_verificacao = gerar_codigo_verificacao(tipo_doc)
        url_validacao = gerar_url_validacao_qrcode(codigo_verificacao)

        conteudo_consolidado: dict[str, Any] = {
            "tipo_documento": tipo_doc,
            "escopo_referencia": escopo_ref,
            "emitido_em": emitido_em,
            "discente": {
                "matricula": int(aluno["matricula"]),
                "nome": str(aluno["aluno_nome"] or "Discente"),
                "status_academico": str(aluno["status_academico"]).upper(),
            },
            "curso": {
                "id_curso": int(aluno["curso_id"]),
                "codigo_mec": str(aluno["codigo_mec"]),
                "nome": str(aluno["curso_nome"]),
                "grau_academico": str(aluno["grau_academico"]),
                "modalidade": str(aluno["modalidade"]),
                "codigo_matriz": aluno.get("codigo_matriz"),
            },
            "resumo_academico": resumo,
            "disciplinas": disciplinas_payload,
            "observacoes": entrada.observacoes,
        }

        conteudo_json = serializar_conteudo_canonico(conteudo_consolidado)
        hash_sha256 = calcular_hash_sha256(conteudo_json)
        assinatura = gerar_assinatura_icp_brasil(
            hash_sha256=hash_sha256,
            carimbo_tempo=emitido_em,
            portaria_referencia=entrada.portaria_referencia.value,
            codigo_verificacao=codigo_verificacao,
        )

        # Atomicidade (FR-014): gera o PDF antes de abrir transação de persistência
        pdf_bytes = pdf_qrcode_service.gerar_pdf_historico_escolar(
            conteudo=conteudo_consolidado,
            codigo_verificacao=codigo_verificacao,
            hash_sha256=hash_sha256,
            url_validacao=url_validacao,
            emitido_em=emitido_em,
            portaria_referencia=entrada.portaria_referencia.value,
        )
        pdf_hash = calcular_hash_sha256(pdf_bytes)

        doc_id = self._repo.salvar_documento_atomico(
            aluno_matricula=matricula,
            tipo_documento=tipo_doc,
            escopo_referencia=escopo_ref,
            periodo_letivo_codigo=entrada.periodo_fim or entrada.periodo_inicio,
            emitido_por_usuario_id=usuario.usuario_id,
            codigo_verificacao=codigo_verificacao,
            hash_sha256=hash_sha256,
            pdf_hash_sha256=pdf_hash,
            pdf_conteudo=pdf_bytes,
            url_validacao_qrcode=url_validacao,
            emitido_em=emitido_em,
            conteudo_canonico_json=conteudo_json,
            portaria_referencia=entrada.portaria_referencia.value,
            formato_arquivo=FORMATO_ACERVO_PADRAO,
            assinatura_icp_brasil=assinatura,
            prazo_guarda=PRAZO_GUARDA_HISTORICO,
            ip_origem=ip_origem,
        )

        salvo = self._repo.buscar_documento_por_id(doc_id)
        assert salvo is not None
        return self._montar_resposta_documento(salvo)

    # -------------------------------------------------------------------------
    # US2 — Emissão de Atestado de Matrícula e Declarações Acadêmicas
    # -------------------------------------------------------------------------

    def emitir_declaracao(
        self,
        *,
        entrada: DeclaracaoAcademicaEntrada,
        usuario: UsuarioAutenticado,
        ip_origem: str,
    ) -> DocumentoDiscenteResposta:
        matricula = resolver_matricula_autorizada(
            usuario=usuario,
            aluno_matricula_solicitada=entrada.aluno_matricula,
            repo=self._repo,
            ip_origem=ip_origem,
            acao_tentada=f"EMISSAO_{entrada.tipo_declaracao.value}",
        )
        aluno = self._carregar_aluno_com_curso(matricula)
        todas_matriculas = self._repo.listar_matriculas_discente(matricula)
        periodo = self._repo.buscar_periodo_letivo(entrada.periodo_letivo)

        if entrada.periodo_letivo and periodo is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Período letivo '{entrada.periodo_letivo}' não localizado.",
            )

        codigo_periodo = str(periodo["codigo"]) if periodo else None
        status_acad = str(aluno["status_academico"]).upper()
        nome_aluno = str(aluno["aluno_nome"] or "Discente")
        nome_curso = str(aluno["curso_nome"])

        resumo = self._calcular_resumo_academico(
            aluno=aluno,
            todas_matriculas=todas_matriculas,
            matriculas_escopo=todas_matriculas,
        )

        disciplinas_periodo: list[dict[str, Any]] = []
        if entrada.tipo_declaracao == TipoDeclaracaoEnum.ATESTADO_MATRICULA:
            if status_acad != "ATIVO":
                raise HTTPException(
                    status_code=422,
                    detail=(
                        f"Não é possível emitir Atestado de Matrícula Ativa para discente com status "
                        f"'{status_acad}'. Utilize a Declaração de Situação Acadêmica ou o Histórico Escolar."
                    ),
                )
            if codigo_periodo is None:
                raise HTTPException(
                    status_code=422,
                    detail="Não há período letivo vigente configurado para emissão de Atestado de Matrícula.",
                )
            ativas_no_periodo = [
                item
                for item in todas_matriculas
                if str(item["periodo_letivo"]) == codigo_periodo
                and str(item["situacao"]).upper() in _SITUACOES_CURSANDO
            ]
            if not ativas_no_periodo:
                raise HTTPException(
                    status_code=422,
                    detail=(
                        f"O discente não possui disciplinas com matrícula ativa no período letivo "
                        f"{codigo_periodo}. Utilize a Declaração de Situação Acadêmica ou o Histórico Escolar."
                    ),
                )
            disciplinas_periodo = [
                {
                    "codigo_disciplina": str(item["codigo_disciplina"]),
                    "nome_disciplina": str(item["nome_disciplina"]),
                    "carga_horaria": int(item["carga_horaria"]),
                    "codigo_turma": str(item["codigo_turma"]),
                    "turno": str(item["turno"]),
                }
                for item in ativas_no_periodo
            ]
            escopo_ref = f"PERIODO:{codigo_periodo}"
            texto_declaratorio = (
                f"Atestamos, para os devidos fins, que {nome_aluno}, portador(a) da matrícula nº {matricula}, "
                f"encontra-se regularmente matriculado(a) e com vínculo ATIVO no curso de {nome_curso} "
                f"({aluno['grau_academico']} - {aluno['modalidade']}), no período letivo {codigo_periodo}, "
                f"cursando {len(disciplinas_periodo)} disciplina(s) conforme relação abaixo."
            )
        elif entrada.tipo_declaracao == TipoDeclaracaoEnum.DECLARACAO_SITUACAO_ACADEMICA:
            escopo_ref = f"SITUACAO:{status_acad}"
            complemento_periodo = f" no período de referência {codigo_periodo}" if codigo_periodo else ""
            texto_declaratorio = (
                f"Declaramos, para os devidos fins, que {nome_aluno}, matrícula nº {matricula}, "
                f"consta nos registros oficiais do curso de {nome_curso} "
                f"({aluno['grau_academico']} - {aluno['modalidade']}) com situação acadêmica atual "
                f"'{status_acad}'{complemento_periodo}."
            )
        else:  # DECLARACAO_INTEGRALIZACAO
            escopo_ref = "INTEGRALIZACAO"
            condicao_conclusao = (
                "enquadrando-se na condição de PROVÁVEL CONCLUINTE"
                if resumo["provavel_concluinte"]
                else "encontrando-se em fase de integralização curricular"
            )
            texto_declaratorio = (
                f"Declaramos, para os devidos fins, que {nome_aluno}, matrícula nº {matricula}, "
                f"vinculado(a) ao curso de {nome_curso} com status acadêmico '{status_acad}', "
                f"integralizou até a presente data {resumo['carga_horaria_integralizada']} horas de um total "
                f"mínimo de {resumo['carga_horaria_minima']} horas ({resumo['percentual_integralizacao']:.2f}%), "
                f"com Índice de Rendimento Acadêmico (IRA) de {resumo['ira']:.2f}, {condicao_conclusao}."
            )

        emitido_em = utc_now_iso()
        tipo_doc = entrada.tipo_declaracao.value
        codigo_verificacao = gerar_codigo_verificacao(tipo_doc)
        url_validacao = gerar_url_validacao_qrcode(codigo_verificacao)

        conteudo_consolidado: dict[str, Any] = {
            "tipo_documento": tipo_doc,
            "escopo_referencia": escopo_ref,
            "periodo_letivo": codigo_periodo,
            "emitido_em": emitido_em,
            "finalidade": entrada.finalidade,
            "discente": {
                "matricula": int(aluno["matricula"]),
                "nome": nome_aluno,
                "status_academico": status_acad,
            },
            "curso": {
                "id_curso": int(aluno["curso_id"]),
                "codigo_mec": str(aluno["codigo_mec"]),
                "nome": nome_curso,
                "grau_academico": str(aluno["grau_academico"]),
                "modalidade": str(aluno["modalidade"]),
                "codigo_matriz": aluno.get("codigo_matriz"),
            },
            "texto_declaratorio": texto_declaratorio,
            "disciplinas_periodo": disciplinas_periodo,
            "resumo_academico": resumo,
        }

        conteudo_json = serializar_conteudo_canonico(conteudo_consolidado)
        hash_sha256 = calcular_hash_sha256(conteudo_json)
        assinatura = gerar_assinatura_icp_brasil(
            hash_sha256=hash_sha256,
            carimbo_tempo=emitido_em,
            portaria_referencia=entrada.portaria_referencia.value,
            codigo_verificacao=codigo_verificacao,
        )

        # Atomicidade (FR-014): gera PDF antes da gravação transacional
        pdf_bytes = pdf_qrcode_service.gerar_pdf_declaracao(
            conteudo=conteudo_consolidado,
            codigo_verificacao=codigo_verificacao,
            hash_sha256=hash_sha256,
            url_validacao=url_validacao,
            emitido_em=emitido_em,
            portaria_referencia=entrada.portaria_referencia.value,
        )
        pdf_hash = calcular_hash_sha256(pdf_bytes)

        doc_id = self._repo.salvar_documento_atomico(
            aluno_matricula=matricula,
            tipo_documento=tipo_doc,
            escopo_referencia=escopo_ref,
            periodo_letivo_codigo=codigo_periodo,
            emitido_por_usuario_id=usuario.usuario_id,
            codigo_verificacao=codigo_verificacao,
            hash_sha256=hash_sha256,
            pdf_hash_sha256=pdf_hash,
            pdf_conteudo=pdf_bytes,
            url_validacao_qrcode=url_validacao,
            emitido_em=emitido_em,
            conteudo_canonico_json=conteudo_json,
            portaria_referencia=entrada.portaria_referencia.value,
            formato_arquivo=FORMATO_ACERVO_PADRAO,
            assinatura_icp_brasil=assinatura,
            prazo_guarda=PRAZO_GUARDA_DECLARACAO,
            ip_origem=ip_origem,
        )

        salvo = self._repo.buscar_documento_por_id(doc_id)
        assert salvo is not None
        return self._montar_resposta_documento(salvo)

    # -------------------------------------------------------------------------
    # US3 — Validação Pública de Autenticidade via QR Code (LGPD)
    # -------------------------------------------------------------------------

    def validar_documento_publico(self, codigo_verificacao: str) -> ValidacaoPublicaLGPDResposta:
        codigo_norm = normalizar_codigo_verificacao(codigo_verificacao)
        if not codigo_norm:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Documento não localizado para o código verificador informado.",
            )

        doc = self._repo.buscar_documento_por_codigo(codigo_norm)
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Documento não localizado para o código verificador informado.",
            )

        valido = bool(doc["valido"])
        status_validacao = (
            StatusValidacaoPublicaEnum.VALIDO if valido else StatusValidacaoPublicaEnum.REVOGADO
        )
        mensagem = (
            "Documento eletrônico autêntico, íntegro e válido perante o SGA-Edu."
            if valido
            else f"Documento localizado, porém REVOGADO pela instituição em {doc.get('revogado_em')}."
        )

        return ValidacaoPublicaLGPDResposta(
            autentico=True,
            valido=valido,
            status_validacao=status_validacao,
            codigo_verificacao=str(doc["codigo_verificacao"]),
            tipo_documento=TipoDocumentoDiscenteEnum(doc["tipo_documento"]),
            escopo_referencia=str(doc["escopo_referencia"]),
            titular_mascarado=mascarar_nome_lgpd(str(doc["aluno_nome"] or "")),
            curso_nome=str(doc["curso_nome"]),
            emitido_em=str(doc["emitido_em"]),
            revogado_em=doc.get("revogado_em"),
            hash_sha256_resumido=str(doc["hash_sha256"])[:16],
            portaria_referencia=PortariaMECEnum(doc["portaria_referencia"]),
            status_custodia=StatusCustodiaEnum(doc["status_custodia"]),
            mensagem=mensagem,
        )

    # -------------------------------------------------------------------------
    # US4 — Consulta, Download PDF, Listagem, Integridade, Revogação e Auditoria
    # -------------------------------------------------------------------------

    def obter_documento(
        self,
        *,
        id_documento: int,
        usuario: UsuarioAutenticado,
        ip_origem: str,
    ) -> DocumentoDiscenteResposta:
        doc = self._repo.buscar_documento_por_id(id_documento)
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Documento acadêmico não encontrado.",
            )
        verificar_permissao_sobre_documento(
            usuario=usuario,
            documento=doc,
            repo=self._repo,
            ip_origem=ip_origem,
            acao_tentada="CONSULTA_DOCUMENTO",
            permitir_aluno=True,
        )
        if not usuario.eh_aluno:
            self._repo.registrar_auditoria(
                usuario_id=usuario.usuario_id,
                entidade_afetada="DocumentoAcademico",
                id_registro_afetado=str(id_documento),
                acao="CONSULTA_DOCUMENTO",
                ip_origem=ip_origem,
                dados_novos={
                    "perfil": usuario.perfil_nome,
                    "codigo_verificacao": doc["codigo_verificacao"],
                },
            )
        return self._montar_resposta_documento(doc)

    def obter_pdf_documento(
        self,
        *,
        id_documento: int,
        usuario: UsuarioAutenticado,
        ip_origem: str,
    ) -> tuple[bytes, str, str]:
        doc = self._repo.buscar_documento_por_id(id_documento)
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Documento acadêmico não encontrado.",
            )
        verificar_permissao_sobre_documento(
            usuario=usuario,
            documento=doc,
            repo=self._repo,
            ip_origem=ip_origem,
            acao_tentada="DOWNLOAD_PDF",
            permitir_aluno=True,
        )
        self._repo.registrar_auditoria(
            usuario_id=usuario.usuario_id,
            entidade_afetada="DocumentoAcademico",
            id_registro_afetado=str(id_documento),
            acao="DOWNLOAD_PDF",
            ip_origem=ip_origem,
            dados_novos={
                "codigo_verificacao": doc["codigo_verificacao"],
                "perfil": usuario.perfil_nome,
            },
        )
        pdf_bytes = bytes(doc["pdf_conteudo"])
        filename = f"{doc['codigo_verificacao']}.pdf"
        return pdf_bytes, filename, str(doc["pdf_hash_sha256"])

    def listar_documentos(
        self,
        *,
        usuario: UsuarioAutenticado,
        ip_origem: str,
        aluno_matricula: Optional[int] = None,
        tipo_documento: Optional[TipoDocumentoDiscenteEnum] = None,
        valido: Optional[bool] = None,
        data_inicio: Optional[date] = None,
        data_fim: Optional[date] = None,
        pagina: int = 1,
        limite: int = 20,
    ) -> ListagemDocumentosResposta:
        filtro_matricula = aluno_matricula
        filtro_cursos: Optional[tuple[int, ...]] = None

        if usuario.eh_aluno:
            if usuario.aluno_matricula is None:
                negar_acesso_com_auditoria(
                    repo=self._repo,
                    usuario=usuario,
                    ip_origem=ip_origem,
                    detalhe="Usuário com perfil Aluno sem matrícula vinculada.",
                    acao_tentada="LISTAGEM_DOCUMENTOS",
                )
            if aluno_matricula is not None and aluno_matricula != usuario.aluno_matricula:
                negar_acesso_com_auditoria(
                    repo=self._repo,
                    usuario=usuario,
                    ip_origem=ip_origem,
                    registro_id=str(aluno_matricula),
                    detalhe="Discentes podem listar exclusivamente seus próprios documentos.",
                    acao_tentada="LISTAGEM_DOCUMENTOS",
                )
            filtro_matricula = usuario.aluno_matricula
        elif usuario.eh_coordenador:
            filtro_cursos = usuario.cursos_coordenados_ids
            if aluno_matricula is not None:
                aluno = self._repo.buscar_aluno_completo(aluno_matricula)
                if aluno is not None and aluno["curso_id"] not in usuario.cursos_coordenados_ids:
                    negar_acesso_com_auditoria(
                        repo=self._repo,
                        usuario=usuario,
                        ip_origem=ip_origem,
                        registro_id=str(aluno_matricula),
                        detalhe="Coordenação só pode listar documentos de discentes dos cursos sob sua alçada.",
                        acao_tentada="LISTAGEM_DOCUMENTOS",
                    )
        elif not usuario.eh_administrativo:
            negar_acesso_com_auditoria(
                repo=self._repo,
                usuario=usuario,
                ip_origem=ip_origem,
                detalhe="Perfil sem permissão para consultar documentos acadêmicos discentes.",
                acao_tentada="LISTAGEM_DOCUMENTOS",
            )

        total, rows = self._repo.listar_documentos(
            aluno_matricula=filtro_matricula,
            cursos_coordenados_ids=filtro_cursos,
            tipo_documento=tipo_documento.value if tipo_documento else None,
            valido=valido,
            data_inicio=data_inicio.isoformat() if data_inicio else None,
            data_fim=data_fim.isoformat() if data_fim else None,
            pagina=pagina,
            limite=limite,
        )
        itens = [
            DocumentoDiscenteResumo(
                id_documento=int(r["id_documento"]),
                aluno_matricula=int(r["aluno_matricula"]),
                tipo_documento=TipoDocumentoDiscenteEnum(r["tipo_documento"]),
                escopo_referencia=str(r["escopo_referencia"]),
                codigo_verificacao=str(r["codigo_verificacao"]),
                emitido_em=str(r["emitido_em"]),
                valido=bool(r["valido"]),
                revogado_em=r.get("revogado_em"),
                status_custodia=StatusCustodiaEnum(r["status_custodia"]),
                url_download_pdf=f"/api/documentos-discentes/{int(r['id_documento'])}/pdf",
            )
            for r in rows
        ]
        return ListagemDocumentosResposta(total=total, pagina=pagina, limite=limite, itens=itens)

    def verificar_integridade(
        self,
        *,
        id_documento: int,
        usuario: UsuarioAutenticado,
        ip_origem: str,
    ) -> VerificacaoIntegridadeResposta:
        doc = self._repo.buscar_documento_por_id(id_documento)
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Documento acadêmico não encontrado.",
            )
        verificar_permissao_sobre_documento(
            usuario=usuario,
            documento=doc,
            repo=self._repo,
            ip_origem=ip_origem,
            acao_tentada="VERIFICACAO_INTEGRIDADE",
            permitir_aluno=False,
        )

        hash_conteudo_recalculado = calcular_hash_sha256(str(doc["conteudo_canonico_json"]))
        hash_conteudo_valido = hash_conteudo_recalculado == str(doc["hash_sha256"])

        hash_pdf_recalculado = calcular_hash_sha256(bytes(doc["pdf_conteudo"]))
        hash_pdf_valido = hash_pdf_recalculado == str(doc["pdf_hash_sha256"])

        assinatura_valida = verificar_assinatura_icp_brasil(
            assinatura_armazenada=str(doc["assinatura_icp_brasil"]),
            hash_sha256=str(doc["hash_sha256"]),
            carimbo_tempo=str(doc["carimbo_tempo"]),
            portaria_referencia=str(doc["portaria_referencia"]),
            codigo_verificacao=str(doc["codigo_verificacao"]),
        )

        integro = hash_conteudo_valido and hash_pdf_valido and assinatura_valida
        status_atual = StatusCustodiaEnum(doc["status_custodia"])
        if not integro:
            status_atual = StatusCustodiaEnum.CORROMPIDO
            self._repo.atualizar_status_custodia(id_documento, StatusCustodiaEnum.CORROMPIDO.value)
            detalhes = "Divergência criptográfica detectada no conteúdo, PDF ou assinatura custodiada."
        else:
            detalhes = "Conteúdo canônico, binário PDF e assinatura institucional íntegros no Acervo Digital MEC."

        verificado_em = utc_now_iso()
        self._repo.registrar_auditoria(
            usuario_id=usuario.usuario_id,
            entidade_afetada="AcervoDigitalMEC",
            id_registro_afetado=str(id_documento),
            acao="VERIFICACAO_INTEGRIDADE",
            ip_origem=ip_origem,
            dados_novos={
                "codigo_verificacao": doc["codigo_verificacao"],
                "integro": integro,
                "hash_conteudo_valido": hash_conteudo_valido,
                "hash_pdf_valido": hash_pdf_valido,
                "assinatura_valida": assinatura_valida,
                "status_custodia": status_atual.value,
            },
            data_hora=verificado_em,
        )

        return VerificacaoIntegridadeResposta(
            id_documento=id_documento,
            codigo_verificacao=str(doc["codigo_verificacao"]),
            integro=integro,
            hash_conteudo_valido=hash_conteudo_valido,
            hash_pdf_valido=hash_pdf_valido,
            assinatura_valida=assinatura_valida,
            status_custodia=status_atual,
            verificado_em=verificado_em,
            detalhes=detalhes,
        )

    def revogar_documento(
        self,
        *,
        id_documento: int,
        entrada: RevogacaoDocumentoEntrada,
        usuario: UsuarioAutenticado,
        ip_origem: str,
    ) -> DocumentoDiscenteResposta:
        doc = self._repo.buscar_documento_por_id(id_documento)
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Documento acadêmico não encontrado.",
            )
        if not bool(doc["valido"]):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Este documento acadêmico já se encontra revogado.",
            )

        revogado_em = utc_now_iso()
        self._repo.revogar_documento_atomico(
            id_documento=id_documento,
            operador_usuario_id=usuario.usuario_id,
            motivo=entrada.motivo,
            revogado_em=revogado_em,
            ip_origem=ip_origem,
        )
        atualizado = self._repo.buscar_documento_por_id(id_documento)
        assert atualizado is not None
        return self._montar_resposta_documento(atualizado)

    def listar_auditoria(
        self,
        *,
        acao: Optional[str] = None,
        pagina: int = 1,
        limite: int = 20,
    ) -> ListagemAuditoriaResposta:
        total, itens = self._repo.listar_auditoria(acao=acao, pagina=pagina, limite=limite)
        return ListagemAuditoriaResposta(total=total, pagina=pagina, limite=limite, itens=itens)
