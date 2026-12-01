import unittest
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from pydantic import ValidationError

try:
    from main import app, raiz
    from router import (
        cadastrar_turma_comunicado,
        editar_comunicado,
        listar_auditoria_comunicados,
        listar_avisos_recentes,
        listar_comunicados,
        obter_comunicado,
        publicar_comunicado,
        registrar_vinculo_discente,
        remover_comunicado,
    )
    from schemas import (
        AcaoAuditoriaComunicado,
        ComunicadoCreate,
        ComunicadoUpdate,
        PerfilUsuario,
        StatusComunicado,
        StatusTurma,
        StatusVinculoDiscente,
        TurmaComunicadoCreate,
        VinculoDiscenteRequest,
    )
    from services import servico_comunicados
except ImportError:
    from .main import app, raiz
    from .router import (
        cadastrar_turma_comunicado,
        editar_comunicado,
        listar_auditoria_comunicados,
        listar_avisos_recentes,
        listar_comunicados,
        obter_comunicado,
        publicar_comunicado,
        registrar_vinculo_discente,
        remover_comunicado,
    )
    from .schemas import (
        AcaoAuditoriaComunicado,
        ComunicadoCreate,
        ComunicadoUpdate,
        PerfilUsuario,
        StatusComunicado,
        StatusTurma,
        StatusVinculoDiscente,
        TurmaComunicadoCreate,
        VinculoDiscenteRequest,
    )
    from .services import servico_comunicados


