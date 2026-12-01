"""Fixtures compartilhadas com banco SQLite temporário e seeds acadêmicos realistas (SGA-30)."""

from pathlib import Path
from typing import Any
from fastapi.testclient import TestClient
import pytest

from modulo_emitir_historico_escolar_e_declaracoes_com_qr_code.repository import (
    DocumentoDiscenteRepository,
    get_repository,
)
from modulo_emitir_historico_escolar_e_declaracoes_com_qr_code.router import app
from modulo_emitir_historico_escolar_e_declaracoes_com_qr_code.security import criar_token_sessao


@pytest.fixture()
def repo(tmp_path: Path) -> DocumentoDiscenteRepository:
    """Cria banco SQLite isolado por teste e popula cenário completo de cursos, alunos e turmas."""
    db_file = tmp_path / "sga30_test.db"
    repository = DocumentoDiscenteRepository(str(db_file))

    # Usuários (perfis: 1=Aluno, 2=Professor, 3=Secretaria, 4=Financeiro, 5=Admin)
    usuarios = [
        (10, "aluno.ativo@sga.edu.br", "hash", 1, 1),
        (11, "aluno.ingressante@sga.edu.br", "hash", 1, 1),
        (12, "aluno.trancado@sga.edu.br", "hash", 1, 1),
        (13, "aluno.outrocurso@sga.edu.br", "hash", 1, 1),
        (14, "aluno.concluinte@sga.edu.br", "hash", 1, 1),
        (20, "coord.si@sga.edu.br", "hash", 2, 1),
        (21, "prof.comum@sga.edu.br", "hash", 2, 1),
        (30, "secretaria@sga.edu.br", "hash", 3, 1),
        (40, "financeiro@sga.edu.br", "hash", 4, 1),
        (50, "admin@sga.edu.br", "hash", 5, 1),
        (51, "inativo@sga.edu.br", "hash", 3, 0),
    ]
    for uid, login, shash, perfil, ativo in usuarios:
        repository.execute_raw(
            "INSERT INTO Usuario (id_usuario, login, senha_hash, perfil_RBAC, statusCONTA) VALUES (?, ?, ?, ?, ?)",
            (uid, login, shash, perfil, ativo),
        )

    # Departamentos e Professores
    repository.execute_raw(
        "INSERT INTO Departamento (id_departamento, codigo, nome, sigla) VALUES (1, 'DCET', 'Ciências Exatas e Tecnológicas', 'DCET')"
    )
    repository.execute_raw(
        "INSERT INTO Departamento (id_departamento, codigo, nome, sigla) VALUES (2, 'DCH', 'Ciências Humanas', 'DCH')"
    )
    repository.execute_raw(
        """
        INSERT INTO Professor (id, nome, email, cpf, departamento, titulacao, Usuario_id_usuario)
        VALUES (1, 'Prof. Carlos Coordenador', 'coord.si@sga.edu.br', '11122233344', 'DCET', 'Doutorado', 20)
        """
    )
    repository.execute_raw(
        """
        INSERT INTO Professor (id, nome, email, cpf, departamento, titulacao, Usuario_id_usuario)
        VALUES (2, 'Profa. Ana Docente', 'prof.comum@sga.edu.br', '55566677788', 'DCET', 'Mestrado', 21)
        """
    )

    # Cursos e Matrizes
    repository.execute_raw(
        """
        INSERT INTO Curso (id_curso, codigo_mec, nome, grau_academico, modalidade, carga_horaria_total, duracao_semestres, departamento_id, coordenador_id)
        VALUES (1, 'MEC-SI-001', 'Sistemas de Informação', 'Bacharelado', 'PRESENCIAL', 240, 8, 1, 1)
        """
    )
    repository.execute_raw(
        """
        INSERT INTO Curso (id_curso, codigo_mec, nome, grau_academico, modalidade, carga_horaria_total, duracao_semestres, departamento_id, coordenador_id)
        VALUES (2, 'MEC-DIR-002', 'Direito', 'Bacharelado', 'PRESENCIAL', 300, 10, 2, NULL)
        """
    )
    repository.execute_raw(
        "INSERT INTO MatrizCurricular (id_matriz, curso_id, codigo_matriz, ano_vigencia, semestre_vigencia, carga_horaria_minima, ativa) VALUES (1, 1, 'MAT-SI-2024', 2024, 1, 240, 1)"
    )
    repository.execute_raw(
        "INSERT INTO MatrizCurricular (id_matriz, curso_id, codigo_matriz, ano_vigencia, semestre_vigencia, carga_horaria_minima, ativa) VALUES (2, 2, 'MAT-DIR-2024', 2024, 1, 300, 1)"
    )

    # Disciplinas
    disciplinas = [
        (1, 1, "SI101", "Algoritmos e Programação", 1, 60, 4, "OBRIGATORIA"),
        (2, 1, "SI102", "Banco de Dados Relacional", 2, 60, 4, "OBRIGATORIA"),
        (3, 1, "SI201", "Engenharia de Software", 3, 60, 4, "OBRIGATORIA"),
        (4, 1, "SI202", "Segurança da Informação", 4, 60, 4, "OBRIGATORIA"),
        (5, 2, "DIR101", "Direito Constitucional", 1, 60, 4, "OBRIGATORIA"),
    ]
    for d in disciplinas:
        repository.execute_raw(
            "INSERT INTO Disciplina (id_disciplina, matriz_id, codigo, nome, semestre_ideal, carga_horaria, creditos, natureza) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            d,
        )

    # Períodos letivos
    periodos = [
        (1, "2025.1", 2025, 1, "2025-02-01", "2025-06-30", "ENCERRADO"),
        (2, "2025.2", 2025, 2, "2025-08-01", "2025-12-15", "ENCERRADO"),
        (3, "2026.1", 2026, 1, "2026-02-01", "2026-06-30", "ENCERRADO"),
        (4, "2026.2", 2026, 2, "2026-08-01", "2026-12-15", "EM_ANDAMENTO"),
    ]
    for p in periodos:
        repository.execute_raw(
            "INSERT INTO PeriodoLetivo (id_periodo, codigo, ano, semestre, data_inicio, data_fim, status_periodo) VALUES (?, ?, ?, ?, ?, ?, ?)",
            p,
        )

    # Turmas
    turmas = [
        (1, "SI101-2025.1", 1, 1, 2, "NOTURNO", 40, 20, "ENCERRADA"),
        (2, "SI102-2025.2", 2, 2, 2, "NOTURNO", 40, 20, "ENCERRADA"),
        (3, "SI201-2026.1", 3, 3, 1, "NOTURNO", 40, 20, "ENCERRADA"),
        (4, "SI202-2026.2", 4, 4, 1, "NOTURNO", 40, 20, "ABERTA"),
        (5, "SI101-2026.2", 1, 4, 2, "MATUTINO", 40, 10, "ABERTA"),
        (6, "DIR101-2026.2", 5, 4, None, "MATUTINO", 40, 15, "ABERTA"),
    ]
    for t in turmas:
        repository.execute_raw(
            "INSERT INTO Turma (id_turma, codigo_turma, disciplina_id, periodo_letivo_id, professor_id, turno, vagas_totais, vagas_ocupadas, status_turma) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            t,
        )

    # Alunos
    alunos = [
        (2025001, 10, "Maria Silva Oliveira", "aluno.ativo@sga.edu.br", "12345678901", "71999990001", 1, "ATIVO", 8.50),
        (2026002, 11, "João Pedro Ingressante", "aluno.ingressante@sga.edu.br", "12345678902", "71999990002", 1, "ATIVO", 0.00),
        (2024003, 12, "Lucas Ferreira Trancado", "aluno.trancado@sga.edu.br", "12345678903", "71999990003", 1, "TRANCADO", 7.00),
        (2026004, 13, "Beatriz Costa Direito", "aluno.outrocurso@sga.edu.br", "12345678904", "71999990004", 2, "ATIVO", 0.00),
        (2023005, 14, "Rafael Mendes Concluinte", "aluno.concluinte@sga.edu.br", "12345678905", "71999990005", 1, "ATIVO", 9.00),
    ]
    for a in alunos:
        repository.execute_raw(
            "INSERT INTO Aluno (matricula, Usuario_id_usuario, nome, email, cpf, telefone, curso_id, status_academico, ira) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            a,
        )

    # Matrículas em Turmas
    # Aluno 2025001 (Maria): SI101 APROVADO (9.0, 60h), SI102 APROVADO (8.0, 60h), SI201 APROVEITAMENTO (None, 60h), SI202 CURSANDO (2026.2)
    # IRA esperado = (9.0*60 + 8.0*60) / 120 = 8.50; CH integralizada = 180h / 240h (75.0% -> provavel_concluinte=True)
    matriculas = [
        (2025001, 1, "2025-02-02T10:00:00Z", 9.0, 95.0, "APROVADO"),
        (2025001, 2, "2025-08-02T10:00:00Z", 8.0, 90.0, "APROVADO"),
        (2025001, 3, "2026-02-02T10:00:00Z", None, 100.0, "APROVEITAMENTO"),
        (2025001, 4, "2026-08-02T10:00:00Z", None, 100.0, "CURSANDO"),
        # Aluno 2026002 (João Ingressante): apenas 1 disciplina CURSANDO em 2026.2, sem notas ainda
        (2026002, 5, "2026-08-03T10:00:00Z", None, 100.0, "CURSANDO"),
        # Aluno 2024003 (Lucas Trancado): 1 disciplina aprovada em 2025.1, nenhuma em 2026.2
        (2024003, 1, "2025-02-02T10:00:00Z", 7.0, 88.0, "APROVADO"),
        # Aluno 2026004 (Beatriz Direito): 1 disciplina CURSANDO em 2026.2
        (2026004, 6, "2026-08-03T10:00:00Z", None, 100.0, "CURSANDO"),
        # Aluno 2023005 (Rafael Concluinte): 3 disciplinas aprovadas (180h / 240h = 75%)
        (2023005, 1, "2025-02-02T10:00:00Z", 9.5, 96.0, "APROVADO"),
        (2023005, 2, "2025-08-02T10:00:00Z", 8.5, 92.0, "APROVADO"),
        (2023005, 3, "2026-02-02T10:00:00Z", 9.0, 94.0, "APROVADO"),
    ]
    for m in matriculas:
        repository.execute_raw(
            "INSERT INTO MatriculaTurma (aluno_matricula, turma_id, data_matricula, media_final, percentual_frequencia, situacao) VALUES (?, ?, ?, ?, ?, ?)",
            m,
        )

    yield repository
    repository.close()


@pytest.fixture()
def client(repo: DocumentoDiscenteRepository) -> TestClient:
    app.dependency_overrides[get_repository] = lambda: repo
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def tokens() -> dict[str, dict[str, str]]:
    """Headers Authorization prontos para cada perfil RBAC de teste."""
    mapa: dict[str, tuple[int, int]] = {
        "aluno_ativo": (10, 1),
        "aluno_ingressante": (11, 1),
        "aluno_trancado": (12, 1),
        "aluno_direito": (13, 1),
        "aluno_concluinte": (14, 1),
        "coordenador_si": (20, 2),
        "professor_comum": (21, 2),
        "secretaria": (30, 3),
        "financeiro": (40, 4),
        "admin": (50, 5),
        "inativo": (51, 3),
    }
    return {
        chave: {"Authorization": f"Bearer {criar_token_sessao(uid, pid)}"}
        for chave, (uid, pid) in mapa.items()
    }
