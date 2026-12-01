"""Fixtures isoladas para testes de Planos de Aula, Materiais e Atividades (SGA-34)."""

from pathlib import Path
from typing import Any
from fastapi.testclient import TestClient
import pytest

try:
    from ..repository import PlanosMateriaisRepository, get_repository
    from ..router import app
    from ..security import criar_token_sessao
except ImportError:
    from repository import PlanosMateriaisRepository, get_repository
    from router import app
    from security import criar_token_sessao


def _popular_base(repo: PlanosMateriaisRepository) -> dict[str, Any]:
    conn = repo._conectar()
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.executemany(
            "INSERT INTO Usuario (id_usuario, login, senha_hash, perfil_RBAC, statusCONTA) VALUES (?, ?, '$2b$12$hash', ?, ?)",
            [
                (101, "aluno.matriculado@sga.edu", 1, 1),
                (102, "aluno.nao.matriculado@sga.edu", 1, 1),
                (201, "prof.carlos@sga.edu", 2, 1),
                (202, "prof.marina@sga.edu", 2, 1),
                (301, "sec.maria@sga.edu", 3, 1),
                (401, "fin.joao@sga.edu", 4, 1),
                (501, "admin.ti@sga.edu", 5, 1),
                (502, "conta.inativa@sga.edu", 2, 0),
            ],
        )
        conn.execute("INSERT INTO Departamento (id_departamento, codigo, nome, sigla) VALUES (1, 'DCOMP', 'Computação', 'DC')")
        conn.executemany(
            "INSERT INTO Professor (id, nome, email, cpf, telefone, departamento, titulacao, Usuario_id_usuario) VALUES (?, ?, ?, ?, '11999990000', 'Computação', 'Doutorado', ?)",
            [
                (1, "Prof. Carlos", "carlos@sga.edu", "11122233344", 201),
                (2, "Profa. Marina", "marina@sga.edu", "22233344455", 202),
            ],
        )
        conn.execute("INSERT INTO Curso (id_curso, codigo_mec, nome, grau_academico, carga_horaria_total, duracao_semestres, departamento_id) VALUES (1, 'MEC-SI', 'Sistemas', 'Bacharelado', 3000, 8, 1)")
        conn.execute("INSERT INTO MatrizCurricular (id_matriz, curso_id, codigo_matriz, ano_vigencia, semestre_vigencia, carga_horaria_minima) VALUES (1, 1, 'SI-2026', 2026, 1, 3000)")
        conn.execute("INSERT INTO Disciplina (id_disciplina, matriz_id, codigo, nome, semestre_ideal, carga_horaria, creditos) VALUES (1, 1, 'SI201', 'Estruturas de Dados', 2, 60, 4)")
        conn.execute("INSERT INTO PeriodoLetivo (id_periodo, codigo, ano, semestre, data_inicio, data_fim) VALUES (1, '2026.2', 2026, 2, '2026-08-01', '2026-12-15')")
        conn.executemany(
            "INSERT INTO Turma (id_turma, codigo_turma, disciplina_id, periodo_letivo_id, professor_id, turno, vagas_totais) VALUES (?, ?, 1, 1, ?, 'NOTURNO', 40)",
            [(10, "SI201-A", 1), (11, "SI201-B", 2)],
        )
        conn.executemany(
            "INSERT INTO Aluno (matricula, Usuario_id_usuario, nome, curso_id) VALUES (?, ?, ?, 1)",
            [(20260001, 101, "Ana Matriculada"), (20260002, 102, "Bruno Outro")],
        )
        conn.execute("INSERT INTO MatriculaTurma (aluno_matricula, turma_id, data_matricula, situacao) VALUES (20260001, 10, '2026-08-01T10:00:00Z', 'CURSANDO')")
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
        "tokens": {
            "aluno_matriculado": criar_token_sessao(101, 1),
            "aluno_nao_matriculado": criar_token_sessao(102, 1),
            "prof_carlos": criar_token_sessao(201, 2),
            "prof_marina": criar_token_sessao(202, 2),
            "secretaria": criar_token_sessao(301, 3),
            "financeiro": criar_token_sessao(401, 4),
            "admin": criar_token_sessao(501, 5),
            "inativo": criar_token_sessao(502, 2),
            "expirado": criar_token_sessao(201, 2, ttl_segundos=-10),
        },
    }


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def contexto(tmp_path: Path) -> dict[str, Any]:
    repo = PlanosMateriaisRepository(str(tmp_path / "test_planos.db"))
    dados = _popular_base(repo)
    app.dependency_overrides[get_repository] = lambda: repo
    client = TestClient(app)
    try:
        yield {"client": client, "repo": repo, **dados}
    finally:
        app.dependency_overrides.clear()
