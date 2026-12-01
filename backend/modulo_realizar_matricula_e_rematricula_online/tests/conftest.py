"""Fixtures isoladas para a suíte de testes de Matrícula e Rematrícula Online (SGA-28)."""

from pathlib import Path
from typing import Any
from fastapi.testclient import TestClient
import pytest

try:
    from ..repository import MatriculaOnlineRepository, get_repository
    from ..router import app
    from ..security import criar_token_sessao
except ImportError:
    from repository import MatriculaOnlineRepository, get_repository
    from router import app
    from security import criar_token_sessao


def _popular_base_academica(repo: MatriculaOnlineRepository) -> dict[str, Any]:
    """Cria massa completa de cursos, matrizes, disciplinas, turmas, alunos, contratos e perfis."""
    conn = repo._conectar()
    try:
        conn.execute("BEGIN IMMEDIATE")

        # Usuários de todos os perfis RBAC + conta inativa
        usuarios = [
            (101, "aluno.regular@sga.edu", "$2b$12$hash", 1, 1),
            (102, "aluno.equiv@sga.edu", "$2b$12$hash", 1, 1),
            (103, "aluno.ingressante@sga.edu", "$2b$12$hash", 1, 1),
            (104, "aluno.inadimplente@sga.edu", "$2b$12$hash", 1, 1),
            (105, "aluno.trancado@sga.edu", "$2b$12$hash", 1, 1),
            (201, "prof.carlos@sga.edu", "$2b$12$hash", 2, 1),
            (301, "sec.maria@sga.edu", "$2b$12$hash", 3, 1),
            (401, "fin.joao@sga.edu", "$2b$12$hash", 4, 1),
            (501, "admin.ti@sga.edu", "$2b$12$hash", 5, 1),
            (502, "conta.inativa@sga.edu", "$2b$12$hash", 1, 0),
        ]
        conn.executemany(
            """
            INSERT INTO Usuario (id_usuario, login, senha_hash, perfil_RBAC, statusCONTA)
            VALUES (?, ?, ?, ?, ?)
            """,
            usuarios,
        )

        # Departamentos, Professor e Cursos
        conn.execute(
            "INSERT INTO Departamento (id_departamento, codigo, nome, sigla) VALUES (1, 'DCOMP', 'Computação', 'DC')"
        )
        conn.execute(
            "INSERT INTO Departamento (id_departamento, codigo, nome, sigla) VALUES (2, 'DADM', 'Administração', 'DA')"
        )
        conn.execute(
            """
            INSERT INTO Professor (id, nome, email, cpf, telefone, departamento, titulacao, Usuario_id_usuario)
            VALUES (1, 'Prof. Carlos Silva', 'carlos@sga.edu', '11122233344', '11999990000', 'Computação', 'Doutorado', 201)
            """
        )
        conn.execute(
            """
            INSERT INTO Curso (id_curso, codigo_mec, nome, grau_academico, modalidade, carga_horaria_total, duracao_semestres, departamento_id, coordenador_id, ativo)
            VALUES (1, 'MEC-SI-01', 'Sistemas de Informação', 'Bacharelado', 'PRESENCIAL', 3000, 8, 1, 1, 1)
            """
        )
        conn.execute(
            """
            INSERT INTO Curso (id_curso, codigo_mec, nome, grau_academico, modalidade, carga_horaria_total, duracao_semestres, departamento_id, coordenador_id, ativo)
            VALUES (2, 'MEC-ADM-01', 'Administração', 'Bacharelado', 'PRESENCIAL', 3000, 8, 2, NULL, 1)
            """
        )

        # Alunos (com dados sensíveis no banco para validar minimização LGPD nas respostas)
        alunos = [
            (20260001, 101, "Ana Beatriz Lima", "ana.lima@email.com", "12345678901", "11988881111", "2002-05-10", 1, "ATIVO", 8.50),
            (20260002, 102, "Bruno Henrique Souza", "bruno.souza@email.com", "23456789012", "11988882222", "2001-03-22", 1, "ATIVO", 7.80),
            (20260003, 103, "Carla Mendes", "carla.mendes@email.com", "34567890123", "11988883333", "2005-01-15", 1, "ATIVO", 0.00),
            (20260004, 104, "Daniel Oliveira", "daniel.oliveira@email.com", "45678901234", "11988884444", "2000-11-30", 1, "ATIVO", 7.10),
            (20260005, 105, "Eduarda Costa", "eduarda.costa@email.com", "56789012345", "11988885555", "2001-08-19", 1, "TRANCADO", 6.90),
            (20260006, 502, "Felipe Inativo", "felipe.inativo@email.com", "67890123456", "11988886666", "2001-07-07", 1, "ATIVO", 6.50),
        ]
        conn.executemany(
            """
            INSERT INTO Aluno (matricula, Usuario_id_usuario, nome, email, cpf, telefone, data_nascimento, curso_id, status_academico, ira)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            alunos,
        )

        # Matrizes Curriculares
        conn.execute(
            "INSERT INTO MatrizCurricular (id_matriz, curso_id, codigo_matriz, ano_vigencia, semestre_vigencia, carga_horaria_minima, ativa) VALUES (1, 1, 'SI-2026-1', 2026, 1, 3000, 1)"
        )
        conn.execute(
            "INSERT INTO MatrizCurricular (id_matriz, curso_id, codigo_matriz, ano_vigencia, semestre_vigencia, carga_horaria_minima, ativa) VALUES (2, 2, 'ADM-2026-1', 2026, 1, 3000, 1)"
        )

        # Disciplinas
        disciplinas = [
            (1, 1, "SI101", "Algoritmos", 1, 60, 4, "OBRIGATORIA"),
            (2, 1, "SI101E", "Lógica de Programação", 1, 60, 4, "OPTATIVA"),
            (3, 1, "SI201", "Estruturas de Dados", 2, 60, 4, "OBRIGATORIA"),
            (4, 1, "SI202", "Banco de Dados", 2, 60, 4, "OBRIGATORIA"),
            (5, 1, "SI203", "Laboratório de Banco de Dados", 2, 30, 2, "OBRIGATORIA"),
            (6, 1, "SI301", "Engenharia de Software", 3, 60, 4, "OBRIGATORIA"),
            (7, 2, "ADM101", "Teoria Geral da Administração", 1, 60, 4, "OBRIGATORIA"),
        ]
        conn.executemany(
            """
            INSERT INTO Disciplina (id_disciplina, matriz_id, codigo, nome, semestre_ideal, carga_horaria, creditos, natureza)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            disciplinas,
        )

        # Pré-requisitos, Correquisitos e Equivalências
        # D3 (Estruturas de Dados) exige D1 (Algoritmos) como PRE_REQUISITO
        # D6 (Engenharia de Software) exige D3 (Estruturas de Dados) como PRE_REQUISITO
        # D5 (Lab BD) exige D4 (Banco de Dados) como CORREQUISITO
        conn.executemany(
            """
            INSERT INTO PreRequisito (disciplina_id, requisito_disciplina_id, tipo_requisito)
            VALUES (?, ?, ?)
            """,
            [
                (3, 1, "PRE_REQUISITO"),
                (6, 3, "PRE_REQUISITO"),
                (5, 4, "CORREQUISITO"),
            ],
        )
        # Equivalência ativa: D2 (Lógica de Programação) <-> D1 (Algoritmos)
        conn.execute(
            """
            INSERT INTO EquivalenciaDisciplina (disciplina_origem_id, disciplina_equivalente_id, portaria_aprovacao, ativa)
            VALUES (2, 1, 'PORT-COL-2026/01', 1)
            """
        )

        # Períodos Letivos
        conn.executemany(
            """
            INSERT INTO PeriodoLetivo (id_periodo, codigo, ano, semestre, data_inicio, data_fim, status_periodo)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (1, "2026.1", 2026, 1, "2026-02-01", "2026-06-30", "ENCERRADO"),
                (2, "2026.2", 2026, 2, "2026-08-01", "2026-12-15", "ABERTO"),
            ],
        )

        # Salas
        conn.executemany(
            "INSERT INTO Sala (id_sala, codigo_sala, bloco, capacidade, tipo_sala) VALUES (?, ?, ?, ?, ?)",
            [
                (1, "LAB-01", "Bloco A", 40, "LABORATORIO"),
                (2, "SALA-102", "Bloco B", 40, "SALA_AULA"),
            ],
        )

        # Turmas (período encerrado P1 para histórico + período aberto P2 para oferta)
        turmas = [
            # Histórico P1 (encerrado)
            (1, "SI101-20261-A", 1, 1, 1, 1, "NOTURNO", 40, 20, "ENCERRADA"),
            (2, "SI101E-20261-A", 2, 1, 1, 1, "NOTURNO", 40, 10, "ENCERRADA"),
            # Oferta P2 (aberto)
            (10, "SI101-20262-A", 1, 2, 1, 1, "NOTURNO", 30, 5, "ABERTA"),
            (11, "SI201-20262-A", 3, 2, 1, 1, "NOTURNO", 30, 10, "ABERTA"),
            (12, "SI201-20262-B", 3, 2, 1, 2, "MATUTINO", 30, 8, "ABERTA"),
            (13, "SI202-20262-A", 4, 2, 1, 2, "NOTURNO", 30, 12, "ABERTA"),
            (14, "SI203-20262-A", 5, 2, 1, 1, "NOTURNO", 30, 4, "ABERTA"),
            (15, "SI203-20262-CHOQUE", 5, 2, 1, 2, "NOTURNO", 30, 2, "ABERTA"),
            (16, "SI301-20262-A", 6, 2, 1, 2, "NOTURNO", 30, 3, "ABERTA"),
            (17, "SI202-20262-ULT", 4, 2, 1, 1, "NOTURNO", 1, 0, "ABERTA"),
            (18, "SI101-20262-LOT", 1, 2, 1, 2, "MATUTINO", 2, 2, "ABERTA"),
            (19, "SI101-20262-FEC", 1, 2, 1, 2, "MATUTINO", 30, 0, "FECHADA"),
            (20, "ADM101-20262-A", 7, 2, 1, 2, "NOTURNO", 30, 5, "ABERTA"),
        ]
        conn.executemany(
            """
            INSERT INTO Turma (id_turma, codigo_turma, disciplina_id, periodo_letivo_id, professor_id, sala_id, turno, vagas_totais, vagas_ocupadas, status_turma)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            turmas,
        )

        # Horários das turmas
        horarios = [
            (10, 2, "19:00", "20:40"),  # Seg 19:00-20:40
            (11, 2, "19:00", "20:40"),  # Seg 19:00-20:40 (colide com 10; contíguo com 13)
            (12, 4, "08:00", "09:40"),  # Qua 08:00-09:40
            (13, 2, "20:40", "22:20"),  # Seg 20:40-22:20 (contíguo com 11 -> SEM choque!)
            (14, 3, "19:00", "20:40"),  # Ter 19:00-20:40
            (15, 2, "20:00", "21:40"),  # Seg 20:00-21:40 (interseção parcial com 11 e 13!)
            (16, 5, "19:00", "20:40"),  # Qui 19:00-20:40
            (17, 6, "19:00", "20:40"),  # Sex 19:00-20:40 (última vaga)
            (18, 7, "08:00", "09:40"),  # Sab 08:00-09:40 (lotada)
            (19, 7, "10:00", "11:40"),  # Sab 10:00-11:40 (fechada)
            (20, 5, "20:40", "22:20"),  # Qui 20:40-22:20 (curso ADM)
        ]
        conn.executemany(
            "INSERT INTO HorarioTurma (turma_id, dia_semana, hora_inicio, hora_fim) VALUES (?, ?, ?, ?)",
            horarios,
        )

        # Histórico anterior (2026.1):
        # 20260001 (regular) aprovado em D1 (Algoritmos)
        # 20260002 (equivalência) aprovado em D2 (Lógica de Programação, equivalente ativa de D1)
        # 20260004 (inadimplente) aprovado em D1 (Algoritmos)
        conn.executemany(
            """
            INSERT INTO MatriculaTurma (aluno_matricula, turma_id, data_matricula, media_final, percentual_frequencia, situacao)
            VALUES (?, ?, '2026-02-05T10:00:00Z', 8.50, 95.00, 'APROVADO')
            """,
            [
                (20260001, 1),
                (20260002, 2),
                (20260004, 1),
            ],
        )

        # Contratos Financeiros e Cobranças
        conn.executemany(
            """
            INSERT INTO ContratoFinanceiro (id_contrato, numero_contrato, aluno_matricula, periodo_letivo_id, valor_semestral_bruto, quantidade_parcelas, situacao_adimplencia, assinado_em)
            VALUES (?, ?, ?, ?, 6000.00, 6, ?, '2026-01-20T12:00:00Z')
            """,
            [
                (1, "CTR-2026-0001", 20260001, 1, "ADIMPLENTE"),
                (2, "CTR-2026-0002", 20260002, 1, "ADIMPLENTE"),
                (3, "CTR-2026-0004", 20260004, 1, "INADIMPLENTE"),
            ],
        )
        conn.execute(
            """
            INSERT INTO CobrancaMensalidade (
                id_cobranca, nosso_numero, contrato_id, numero_parcela, competencia,
                valor_nominal, valor_desconto, valor_final, data_vencimento,
                linha_digitavel_boleto, payload_pix_copia_cola, status_cobranca
            ) VALUES (
                1, 'NN-2026-0004-05', 3, 5, '2026-05',
                1000.00, 0.00, 1000.00, '2026-05-10',
                '34191.79001 01043.510047 91020.150008 4 900000100000',
                '00020126580014BR.GOV.BCB.PIX0136chave-secreta',
                'ATRASADA'
            )
            """
        )

        conn.execute("COMMIT")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()

    return {
        "periodo_encerrado_id": 1,
        "periodo_aberto_id": 2,
        "aluno_regular": 20260001,
        "aluno_equiv": 20260002,
        "aluno_ingressante": 20260003,
        "aluno_inadimplente": 20260004,
        "aluno_trancado": 20260005,
        "turmas": {
            "algoritmos": 10,
            "ed_seg": 11,
            "ed_qua": 12,
            "bd_seg_contiguo": 13,
            "lab_bd_ter": 14,
            "lab_bd_choque": 15,
            "eng_soft": 16,
            "ultima_vaga": 17,
            "lotada": 18,
            "fechada": 19,
            "fora_matriz_adm": 20,
        },
        "tokens": {
            "aluno_regular": criar_token_sessao(101, 1),
            "aluno_equiv": criar_token_sessao(102, 1),
            "aluno_ingressante": criar_token_sessao(103, 1),
            "aluno_inadimplente": criar_token_sessao(104, 1),
            "aluno_trancado": criar_token_sessao(105, 1),
            "professor": criar_token_sessao(201, 2),
            "secretaria": criar_token_sessao(301, 3),
            "financeiro": criar_token_sessao(401, 4),
            "admin": criar_token_sessao(501, 5),
            "conta_inativa": criar_token_sessao(502, 1),
            "expirado": criar_token_sessao(101, 1, ttl_segundos=-10),
        },
    }


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def contexto(tmp_path: Path) -> dict[str, Any]:
    db_file = tmp_path / "test_matricula_online.db"
    repo = MatriculaOnlineRepository(str(db_file))
    dados = _popular_base_academica(repo)
    app.dependency_overrides[get_repository] = lambda: repo
    client = TestClient(app)
    try:
        yield {"client": client, "repo": repo, **dados}
    finally:
        app.dependency_overrides.clear()