class TestModuloComunicadosTurmas(unittest.TestCase):
    def setUp(self) -> None:
        servico_comunicados.reset()
        cadastrar_turma_comunicado(
            TurmaComunicadoCreate(
                turma_id="TURMA-ES-T01",
                codigo_turma="T01",
                disciplina_codigo="ES101",
                disciplina_nome="Engenharia de Software",
                periodo_letivo="2026.2",
                docente_id="prof-01",
                status=StatusTurma.ATIVA,
            )
        )
        cadastrar_turma_comunicado(
            TurmaComunicadoCreate(
                turma_id="TURMA-BD-T01",
                codigo_turma="T01",
                disciplina_codigo="BD102",
                disciplina_nome="Banco de Dados",
                periodo_letivo="2026.2",
                docente_id="prof-01",
                status=StatusTurma.ATIVA,
            )
        )
        cadastrar_turma_comunicado(
            TurmaComunicadoCreate(
                turma_id="TURMA-IA-T02",
                codigo_turma="T02",
                disciplina_codigo="IA201",
                disciplina_nome="Inteligência Artificial",
                periodo_letivo="2026.2",
                docente_id="prof-02",
                status=StatusTurma.ATIVA,
            )
        )
        cadastrar_turma_comunicado(
            TurmaComunicadoCreate(
                turma_id="TURMA-ENC-01",
                codigo_turma="T09",
                disciplina_codigo="LEG001",
                disciplina_nome="Disciplina Encerrada",
                periodo_letivo="2025.1",
                docente_id="prof-01",
                status=StatusTurma.ENCERRADA,
            )
        )
        registrar_vinculo_discente(
            "TURMA-ES-T01",
            VinculoDiscenteRequest(discente_id="alu-01", status=StatusVinculoDiscente.ATIVO),
        )
        registrar_vinculo_discente(
            "TURMA-IA-T02",
            VinculoDiscenteRequest(discente_id="alu-02", status=StatusVinculoDiscente.ATIVO),
        )

    def test_healthcheck_e_rotas_registradas(self) -> None:
        saude = raiz()
        self.assertEqual(saude["modulo"], "SGA-35")
        rotas = {r.path for r in app.routes}
        self.assertIn("/api/comunicados", rotas)
        self.assertIn("/api/comunicados/recentes", rotas)
        self.assertIn("/api/comunicados/auditoria", rotas)
        self.assertIn("/api/comunicados/{comunicado_id}", rotas)

    # --- US1: Emissão de Comunicado ou Aviso para Turmas ---

    def test_us1_publicacao_multi_turma_com_deduplicacao_e_auditoria(self) -> None:
        criado = publicar_comunicado(
            ComunicadoCreate(
                usuario_id="prof-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
                titulo="  Alteração de Sala  ",
                conteudo="  A aula de amanhã será realizada no Laboratório 03.  ",
                turma_ids=["TURMA-ES-T01", "TURMA-BD-T01", "TURMA-ES-T01"],
            )
        )
        self.assertEqual(criado.titulo, "Alteração de Sala")
        self.assertEqual(criado.turma_ids, ["TURMA-ES-T01", "TURMA-BD-T01"])
        self.assertEqual(criado.status, StatusComunicado.ATIVO)
        self.assertEqual(criado.emissor_id, "prof-01")

        auditoria = listar_auditoria_comunicados(
            usuario_id="sec-01",
            perfil_usuario=PerfilUsuario.SECRETARIA,
            comunicado_id=criado.id,
        )
        self.assertEqual(len(auditoria), 1)
        self.assertEqual(auditoria[0].acao, AcaoAuditoriaComunicado.PUBLICACAO)
        self.assertEqual(auditoria[0].titulo_novo, "Alteração de Sala")

    def test_us1_rejeita_campos_invalidos_e_em_branco(self) -> None:
        with self.assertRaises(ValidationError):
            ComunicadoCreate(
                usuario_id="prof-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
                titulo="   ",
                conteudo="Mensagem válida para a turma",
                turma_ids=["TURMA-ES-T01"],
            )

        with self.assertRaises(ValidationError):
            ComunicadoCreate(
                usuario_id="prof-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
                titulo="Aviso válido",
                conteudo="   ",
                turma_ids=["TURMA-ES-T01"],
            )

        with self.assertRaises(ValidationError):
            ComunicadoCreate(
                usuario_id="prof-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
                titulo="Aviso válido",
                conteudo="Conteúdo válido",
                turma_ids=[],
            )

    def test_us1_bloqueia_aluno_e_permissao_mista_sem_gravacao_parcial(self) -> None:
        with self.assertRaises(HTTPException) as ctx_aluno:
            publicar_comunicado(
                ComunicadoCreate(
                    usuario_id="alu-01",
                    perfil_usuario=PerfilUsuario.ALUNO,
                    titulo="Tentativa discente",
                    conteudo="Aluno não pode emitir aviso oficial.",
                    turma_ids=["TURMA-ES-T01"],
                )
            )
        self.assertEqual(ctx_aluno.exception.status_code, 403)

        with self.assertRaises(HTTPException) as ctx_misto:
            publicar_comunicado(
                ComunicadoCreate(
                    usuario_id="prof-01",
                    perfil_usuario=PerfilUsuario.DOCENTE,
                    titulo="Aviso multi-turma inválido",
                    conteudo="Inclui turma de outro professor sem vínculo.",
                    turma_ids=["TURMA-ES-T01", "TURMA-IA-T02"],
                )
            )
        self.assertEqual(ctx_misto.exception.status_code, 403)
        self.assertEqual(
            listar_comunicados(
                usuario_id="sec-01",
                perfil_usuario=PerfilUsuario.SECRETARIA,
            ),
            [],
        )

    def test_us1_rejeita_turma_inexistente_e_encerrada_mas_permite_admin(self) -> None:
        with self.assertRaises(HTTPException) as ctx_404:
            publicar_comunicado(
                ComunicadoCreate(
                    usuario_id="prof-01",
                    perfil_usuario=PerfilUsuario.DOCENTE,
                    titulo="Turma inválida",
                    conteudo="Turma não existe no catálogo.",
                    turma_ids=["TURMA-INEXISTENTE"],
                )
            )
        self.assertEqual(ctx_404.exception.status_code, 404)

        with self.assertRaises(HTTPException) as ctx_409:
            publicar_comunicado(
                ComunicadoCreate(
                    usuario_id="prof-01",
                    perfil_usuario=PerfilUsuario.DOCENTE,
                    titulo="Turma encerrada",
                    conteudo="Tentativa em turma encerrada.",
                    turma_ids=["TURMA-ENC-01"],
                )
            )
        self.assertEqual(ctx_409.exception.status_code, 409)

        admin_aviso = publicar_comunicado(
            ComunicadoCreate(
                usuario_id="coord-01",
                perfil_usuario=PerfilUsuario.COORDENACAO,
                titulo="Comunicado da Coordenação",
                conteudo="Calendário de avaliações disponível no portal.",
                turma_ids=["TURMA-IA-T02"],
            )
        )
        self.assertEqual(admin_aviso.perfil_emissor, PerfilUsuario.COORDENACAO)

    # --- US2: Consulta, Ordenação por Recência, Busca e Isolamento ---

    def test_us2_ordenacao_recentes_busca_e_isolamento_discente(self) -> None:
        aviso_1 = publicar_comunicado(
            ComunicadoCreate(
                usuario_id="prof-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
                titulo="Material da Aula 01",
                conteudo="Slides disponíveis para revisão prévia.",
                turma_ids=["TURMA-ES-T01"],
            )
        )
        aviso_2 = publicar_comunicado(
            ComunicadoCreate(
                usuario_id="prof-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
                titulo="Avaliação Prática de SQL",
                conteudo="Entrega da atividade prática até sexta-feira.",
                turma_ids=["TURMA-ES-T01"],
            )
        )
        aviso_outra_turma = publicar_comunicado(
            ComunicadoCreate(
                usuario_id="prof-02",
                perfil_usuario=PerfilUsuario.DOCENTE,
                titulo="Seminário de IA",
                conteudo="Apresentação dos grupos na próxima semana.",
                turma_ids=["TURMA-IA-T02"],
            )
        )

        # Ajusta timestamps determinísticos para validar ordenação estrita por recência
        t0 = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
        servico_comunicados._comunicados[aviso_1.id] = aviso_1.model_copy(
            update={"publicado_em": t0}
        )
        servico_comunicados._comunicados[aviso_2.id] = aviso_2.model_copy(
            update={"publicado_em": t0 + timedelta(minutes=15)}
        )

        recentes = listar_avisos_recentes(
            usuario_id="alu-01",
            perfil_usuario=PerfilUsuario.ALUNO,
            limite=1,
        )
        self.assertEqual([a.id for a in recentes], [aviso_2.id])

        todos_alu1 = listar_comunicados(
            usuario_id="alu-01",
            perfil_usuario=PerfilUsuario.ALUNO,
        )
        self.assertEqual([a.id for a in todos_alu1], [aviso_2.id, aviso_1.id])

        # Busca sem acentuação ("avaliacao" encontra "Avaliação")
        busca_sem_acento = listar_comunicados(
            usuario_id="alu-01",
            perfil_usuario=PerfilUsuario.ALUNO,
            busca="avaliacao",
        )
        self.assertEqual([a.id for a in busca_sem_acento], [aviso_2.id])

        # Filtro por turma_id e isolamento de escopo docente
        filtrados_es = listar_comunicados(
            usuario_id="prof-01",
            perfil_usuario=PerfilUsuario.DOCENTE,
            turma_id="TURMA-ES-T01",
        )
        self.assertEqual([a.id for a in filtrados_es], [aviso_2.id, aviso_1.id])
        visao_prof2 = listar_comunicados(
            usuario_id="prof-02",
            perfil_usuario=PerfilUsuario.DOCENTE,
        )
        self.assertEqual([a.id for a in visao_prof2], [aviso_outra_turma.id])

        # Discente sem vínculo ativo na turma não acessa diretamente
        with self.assertRaises(HTTPException) as ctx_403:
            obter_comunicado(
                aviso_outra_turma.id,
                usuario_id="alu-01",
                perfil_usuario=PerfilUsuario.ALUNO,
            )
        self.assertEqual(ctx_403.exception.status_code, 403)

        # Trancamento de matrícula oculta comunicados da turma para o discente
        registrar_vinculo_discente(
            "TURMA-ES-T01",
            VinculoDiscenteRequest(discente_id="alu-01", status=StatusVinculoDiscente.TRANCADO),
        )
        self.assertEqual(
            listar_comunicados(usuario_id="alu-01", perfil_usuario=PerfilUsuario.ALUNO),
            [],
        )

    # --- US3: Edição, Remoção Lógica e Auditoria ---

    def test_us3_edicao_remocao_logica_e_auditoria_completa(self) -> None:
        comunicado = publicar_comunicado(
            ComunicadoCreate(
                usuario_id="prof-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
                titulo="Data da Prova I",
                conteudo="Prova marcada para dia 10/12 na sala 104.",
                turma_ids=["TURMA-ES-T01"],
            )
        )

        # Atualização sem título nem conteúdo deve falhar na validação
        with self.assertRaises(ValidationError):
            ComunicadoUpdate(
                usuario_id="prof-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
            )

        # Outro docente ou aluno não pode editar
        with self.assertRaises(HTTPException) as ctx_outro:
            editar_comunicado(
                comunicado.id,
                ComunicadoUpdate(
                    usuario_id="prof-02",
                    perfil_usuario=PerfilUsuario.DOCENTE,
                    titulo="Tentativa indevida",
                ),
            )
        self.assertEqual(ctx_outro.exception.status_code, 403)

        editado = editar_comunicado(
            comunicado.id,
            ComunicadoUpdate(
                usuario_id="prof-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
                titulo="Data da Prova I (Atualizada)",
                conteudo="Prova remarcada para dia 12/12 no Lab 02.",
                motivo="Ajuste de reserva do laboratório",
            ),
        )
        self.assertEqual(editado.titulo, "Data da Prova I (Atualizada)")
        self.assertIsNotNone(editado.atualizado_em)
        self.assertEqual(editado.atualizado_por, "prof-01")

        visivel_aluno = listar_avisos_recentes(
            usuario_id="alu-01",
            perfil_usuario=PerfilUsuario.ALUNO,
        )
        self.assertEqual(visivel_aluno[0].titulo, "Data da Prova I (Atualizada)")

        removido = remover_comunicado(
            comunicado.id,
            usuario_id="prof-01",
            perfil_usuario=PerfilUsuario.DOCENTE,
            motivo="Substituído por novo calendário",
        )
        self.assertEqual(removido.status, StatusComunicado.REMOVIDO)
        self.assertEqual(
            listar_avisos_recentes(usuario_id="alu-01", perfil_usuario=PerfilUsuario.ALUNO),
            [],
        )

        # Editar ou remover comunicado já removido retorna 409
        with self.assertRaises(HTTPException) as ctx_409_edit:
            editar_comunicado(
                comunicado.id,
                ComunicadoUpdate(
                    usuario_id="prof-01",
                    perfil_usuario=PerfilUsuario.DOCENTE,
                    titulo="Reedição inválida",
                ),
            )
        self.assertEqual(ctx_409_edit.exception.status_code, 409)

        with self.assertRaises(HTTPException) as ctx_409_del:
            remover_comunicado(
                comunicado.id,
                usuario_id="prof-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
            )
        self.assertEqual(ctx_409_del.exception.status_code, 409)

        # Auditoria restrita a perfis administrativos
        with self.assertRaises(HTTPException) as ctx_aud_doc:
            listar_auditoria_comunicados(
                usuario_id="prof-01",
                perfil_usuario=PerfilUsuario.DOCENTE,
            )
        self.assertEqual(ctx_aud_doc.exception.status_code, 403)

        eventos = listar_auditoria_comunicados(
            usuario_id="admin-01",
            perfil_usuario=PerfilUsuario.ADMIN,
            comunicado_id=comunicado.id,
        )
        self.assertEqual(
            [e.acao for e in eventos],
            [
                AcaoAuditoriaComunicado.PUBLICACAO,
                AcaoAuditoriaComunicado.EDICAO,
                AcaoAuditoriaComunicado.REMOCAO,
            ],
        )
        self.assertEqual(eventos[1].titulo_anterior, "Data da Prova I")
        self.assertEqual(eventos[1].titulo_novo, "Data da Prova I (Atualizada)")
        self.assertEqual(eventos[2].motivo, "Substituído por novo calendário")


if __name__ == "__main__":
    unittest.main()
