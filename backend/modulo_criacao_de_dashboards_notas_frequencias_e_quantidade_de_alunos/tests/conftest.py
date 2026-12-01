"""Fixtures isoladas e seeds realistas multi-perfil para testes dos Dashboards Acadêmicos."""

import os
from pathlib import Path
import sys
from typing import Any
from fastapi.testclient import TestClient
import pytest

MODULE_DIR = Path(__file__).resolve().parent.parent
if str(MODULE_DIR) not in sys.path:
    sys.path.insert(0, str(MODULE_DIR))

from repository import DashboardsRepository, get_repository  # noqa: E402
from security import criar_token_sessao  # noqa: E402
from schemas import (  # noqa: E402
    PERFIL_ADMIN_ID,
    PERFIL_ALUNO_ID,
    PERFIL_FINANCEIRO_ID,
    PERFIL_PROFESSOR_ID,
    PERFIL_SECRETARIA_ID,
)


def _popular_dados_base(repo: DashboardsRepository) -> dict[str, Any]:
    """Popula cenário realista com 2 cursos, 3 períodos, 4 turmas, múltiplos status, notas e chamadas."""
    with repo._conectar() as conn:
        # Usuários
        usuarios = [
            (1, "admin@sga.edu", "$2b$12$hash", PERFIL_ADMIN_ID, 1),
            (2, "secretaria@sga.edu", "$2b$12$hash", PERFIL_SECRETARIA_ID, 1),
            (3, "coordenador.es@sga.edu", "$2b$12$hash", PERFIL_PROFESSOR_ID, 1),
            (4, "prof.ricardo@sga.edu", "$2b$12$hash", PERFIL_PROFESSOR_ID, 1),
            (5, "prof.semturma@sga.edu", "$2b$12$hash", PERFIL_PROFESSOR_ID, 1),
            (6, "financeiro@sga.edu", "$2b$12$hash", PERFIL_FINANCEIRO_ID, 1),
            (7, "inativo@sga.edu", "$2b$12$hash", PERFIL_ADMIN_ID, 0),
            (10, "aluno.ana@sga.edu", "$2b$12$hash", PERFIL_ALUNO_ID, 1),
            (11, "aluno.bruno@sga.edu", "$2b$12$hash", PERFIL_ALUNO_ID, 1),
            (12, "aluno.carla@sga.edu", "$2b$12$hash", PERFIL_ALUNO_ID, 1),
            (13, "aluno.diego@sga.edu", "$2b$12$hash", PERFIL_ALUNO_ID, 1),
            (14, "aluno.elena@sga.edu", "$2b$12$hash", PERFIL_ALUNO_ID, 1),
            (15, "aluno.fabio@sga.edu", "$2b$12$hash", PERFIL_ALUNO_ID, 1),
            (16, "aluno.gabi@sga.edu", "$2b$12$hash", PERFIL_ALUNO_ID, 1),
            (17, "aluno.hugo@sga.edu", "$2b$12$hash", PERFIL_ALUNO_ID, 1),
        ]
        conn.executemany(
            "INSERT INTO Usuario (id_usuario, login, senha_hash, perfil_RBAC, statusCONTA) VALUES (?, ?, ?, ?, ?)",
            usuarios,
        )

        # Departamentos
        conn.executemany(
            "INSERT INTO Departamento (id_departamento, codigo, nome, sigla) VALUES (?, ?, ?, ?)",
            [
                (1, "DEP-COMP", "Departamento de Computação", "DCOMP"),
                (2, "DEP-ADM", "Departamento de Administração", "DADM"),
            ],
        )

        # Professores
        conn.executemany(
            """
            INSERT INTO Professor (id, nome, email, cpf, telefone, departamento, titulacao, Usuario_id_usuario)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (1, "Profª Ana Coord", "coord.es@sga.edu", "11111111111", "71999990001", "DCOMP", "Doutorado", 3),
                (2, "Prof. Ricardo", "ricardo@sga.edu", "22222222222", "71999990002", "DCOMP", "Mestrado", 4),
                (3, "Prof. Sem Turma", "semturma@sga.edu", "33333333333", "71999990003", "DADM", "Mestrado", 5),
            ],
        )

        # Cursos (Curso 1 coordenado por Prof 1; Curso 2 sem coordenador)
        conn.executemany(
            """
            INSERT INTO Curso (id_curso, codigo_mec, nome, grau_academico, carga_horaria_total, duracao_semestres, departamento_id, coordenador_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (1, "MEC-ES-01", "Engenharia de Software", "Bacharelado", 3200, 8, 1, 1),
                (2, "MEC-ADM-02", "Administração", "Bacharelado", 3000, 8, 2, None),
            ],
        )

        # Matrizes Curriculares
        conn.executemany(
            """
            INSERT INTO MatrizCurricular (id_matriz, curso_id, codigo_matriz, ano_vigencia, semestre_vigencia, carga_horaria_minima)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                (1, 1, "MAT-ES-2025", 2025, 1, 3200),
                (2, 2, "MAT-ADM-2025", 2025, 1, 3000),
            ],
        )

        # Disciplinas
        conn.executemany(
            """
            INSERT INTO Disciplina (id_disciplina, matriz_id, codigo, nome, semestre_ideal, carga_horaria, creditos)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (1, 1, "ES101", "Engenharia de Requisitos", 1, 60, 4),
                (2, 1, "ES201", "Arquitetura de Software", 2, 60, 4),
                (3, 2, "ADM101", "Gestão Financeira", 1, 60, 4),
            ],
        )

        # Períodos Letivos (3 períodos para testar evolução temporal e ultimos_periodos)
        conn.executemany(
            """
            INSERT INTO PeriodoLetivo (id_periodo, codigo, ano, semestre, data_inicio, data_fim, status_periodo)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (1, "2025.2", 2025, 2, "2025-08-01", "2025-12-15", "ENCERRADO"),
                (2, "2026.1", 2026, 1, "2026-02-01", "2026-06-30", "ENCERRADO"),
                (3, "2026.2", 2026, 2, "2026-08-01", "2026-12-15", "EM_ANDAMENTO"),
                (4, "2027.1", 2027, 1, "2027-02-01", "2027-06-30", "PLANEJADO"),
            ],
        )

        # Turmas:
        # Turma 1 (2025.2, ES101, Prof 2, NOTURNO, 40 vagas)
        # Turma 2 (2026.1, ES101, Prof 2, NOTURNO, 30 vagas)
        # Turma 3 (2026.2, ES201, Prof 1, MATUTINO, 20 vagas)
        # Turma 4 (2026.2, ADM101, Prof 2, VESPERTINO, 25 vagas)
        conn.executemany(
            """
            INSERT INTO Turma (id_turma, codigo_turma, disciplina_id, periodo_letivo_id, professor_id, turno, vagas_totais, vagas_ocupadas, status_turma)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (1, "ES101-2025.2-N", 1, 1, 2, "NOTURNO", 40, 2, "ENCERRADA"),
                (2, "ES101-2026.1-N", 1, 2, 2, "NOTURNO", 30, 3, "ENCERRADA"),
                (3, "ES201-2026.2-M", 2, 3, 1, "MATUTINO", 20, 4, "ABERTA"),
                (4, "ADM101-2026.2-V", 3, 3, 2, "VESPERTINO", 25, 2, "ABERTA"),
            ],
        )

        # Alunos (com dados sensíveis CPF/email/telefone para testar que NUNCA vazam via LGPD)
        conn.executemany(
            """
            INSERT INTO Aluno (matricula, Usuario_id_usuario, nome, email, cpf, telefone, data_nascimento, curso_id, status_academico, ira)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (2026001, 10, "Ana Silva", "ana.privado@email.com", "123.456.789-01", "71988881111", "2001-05-10", 1, "ATIVO", 8.50),
                (2026002, 11, "Bruno Costa", "bruno.privado@email.com", "123.456.789-02", "71988881112", "2000-03-14", 1, "ATIVO", 6.00),
                (2026003, 12, "Carla Dias", "carla.privado@email.com", "123.456.789-03", "71988881113", "2002-07-20", 1, "ATIVO", 4.50),
                (2026004, 13, "Diego Lima", "diego.privado@email.com", "123.456.789-04", "71988881114", "1999-11-01", 1, "TRANCADO", 5.20),
                (2026005, 14, "Elena Rocha", "elena.privado@email.com", "123.456.789-05", "71988881115", "2001-01-12", 2, "ATIVO", 9.00),
                (2026006, 15, "Fabio Melo", "fabio.privado@email.com", "123.456.789-06", "71988881116", "2000-09-25", 2, "TRANSFERIDO", 3.20),
                (2026007, 16, "Gabi Nunes", "gabi.privado@email.com", "123.456.789-07", "71988881117", "1998-04-30", 2, "CANCELADO", 0.00),
                (2026008, 17, "Hugo Alves", "hugo.privado@email.com", "123.456.789-08", "71988881118", "1997-12-08", 1, "JUBILADO", 2.10),
            ],
        )

        # MatriculaTurma:
        # id=1: Ana (2026001) na Turma 1 (2025.2) -> media 8.50 (8.0-10.0), freq 90.00% (REGULAR), APROVADO
        # id=2: Bruno (2026002) na Turma 1 (2025.2) -> media 6.00 (fronteira 6.0-7.9, APROVADO), freq 80.00% (fronteira REGULAR), APROVADO
        # id=3: Ana (2026001) na Turma 2 (2026.1) -> media 7.50 (6.0-7.9), freq 75.00% (fronteira ALERTA_FREQUENCIA), APROVADO
        # id=4: Carla (2026003) na Turma 2 (2026.1) -> media 5.99 (4.0-5.9, REPROVADO), freq 74.99% (fronteira LIMITE_FALTAS_ATINGIDO), REPROVADO_POR_FALTA
        # id=5: Diego (2026004) na Turma 2 (2026.1) -> media 3.50 (0.0-3.9), freq 60.00% (LIMITE_FALTAS_ATINGIDO), REPROVADO_POR_NOTA
        # id=6: Ana (2026001) na Turma 3 (2026.2) -> media NULL mas com AvaliacaoNota (8.0 peso 1, 9.0 peso 1 => 8.50), com chamadas (4/4 = 100% REGULAR), CURSANDO
        # id=7: Bruno (2026002) na Turma 3 (2026.2) -> media NULL e SEM AvaliacaoNota, SEM RegistroFrequencia (default 100.0, CURSANDO -> sem_lancamento_nota e sem_lancamento_frequencia!)
        # id=8: Carla (2026003) na Turma 3 (2026.2) -> media NULL com AvaliacaoNota (5.0 peso 1 => 5.00), com chamadas (3/4 = 75.00% ALERTA_FREQUENCIA), CURSANDO
        # id=9: Ana (2026001) na Turma 4 (2026.2) -> Ana matriculada em 2 turmas em 2026.2! media 9.20, com chamadas (2/4 = 50.00% LIMITE_FALTAS_ATINGIDO), CURSANDO
        # id=10: Elena (2026005) na Turma 4 (2026.2) -> media 9.00, com chamadas (4/4 = 100.00% REGULAR), CURSANDO
        conn.executemany(
            """
            INSERT INTO MatriculaTurma (id_matricula_turma, aluno_matricula, turma_id, data_matricula, media_final, percentual_frequencia, situacao)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (1, 2026001, 1, "2025-08-01T10:00:00Z", 8.50, 90.00, "APROVADO"),
                (2, 2026002, 1, "2025-08-01T10:05:00Z", 6.00, 80.00, "APROVADO"),
                (3, 2026001, 2, "2026-02-01T10:00:00Z", 7.50, 75.00, "APROVADO"),
                (4, 2026003, 2, "2026-02-01T10:05:00Z", 5.99, 74.99, "REPROVADO_POR_FALTA"),
                (5, 2026004, 2, "2026-02-01T10:10:00Z", 3.50, 60.00, "REPROVADO_POR_NOTA"),
                (6, 2026001, 3, "2026-08-01T10:00:00Z", None, 100.00, "CURSANDO"),
                (7, 2026002, 3, "2026-08-01T10:05:00Z", None, 100.00, "CURSANDO"),
                (8, 2026003, 3, "2026-08-01T10:10:00Z", None, 75.00, "CURSANDO"),
                (9, 2026001, 4, "2026-08-02T10:00:00Z", 9.20, 50.00, "CURSANDO"),
                (10, 2026005, 4, "2026-08-02T10:05:00Z", 9.00, 100.00, "CURSANDO"),
            ],
        )

        # AvaliacaoNota para matrículas em andamento sem media_final (id=6 e id=8)
        conn.executemany(
            """
            INSERT INTO AvaliacaoNota (matricula_turma_id, etapa, nota, peso, data_lancamento)
            VALUES (?, ?, ?, ?, ?)
            """,
            [
                (6, "AV1", 8.00, 1.00, "2026-09-10T10:00:00Z"),
                (6, "AV2", 9.00, 1.00, "2026-10-10T10:00:00Z"),
                (8, "AV1", 5.00, 1.00, "2026-09-10T10:00:00Z"),
            ],
        )

        # RegistroFrequencia para matrículas em andamento (id=6, id=8, id=9, id=10; id=7 fica SEM chamadas!)
        conn.executemany(
            """
            INSERT INTO RegistroFrequencia (matricula_turma_id, data_aula, presente, quantidade_aulas)
            VALUES (?, ?, ?, ?)
            """,
            [
                # id=6: 4/4 = 100%
                (6, "2026-08-10", 1, 2),
                (6, "2026-08-17", 1, 2),
                # id=8: 3/4 = 75% (fronteira ALERTA_FREQUENCIA)
                (8, "2026-08-10", 1, 3),
                (8, "2026-08-17", 0, 1),
                # id=9: 2/4 = 50% (LIMITE_FALTAS_ATINGIDO)
                (9, "2026-08-11", 1, 2),
                (9, "2026-08-18", 0, 2),
                # id=10: 4/4 = 100%
                (10, "2026-08-11", 1, 2),
                (10, "2026-08-18", 1, 2),
            ],
        )

        # MovimentacoesAcademicas de evasão deferidas
        conn.executemany(
            """
            INSERT INTO MovimentacaoAcademica (aluno_matricula, periodo_letivo_id, tipo_movimentacao, motivo, status_movimentacao, data_registro)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                (2026004, 2, "TRANCAMENTO", "Motivos pessoais", "DEFERIDO", "2026-05-01T12:00:00Z"),
                (2026006, 3, "TRANSFERENCIA", "Mudança de cidade", "DEFERIDO", "2026-09-01T12:00:00Z"),
                (2026007, 3, "CANCELAMENTO", "Desistência", "DEFERIDO", "2026-09-05T12:00:00Z"),
                (2026008, 2, "JUBILAMENTO", "Prazo máximo excedido", "INDEFERIDO", "2026-05-10T12:00:00Z"),
            ],
        )
        conn.commit()

    return {
        "cursos": {"es": 1, "adm": 2},
        "disciplinas": {"es101": 1, "es201": 2, "adm101": 3},
        "periodos": {"2025.2": 1, "2026.1": 2, "2026.2": 3, "2027.1": 4},
        "turmas": {"t1": 1, "t2": 2, "t3": 3, "t4": 4},
        "alunos": {
            "ana": 2026001,
            "bruno": 2026002,
            "carla": 2026003,
            "diego": 2026004,
            "elena": 2026005,
        },
    }


@pytest.fixture()
def db_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> DashboardsRepository:
    db_file = tmp_path / "test_dashboards.db"
    monkeypatch.setenv("SGA_DASHBOARDS_DB_PATH", str(db_file))
    monkeypatch.setenv("SGA_SESSION_SECRET", "segredo-teste-dashboards-2026")
    repo = DashboardsRepository(str(db_file))
    _popular_dados_base(repo)
    return repo


@pytest.fixture()
def tokens(db_repo: DashboardsRepository) -> dict[str, str]:
    return {
        "admin": criar_token_sessao(1, PERFIL_ADMIN_ID),
        "secretaria": criar_token_sessao(2, PERFIL_SECRETARIA_ID),
        "coordenador": criar_token_sessao(3, PERFIL_PROFESSOR_ID),
        "professor": criar_token_sessao(4, PERFIL_PROFESSOR_ID),
        "professor_sem_turma": criar_token_sessao(5, PERFIL_PROFESSOR_ID),
        "financeiro": criar_token_sessao(6, PERFIL_FINANCEIRO_ID),
        "inativo": criar_token_sessao(7, PERFIL_ADMIN_ID),
        "aluno_ana": criar_token_sessao(10, PERFIL_ALUNO_ID),
        "aluno_bruno": criar_token_sessao(11, PERFIL_ALUNO_ID),
    }


@pytest.fixture()
def client(db_repo: DashboardsRepository) -> TestClient:
    from router import app

    app.dependency_overrides[get_repository] = lambda: db_repo
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
