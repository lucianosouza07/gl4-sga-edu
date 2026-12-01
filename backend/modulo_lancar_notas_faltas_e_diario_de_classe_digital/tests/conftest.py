"""Fixtures isoladas para a suíte de testes do Diário de Classe Digital (SGA-32)."""

from pathlib import Path
from typing import Any
from fastapi.testclient import TestClient
import pytest

try:
    from ..repository import DiarioClasseRepository, get_repository
    from ..router import app
    from ..security import criar_token_sessao
except ImportError:
    from repository import DiarioClasseRepository, get_repository
    from router import app
    from security import criar_token_sessao


def _popular_base(repo: DiarioClasseRepository) -> dict[str, Any]:
    conn = repo._conectar()
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.executemany(
            "INSERT INTO Usuario (id_usuario, login, senha_hash, perfil_RBAC, statusCONTA) VALUES (?, ?, ?, ?, ?)",
            [
                (101, "aluno1@sga.edu", "$2b$12$hash", 1, 1),
                (201, "prof.carlos@sga.edu", "$2b$12$hash", 2, 1),
                (202, "prof.marina@sga.edu", "$2b$12$hash", 2, 1),
                (301, "sec.maria@sga.edu", "$2b$12$hash", 3, 1),
                (401, "fin.joao@sga.edu", "$2b$12$hash", 4, 1),
                (501, "admin.ti@sga.edu", "$2b$12$hash", 5, 1),
                (502, "prof.inativo@sga.edu", "$2b$12$hash", 2, 0),
            ],
        )
        conn.execute(
            "INSERT INTO Departamento (id_departamento, codigo, nome, sigla) VALUES (1, 'DCOMP', 'Computação', 'DC')"
        )
        conn.executemany(
            "INSERT INTO Professor (id, nome, email, cpf, telefone, departamento, titulacao, Usuario_id_usuario) VALUES (?, ?, ?, ?, ?, 'Computação', 'Doutorado', ?)",
            [
                (1, "Prof. Carlos Silva", "carlos@sga.edu", "11122233344", "11999990001", 201),
                (2, "Profa. Marina Alves", "marina@sga.edu", "22233344455", "11999990002", 202),
            ],
        )
        conn.execute(
            "INSERT INTO Curso (id_curso, codigo_mec, nome, grau_academico, modalidade, carga_horaria_total, duracao_semestres, departamento_id) VALUES (1, 'MEC-SI', 'Sistemas de Informação', 'Bacharelado', 'PRESENCIAL', 3000, 8, 1)"
        )
        conn.execute(
            "INSERT INTO MatrizCurricular (id_matriz, curso_id, codigo_matriz, ano_vigencia, semestre_vigencia, carga_horaria_minima) VALUES (1, 1, 'SI-2026', 2026, 1, 3000)"
        )
        conn.execute(
            "INSERT INTO Disciplina (id_disciplina, matriz_id, codigo, nome, semestre_ideal, carga_horaria, creditos) VALUES (1, 1, 'SI201', 'Estruturas de Dados', 2, 60, 4)"
        )
        conn.execute(
            "INSERT INTO PeriodoLetivo (id_periodo, codigo, ano, semestre, data_inicio, data_fim, status_periodo) VALUES (1, '2026.2', 2026, 2, '2026-08-01', '2026-12-15', 'EM_ANDAMENTO')"
        )
        conn.execute(
            "INSERT INTO Sala (id_sala, codigo_sala, bloco, capacidade) VALUES (1, 'LAB-01', 'Bloco A', 40)"
        )
        conn.executemany(
            "INSERT INTO Turma (id_turma, codigo_turma, disciplina_id, periodo_letivo_id, professor_id, sala_id, turno, vagas_totais, vagas_ocupadas, status_turma) VALUES (?, ?, 1, 1, ?, 1, 'NOTURNO', 40, 3, ?)",
            [
                (10, "SI201-20262-A", 1, "ABERTA"),
                (11, "SI201-20262-B", 2, "ABERTA"),
            ],
        )
        conn.executemany(
            "INSERT INTO Usuario (id_usuario, login, senha_hash, perfil_RBAC, statusCONTA) VALUES (?, ?, '$2b$12$hash', 1, 1)",
            [(102, "aluno2@sga.edu"), (103, "aluno3@sga.edu"), (104, "aluno4@sga.edu")],
        )
        conn.executemany(
            "INSERT INTO Aluno (matricula, Usuario_id_usuario, nome, email, cpf, telefone, data_nascimento, curso_id, status_academico) VALUES (?, ?, ?, ?, ?, ?, '2002-01-01', 1, 'ATIVO')",
            [
                (20260001, 101, "Ana Beatriz", "ana@email.com", "12345678901", "11988880001"),
                (20260002, 102, "Bruno Souza", "bruno@email.com", "23456789012", "11988880002"),
                (20260003, 103, "Carla Mendes", "carla@email.com", "34567890123", "11988880003"),
                (20260004, 104, "Daniel Cancelado", "daniel@email.com", "45678901234", "11988880004"),
            ],
        )
        conn.executemany(
            "INSERT INTO MatriculaTurma (aluno_matricula, turma_id, data_matricula, situacao) VALUES (?, 10, '2026-08-01T10:00:00Z', ?)",
            [
                (20260001, "CURSANDO"),
                (20260002, "CURSANDO"),
                (20260003, "CURSANDO"),
                (20260004, "CANCELADA"),
            ],
        )
        conn.execute("COMMIT")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()

    return {
        "turma_carlos": 10,
        "turma_marina": 11,
        "alunos": [20260001, 20260002, 20260003],
        "aluno_cancelado": 20260004,
        "tokens": {
            "aluno": criar_token_sessao(101, 1),
            "prof_carlos": criar_token_sessao(201, 2),
            "prof_marina": criar_token_sessao(202, 2),
            "secretaria": criar_token_sessao(301, 3),
            "financeiro": criar_token_sessao(401, 4),
            "admin": criar_token_sessao(501, 5),
            "prof_inativo": criar_token_sessao(502, 2),
            "expirado": criar_token_sessao(201, 2, ttl_segundos=-10),
        },
    }


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def contexto(tmp_path: Path) -> dict[str, Any]:
    db_file = tmp_path / "test_diario.db"
    repo = DiarioClasseRepository(str(db_file))
    dados = _popular_base(repo)
    app.dependency_overrides[get_repository] = lambda: repo
    client = TestClient(app)
    try:
        yield {"client": client, "repo": repo, **dados}
    finally:
        app.dependency_overrides.clear()
