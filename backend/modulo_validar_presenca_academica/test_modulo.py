import unittest
from datetime import date

from fastapi import HTTPException
from pydantic import ValidationError

try:
    from main import app, raiz
    from router import (
        cadastrar_turma_frequencia,
        consultar_consolidado_turma,
        consultar_frequencia_discente,
        listar_auditoria_presenca,
        listar_registros_aula,
        registrar_aula_ministrada,
        registrar_vinculo_discente,
        retificar_registro_presenca,
        validar_presencas_aula,
    )
    from schemas import (
        AcaoAuditoriaPresenca,
        AulaMinistradaCreate,
        CanalValidacao,
        ItemPresencaRequest,
        PerfilUsuario,
        RetificacaoPresencaRequest,
        SituacaoFrequencia,
        StatusPresenca,
        StatusVinculoTurma,
        TurmaFrequenciaCreate,
        ValidacaoPresencaLoteRequest,
        VinculoDiscenteRequest,
    )
    from services import servico_presenca
except ImportError:
    from .main import app, raiz
    from .router import (
        cadastrar_turma_frequencia,
        consultar_consolidado_turma,
        consultar_frequencia_discente,
        listar_auditoria_presenca,
        listar_registros_aula,
        registrar_aula_ministrada,
        registrar_vinculo_discente,
        retificar_registro_presenca,
        validar_presencas_aula,
    )
    from .schemas import (
        AcaoAuditoriaPresenca,
        AulaMinistradaCreate,
        CanalValidacao,
        ItemPresencaRequest,
        PerfilUsuario,
        RetificacaoPresencaRequest,
        SituacaoFrequencia,
        StatusPresenca,
        StatusVinculoTurma,
        TurmaFrequenciaCreate,
        ValidacaoPresencaLoteRequest,
        VinculoDiscenteRequest,
    )
    from .services import servico_presenca


class TestModuloValidarPresencaAcademica(unittest.TestCase):
    def setUp(self) -> None:
        servico_presenca.reset()
        cadastrar_turma_frequencia(
            TurmaFrequenciaCreate(
                turma_id="TURMA-ES-01",
                disciplina_codigo="ES301",
                disciplina_nome="Engenharia de Software II",
                periodo_letivo="2026.2",
                docente_id="DOC-01",
                total_aulas_previstas=20,
            )
        )
        registrar_vinculo_discente(
            "TURMA-ES-01",
            VinculoDiscenteRequest(
                discente_id="ALU-01",
                matricula="2026001",
                nome_discente="Ana Souza",
                status=StatusVinculoTurma.ATIVO,
            ),
        )
        registrar_vinculo_discente(
            "TURMA-ES-01",
            VinculoDiscenteRequest(
                discente_id="ALU-02",
                matricula="2026002",
                nome_discente="Bruno Lima",
                status=StatusVinculoTurma.ATIVO,
            ),
        )

    def test_healthcheck_e_rotas_registradas(self) -> None:
        self.assertEqual(raiz()["modulo"], "SGA-33")
        rotas = {route.path for route in app.routes}
        esperadas = {
            "/api/presencas/turmas",
            "/api/presencas/turmas/{turma_id}/vinculos",
            "/api/presencas/aulas",
            "/api/presencas/aulas/{aula_id}/validar",
            "/api/presencas/aulas/{aula_id}/registros",
            "/api/presencas/registros/{registro_id}",
            "/api/presencas/turmas/{turma_id}/consolidado",
            "/api/presencas/discentes/{discente_id}/turmas/{turma_id}",
            "/api/presencas/auditoria",
        }
        self.assertTrue(esperadas.issubset(rotas))

    # --- US1: Registro e Validação de Presença ---

    def test_us1_validacao_presenca_web_e_app(self) -> None:
        aula1 = registrar_aula_ministrada(
            AulaMinistradaCreate(
                turma_id="TURMA-ES-01",
                data_aula=date(2026, 8, 10),
                quantidade_aulas=2,
                usuario_id="DOC-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
                conteudo_resumo="Arquitetura em Camadas",
            )
        )
        resp1 = validar_presencas_aula(
            aula1.id,
            ValidacaoPresencaLoteRequest(
                usuario_id="DOC-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
                canal=CanalValidacao.WEB,
                registros=[
                    ItemPresencaRequest(discente_id="ALU-01", status=StatusPresenca.PRESENTE),
                    ItemPresencaRequest(discente_id="ALU-02", status=StatusPresenca.FALTA),
                ],
            ),
        )
        self.assertEqual(len(resp1.registros_validados), 2)
        self.assertEqual(resp1.registros_validados[0].canal, CanalValidacao.WEB)

        aula2 = registrar_aula_ministrada(
            AulaMinistradaCreate(
                turma_id="TURMA-ES-01",
                data_aula=date(2026, 8, 12),
                quantidade_aulas=2,
                usuario_id="DOC-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
            )
        )
        resp2 = validar_presencas_aula(
            aula2.id,
            ValidacaoPresencaLoteRequest(
                usuario_id="DOC-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
                canal=CanalValidacao.APP,
                registros=[
                    ItemPresencaRequest(discente_id="ALU-01", status=StatusPresenca.PRESENTE),
                ],
            ),
        )
        self.assertEqual(resp2.registros_validados[0].canal, CanalValidacao.APP)
        self.assertEqual(resp2.consolidado_atualizado[0].total_presencas, 4)

    def test_us1_bloqueio_rbac_docente_nao_vinculado_e_aluno(self) -> None:
        with self.assertRaises(HTTPException) as ctx_docente:
            registrar_aula_ministrada(
                AulaMinistradaCreate(
                    turma_id="TURMA-ES-01",
                    data_aula=date(2026, 8, 10),
                    quantidade_aulas=2,
                    usuario_id="DOC-OUTRO",
                    perfil_usuario=PerfilUsuario.DOCENTE,
                )
            )
        self.assertEqual(ctx_docente.exception.status_code, 403)

        aula = registrar_aula_ministrada(
            AulaMinistradaCreate(
                turma_id="TURMA-ES-01",
                data_aula=date(2026, 8, 10),
                quantidade_aulas=2,
                usuario_id="DOC-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
            )
        )
        with self.assertRaises(HTTPException) as ctx_aluno:
            validar_presencas_aula(
                aula.id,
                ValidacaoPresencaLoteRequest(
                    usuario_id="ALU-01",
                    perfil_usuario=PerfilUsuario.ALUNO,
                    canal=CanalValidacao.APP,
                    registros=[ItemPresencaRequest(discente_id="ALU-01", status=StatusPresenca.PRESENTE)],
                ),
            )
        self.assertEqual(ctx_aluno.exception.status_code, 403)

    def test_us1_bloqueio_vinculo_trancado_preservando_historico(self) -> None:
        aula1 = registrar_aula_ministrada(
            AulaMinistradaCreate(
                turma_id="TURMA-ES-01",
                data_aula=date(2026, 8, 10),
                quantidade_aulas=2,
                usuario_id="DOC-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
            )
        )
        validar_presencas_aula(
            aula1.id,
            ValidacaoPresencaLoteRequest(
                usuario_id="DOC-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
                canal=CanalValidacao.WEB,
                registros=[ItemPresencaRequest(discente_id="ALU-02", status=StatusPresenca.PRESENTE)],
            ),
        )

        # Trancamento efetivado em 2026-08-15
        registrar_vinculo_discente(
            "TURMA-ES-01",
            VinculoDiscenteRequest(
                discente_id="ALU-02",
                matricula="2026002",
                nome_discente="Bruno Lima",
                status=StatusVinculoTurma.TRANCADO,
                data_encerramento=date(2026, 8, 15),
            ),
        )

        aula2 = registrar_aula_ministrada(
            AulaMinistradaCreate(
                turma_id="TURMA-ES-01",
                data_aula=date(2026, 8, 17),
                quantidade_aulas=2,
                usuario_id="DOC-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
            )
        )
        with self.assertRaises(HTTPException) as ctx_trancado:
            validar_presencas_aula(
                aula2.id,
                ValidacaoPresencaLoteRequest(
                    usuario_id="DOC-01",
                    perfil_usuario=PerfilUsuario.DOCENTE,
                    canal=CanalValidacao.WEB,
                    registros=[
                        ItemPresencaRequest(discente_id="ALU-01", status=StatusPresenca.PRESENTE),
                        ItemPresencaRequest(discente_id="ALU-02", status=StatusPresenca.FALTA),
                    ],
                ),
            )
        self.assertEqual(ctx_trancado.exception.status_code, 409)

        # Garante atomicidade do lote falho e preservação do registro anterior de ALU-02
        consolidado_alu02 = consultar_frequencia_discente(
            "ALU-02",
            "TURMA-ES-01",
            usuario_id="DOC-01",
            perfil_usuario=PerfilUsuario.DOCENTE,
        )
        self.assertEqual(consolidado_alu02.total_presencas, 2)
        self.assertEqual(consolidado_alu02.total_faltas, 0)
        self.assertEqual(consolidado_alu02.status_vinculo, StatusVinculoTurma.TRANCADO)

    def test_us1_prevencao_duplicidade_mesma_aula_e_no_lote(self) -> None:
        aula = registrar_aula_ministrada(
            AulaMinistradaCreate(
                turma_id="TURMA-ES-01",
                data_aula=date(2026, 8, 10),
                quantidade_aulas=2,
                usuario_id="DOC-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
            )
        )
        with self.assertRaises(HTTPException) as ctx_lote_dup:
            validar_presencas_aula(
                aula.id,
                ValidacaoPresencaLoteRequest(
                    usuario_id="DOC-01",
                    perfil_usuario=PerfilUsuario.DOCENTE,
                    canal=CanalValidacao.WEB,
                    registros=[
                        ItemPresencaRequest(discente_id="ALU-01", status=StatusPresenca.PRESENTE),
                        ItemPresencaRequest(discente_id="ALU-01", status=StatusPresenca.FALTA),
                    ],
                ),
            )
        self.assertEqual(ctx_lote_dup.exception.status_code, 409)

        validar_presencas_aula(
            aula.id,
            ValidacaoPresencaLoteRequest(
                usuario_id="DOC-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
                canal=CanalValidacao.WEB,
                registros=[ItemPresencaRequest(discente_id="ALU-01", status=StatusPresenca.PRESENTE)],
            ),
        )
        with self.assertRaises(HTTPException) as ctx_dup:
            validar_presencas_aula(
                aula.id,
                ValidacaoPresencaLoteRequest(
                    usuario_id="DOC-01",
                    perfil_usuario=PerfilUsuario.DOCENTE,
                    canal=CanalValidacao.WEB,
                    registros=[ItemPresencaRequest(discente_id="ALU-01", status=StatusPresenca.FALTA)],
                ),
            )
        self.assertEqual(ctx_dup.exception.status_code, 409)

    # --- US2: Apuração Automatizada e Alerta de 25% ---

    def test_us2_consolidado_e_alerta_limite_25_porcento(self) -> None:
        # Aula de 4 unidades -> 4/20 = 20% (ainda regular)
        aula1 = registrar_aula_ministrada(
            AulaMinistradaCreate(
                turma_id="TURMA-ES-01",
                data_aula=date(2026, 8, 10),
                quantidade_aulas=4,
                usuario_id="DOC-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
            )
        )
        validar_presencas_aula(
            aula1.id,
            ValidacaoPresencaLoteRequest(
                usuario_id="DOC-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
                canal=CanalValidacao.WEB,
                registros=[
                    ItemPresencaRequest(discente_id="ALU-01", status=StatusPresenca.PRESENTE),
                    ItemPresencaRequest(discente_id="ALU-02", status=StatusPresenca.FALTA),
                ],
            ),
        )

        # Mais 1 falta -> 5/20 = 25.0% (dispara alerta de infrequência)
        aula2 = registrar_aula_ministrada(
            AulaMinistradaCreate(
                turma_id="TURMA-ES-01",
                data_aula=date(2026, 8, 12),
                quantidade_aulas=1,
                usuario_id="DOC-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
            )
        )
        validar_presencas_aula(
            aula2.id,
            ValidacaoPresencaLoteRequest(
                usuario_id="DOC-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
                canal=CanalValidacao.APP,
                registros=[
                    ItemPresencaRequest(discente_id="ALU-01", status=StatusPresenca.PRESENTE),
                    ItemPresencaRequest(discente_id="ALU-02", status=StatusPresenca.FALTA),
                ],
            ),
        )

        consolidado_turma = consultar_consolidado_turma(
            "TURMA-ES-01",
            usuario_id="DOC-01",
            perfil_usuario=PerfilUsuario.DOCENTE,
        )
        por_aluno = {c.discente_id: c for c in consolidado_turma}

        self.assertEqual(por_aluno["ALU-01"].percentual_faltas, 0.0)
        self.assertFalse(por_aluno["ALU-01"].alerta_limite_25)
        self.assertEqual(por_aluno["ALU-01"].situacao, SituacaoFrequencia.REGULAR)

        self.assertEqual(por_aluno["ALU-02"].total_faltas, 5)
        self.assertEqual(por_aluno["ALU-02"].percentual_faltas, 25.0)
        self.assertEqual(por_aluno["ALU-02"].percentual_frequencia, 75.0)
        self.assertTrue(por_aluno["ALU-02"].alerta_limite_25)
        self.assertEqual(
            por_aluno["ALU-02"].situacao,
            SituacaoFrequencia.REPROVADO_POR_INFREQUENCIA_ALERTA,
        )

        # Consulta pelo próprio discente no portal do aluno
        consulta_propria = consultar_frequencia_discente(
            "ALU-02",
            "TURMA-ES-01",
            usuario_id="ALU-02",
            perfil_usuario=PerfilUsuario.ALUNO,
        )
        self.assertTrue(consulta_propria.alerta_limite_25)

    def test_us2_bloqueio_acesso_cruzado_e_carga_horaria_zero(self) -> None:
        with self.assertRaises(HTTPException) as ctx_cruzado:
            consultar_frequencia_discente(
                "ALU-02",
                "TURMA-ES-01",
                usuario_id="ALU-01",
                perfil_usuario=PerfilUsuario.ALUNO,
            )
        self.assertEqual(ctx_cruzado.exception.status_code, 403)

        with self.assertRaises(HTTPException) as ctx_lista_aluno:
            consultar_consolidado_turma(
                "TURMA-ES-01",
                usuario_id="ALU-01",
                perfil_usuario=PerfilUsuario.ALUNO,
            )
        self.assertEqual(ctx_lista_aluno.exception.status_code, 403)

        cadastrar_turma_frequencia(
            TurmaFrequenciaCreate(
                turma_id="TURMA-SEM-CH",
                disciplina_codigo="ES000",
                disciplina_nome="Tópicos",
                periodo_letivo="2026.2",
                docente_id="DOC-01",
                total_aulas_previstas=0,
            )
        )
        registrar_vinculo_discente(
            "TURMA-SEM-CH",
            VinculoDiscenteRequest(
                discente_id="ALU-01",
                matricula="2026001",
                nome_discente="Ana Souza",
                status=StatusVinculoTurma.ATIVO,
            ),
        )
        with self.assertRaises(HTTPException) as ctx_ch_zero:
            consultar_consolidado_turma(
                "TURMA-SEM-CH",
                usuario_id="DOC-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
            )
        self.assertEqual(ctx_ch_zero.exception.status_code, 422)

    # --- US3: Retificação Justificada e Trilha de Auditoria ---

    def test_us3_retificacao_reverte_alerta_e_registra_auditoria(self) -> None:
        aula = registrar_aula_ministrada(
            AulaMinistradaCreate(
                turma_id="TURMA-ES-01",
                data_aula=date(2026, 8, 10),
                quantidade_aulas=5,
                usuario_id="DOC-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
            )
        )
        validacao = validar_presencas_aula(
            aula.id,
            ValidacaoPresencaLoteRequest(
                usuario_id="DOC-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
                canal=CanalValidacao.WEB,
                registros=[ItemPresencaRequest(discente_id="ALU-01", status=StatusPresenca.FALTA)],
            ),
        )
        self.assertTrue(validacao.consolidado_atualizado[0].alerta_limite_25)
        reg_id = validacao.registros_validados[0].id

        # Justificativa inválida (< 5 caracteres úteis) deve falhar na validação Pydantic
        with self.assertRaises(ValidationError):
            RetificacaoPresencaRequest(
                usuario_id="DOC-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
                canal=CanalValidacao.WEB,
                novo_status=StatusPresenca.PRESENTE,
                justificativa="   abc   ",
            )

        retificado = retificar_registro_presenca(
            reg_id,
            RetificacaoPresencaRequest(
                usuario_id="DOC-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
                canal=CanalValidacao.APP,
                novo_status=StatusPresenca.PRESENTE,
                justificativa="Correção de chamada após conferência em sala.",
            ),
        )
        self.assertEqual(retificado.status, StatusPresenca.PRESENTE)
        self.assertIsNotNone(retificado.atualizado_em)

        consolidado_pos = consultar_frequencia_discente(
            "ALU-01",
            "TURMA-ES-01",
            usuario_id="ALU-01",
            perfil_usuario=PerfilUsuario.ALUNO,
        )
        self.assertEqual(consolidado_pos.percentual_faltas, 0.0)
        self.assertFalse(consolidado_pos.alerta_limite_25)
        self.assertEqual(consolidado_pos.situacao, SituacaoFrequencia.REGULAR)

        eventos = listar_auditoria_presenca(
            usuario_id="DOC-01",
            perfil_usuario=PerfilUsuario.DOCENTE,
            turma_id="TURMA-ES-01",
            discente_id="ALU-01",
        )
        self.assertEqual(len(eventos), 2)
        self.assertEqual(eventos[0].acao, AcaoAuditoriaPresenca.VALIDACAO_INICIAL)
        self.assertIsNone(eventos[0].status_anterior)
        self.assertEqual(eventos[0].status_novo, StatusPresenca.FALTA)

        self.assertEqual(eventos[1].acao, AcaoAuditoriaPresenca.RETIFICACAO)
        self.assertEqual(eventos[1].status_anterior, StatusPresenca.FALTA)
        self.assertEqual(eventos[1].status_novo, StatusPresenca.PRESENTE)
        self.assertEqual(eventos[1].canal, CanalValidacao.APP)
        self.assertIn("conferência em sala", eventos[1].justificativa or "")

    def test_us3_restricao_leitura_auditoria(self) -> None:
        with self.assertRaises(HTTPException) as ctx_aluno:
            listar_auditoria_presenca(
                usuario_id="ALU-01",
                perfil_usuario=PerfilUsuario.ALUNO,
            )
        self.assertEqual(ctx_aluno.exception.status_code, 403)

        with self.assertRaises(HTTPException) as ctx_docente_outro:
            listar_auditoria_presenca(
                usuario_id="DOC-OUTRO",
                perfil_usuario=PerfilUsuario.DOCENTE,
                turma_id="TURMA-ES-01",
            )
        self.assertEqual(ctx_docente_outro.exception.status_code, 403)

        auditoria_sec = listar_auditoria_presenca(
            usuario_id="SEC-01",
            perfil_usuario=PerfilUsuario.SECRETARIA,
            turma_id="TURMA-ES-01",
        )
        self.assertEqual(auditoria_sec, [])

    def test_fr009_listar_registros_validados_por_aula(self) -> None:
        aula = registrar_aula_ministrada(
            AulaMinistradaCreate(
                turma_id="TURMA-ES-01",
                data_aula=date(2026, 8, 18),
                quantidade_aulas=2,
                usuario_id="DOC-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
            )
        )
        validar_presencas_aula(
            aula.id,
            ValidacaoPresencaLoteRequest(
                usuario_id="DOC-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
                canal=CanalValidacao.WEB,
                registros=[
                    ItemPresencaRequest(discente_id="ALU-02", status=StatusPresenca.FALTA),
                    ItemPresencaRequest(discente_id="ALU-01", status=StatusPresenca.PRESENTE),
                ],
            ),
        )

        registros_doc = listar_registros_aula(
            aula.id,
            usuario_id="DOC-01",
            perfil_usuario=PerfilUsuario.DOCENTE,
        )
        self.assertEqual([r.discente_id for r in registros_doc], ["ALU-01", "ALU-02"])
        self.assertEqual(registros_doc[0].status, StatusPresenca.PRESENTE)
        self.assertEqual(registros_doc[1].status, StatusPresenca.FALTA)

        # Secretaria também pode consultar para consumo pelo diário de classe
        registros_sec = listar_registros_aula(
            aula.id,
            usuario_id="SEC-01",
            perfil_usuario=PerfilUsuario.SECRETARIA,
        )
        self.assertEqual(len(registros_sec), 2)

        with self.assertRaises(HTTPException) as ctx_doc_outro:
            listar_registros_aula(
                aula.id,
                usuario_id="DOC-OUTRO",
                perfil_usuario=PerfilUsuario.DOCENTE,
            )
        self.assertEqual(ctx_doc_outro.exception.status_code, 403)

        with self.assertRaises(HTTPException) as ctx_aluno:
            listar_registros_aula(
                aula.id,
                usuario_id="ALU-01",
                perfil_usuario=PerfilUsuario.ALUNO,
            )
        self.assertEqual(ctx_aluno.exception.status_code, 403)

        with self.assertRaises(HTTPException) as ctx_inexistente:
            listar_registros_aula(
                "AULA-INEXISTENTE",
                usuario_id="DOC-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
            )
        self.assertEqual(ctx_inexistente.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
