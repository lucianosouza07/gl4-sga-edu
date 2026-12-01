"""Persistência relacional SQLite transacional e consultas analíticas para Dashboards Acadêmicos."""

from datetime import datetime, timezone
import json
import os
import sqlite3
import threading
from typing import Any, Optional

try:
    from .audit_service import serializar_auditoria_json
except ImportError:
    from audit_service import serializar_auditoria_json

PERFIS_INICIAIS: tuple[tuple[int, str, str], ...] = (
    (1, "Aluno", "Acesso ao portal discente, matrícula online, consulta de notas, frequência e documentos"),
    (2, "Professor", "Acesso ao portal docente, lançamento de notas, frequência e coordenação de curso"),
    (3, "Secretaria", "Gestão acadêmica, matrizes curriculares, turmas, movimentação discente e acervo digital MEC"),
    (4, "Financeiro", "Gestão de contratos educacionais, cobranças, bolsas, descontos e conciliação bancária"),
    (5, "Admin", "Governança de TI, administração de perfis RBAC, MFA, consentimento LGPD e trilhas de auditoria"),
)

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS Perfil (
    id_perfil INTEGER PRIMARY KEY AUTOINCREMENT,
    nome_perfil VARCHAR(50) NOT NULL UNIQUE,
    descricao VARCHAR(255) NULL
);

CREATE TABLE IF NOT EXISTS Usuario (
    id_usuario INTEGER PRIMARY KEY AUTOINCREMENT,
    login VARCHAR(255) NOT NULL UNIQUE,
    senha_hash VARCHAR(255) NOT NULL,
    perfil_RBAC INTEGER NOT NULL,
    tokenMFA VARCHAR(45) NULL,
    statusCONTA INTEGER NOT NULL DEFAULT 1,
    dadosIdentificacao VARCHAR(255) NULL,
    criado_em DATETIME DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_Usuario_Perfil
        FOREIGN KEY (perfil_RBAC)
        REFERENCES Perfil (id_perfil)
        ON DELETE RESTRICT
        ON UPDATE CASCADE
);

CREATE TABLE IF NOT EXISTS Departamento (
    id_departamento INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo VARCHAR(20) NOT NULL UNIQUE,
    nome VARCHAR(100) NOT NULL UNIQUE,
    sigla VARCHAR(15) NOT NULL UNIQUE,
    ativo BOOLEAN NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS Professor (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome VARCHAR(120) NOT NULL,
    email VARCHAR(120) NOT NULL UNIQUE,
    cpf VARCHAR(14) NOT NULL UNIQUE,
    telefone VARCHAR(20) NULL,
    departamento VARCHAR(80) NOT NULL,
    titulacao VARCHAR(50) NOT NULL,
    areaAtuacao VARCHAR(100) NULL,
    Usuario_id_usuario INTEGER NULL UNIQUE,
    CONSTRAINT fk_Professor_Usuario1
        FOREIGN KEY (Usuario_id_usuario)
        REFERENCES Usuario (id_usuario)
        ON DELETE SET NULL
        ON UPDATE CASCADE
);

CREATE TABLE IF NOT EXISTS Curso (
    id_curso INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo_mec VARCHAR(30) NOT NULL UNIQUE,
    nome VARCHAR(120) NOT NULL UNIQUE,
    grau_academico VARCHAR(40) NOT NULL,
    modalidade VARCHAR(30) NOT NULL DEFAULT 'PRESENCIAL',
    carga_horaria_total INTEGER NOT NULL,
    duracao_semestres INTEGER NOT NULL,
    departamento_id INTEGER NOT NULL,
    coordenador_id INTEGER NULL,
    ativo BOOLEAN NOT NULL DEFAULT 1,
    CONSTRAINT fk_Curso_Departamento
        FOREIGN KEY (departamento_id)
        REFERENCES Departamento (id_departamento)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,
    CONSTRAINT fk_Curso_Coordenador
        FOREIGN KEY (coordenador_id)
        REFERENCES Professor (id)
        ON DELETE SET NULL
        ON UPDATE CASCADE
);

CREATE TABLE IF NOT EXISTS MatrizCurricular (
    id_matriz INTEGER PRIMARY KEY AUTOINCREMENT,
    curso_id INTEGER NOT NULL,
    codigo_matriz VARCHAR(30) NOT NULL UNIQUE,
    ano_vigencia INTEGER NOT NULL,
    semestre_vigencia INTEGER NOT NULL,
    carga_horaria_minima INTEGER NOT NULL,
    ativa BOOLEAN NOT NULL DEFAULT 1,
    CONSTRAINT fk_MatrizCurricular_Curso
        FOREIGN KEY (curso_id)
        REFERENCES Curso (id_curso)
        ON DELETE RESTRICT
        ON UPDATE CASCADE
);

CREATE TABLE IF NOT EXISTS Disciplina (
    id_disciplina INTEGER PRIMARY KEY AUTOINCREMENT,
    matriz_id INTEGER NOT NULL,
    codigo VARCHAR(20) NOT NULL UNIQUE,
    nome VARCHAR(120) NOT NULL,
    semestre_ideal INTEGER NOT NULL,
    carga_horaria INTEGER NOT NULL,
    creditos INTEGER NOT NULL,
    natureza VARCHAR(25) NOT NULL DEFAULT 'OBRIGATORIA',
    ementa TEXT NULL,
    CONSTRAINT fk_Disciplina_MatrizCurricular
        FOREIGN KEY (matriz_id)
        REFERENCES MatrizCurricular (id_matriz)
        ON DELETE RESTRICT
        ON UPDATE CASCADE
);

CREATE TABLE IF NOT EXISTS PeriodoLetivo (
    id_periodo INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo VARCHAR(15) NOT NULL UNIQUE,
    ano INTEGER NOT NULL,
    semestre INTEGER NOT NULL,
    data_inicio DATE NOT NULL,
    data_fim DATE NOT NULL,
    status_periodo VARCHAR(25) NOT NULL DEFAULT 'EM_ANDAMENTO'
);

CREATE TABLE IF NOT EXISTS Turma (
    id_turma INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo_turma VARCHAR(30) NOT NULL UNIQUE,
    disciplina_id INTEGER NOT NULL,
    periodo_letivo_id INTEGER NOT NULL,
    professor_id INTEGER NULL,
    sala_id INTEGER NULL,
    turno VARCHAR(20) NOT NULL,
    vagas_totais INTEGER NOT NULL,
    vagas_ocupadas INTEGER NOT NULL DEFAULT 0,
    status_turma VARCHAR(25) NOT NULL DEFAULT 'ABERTA',
    CONSTRAINT fk_Turma_Disciplina
        FOREIGN KEY (disciplina_id)
        REFERENCES Disciplina (id_disciplina)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,
    CONSTRAINT fk_Turma_PeriodoLetivo
        FOREIGN KEY (periodo_letivo_id)
        REFERENCES PeriodoLetivo (id_periodo)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,
    CONSTRAINT fk_Turma_Professor
        FOREIGN KEY (professor_id)
        REFERENCES Professor (id)
        ON DELETE SET NULL
        ON UPDATE CASCADE
);

CREATE TABLE IF NOT EXISTS Aluno (
    matricula INTEGER PRIMARY KEY,
    Usuario_id_usuario INTEGER NOT NULL UNIQUE,
    nome VARCHAR(120) NULL,
    email VARCHAR(120) NULL UNIQUE,
    cpf VARCHAR(14) NULL UNIQUE,
    telefone VARCHAR(20) NULL,
    data_nascimento DATE NULL,
    curso_id INTEGER NULL,
    status_academico VARCHAR(30) NOT NULL DEFAULT 'ATIVO',
    ira DECIMAL(4,2) NOT NULL DEFAULT 0.00,
    CONSTRAINT fk_Aluno_Usuario
        FOREIGN KEY (Usuario_id_usuario)
        REFERENCES Usuario (id_usuario)
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    CONSTRAINT fk_Aluno_Curso
        FOREIGN KEY (curso_id)
        REFERENCES Curso (id_curso)
        ON DELETE SET NULL
        ON UPDATE CASCADE
);

CREATE TABLE IF NOT EXISTS MatriculaTurma (
    id_matricula_turma INTEGER PRIMARY KEY AUTOINCREMENT,
    aluno_matricula INTEGER NOT NULL,
    turma_id INTEGER NOT NULL,
    data_matricula DATETIME NOT NULL,
    media_final DECIMAL(4,2) NULL,
    percentual_frequencia DECIMAL(5,2) NOT NULL DEFAULT 100.00,
    situacao VARCHAR(30) NOT NULL DEFAULT 'CURSANDO',
    UNIQUE (aluno_matricula, turma_id),
    CONSTRAINT fk_MatriculaTurma_Aluno
        FOREIGN KEY (aluno_matricula)
        REFERENCES Aluno (matricula)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,
    CONSTRAINT fk_MatriculaTurma_Turma
        FOREIGN KEY (turma_id)
        REFERENCES Turma (id_turma)
        ON DELETE RESTRICT
        ON UPDATE CASCADE
);

CREATE TABLE IF NOT EXISTS AvaliacaoNota (
    id_avaliacao INTEGER PRIMARY KEY AUTOINCREMENT,
    matricula_turma_id INTEGER NOT NULL,
    etapa VARCHAR(30) NOT NULL,
    nota DECIMAL(4,2) NOT NULL CHECK (nota >= 0.00 AND nota <= 10.00),
    peso DECIMAL(4,2) NOT NULL DEFAULT 1.00,
    data_lancamento DATETIME NOT NULL,
    observacao VARCHAR(255) NULL,
    UNIQUE (matricula_turma_id, etapa),
    CONSTRAINT fk_AvaliacaoNota_MatriculaTurma
        FOREIGN KEY (matricula_turma_id)
        REFERENCES MatriculaTurma (id_matricula_turma)
        ON DELETE CASCADE
        ON UPDATE CASCADE
);

CREATE TABLE IF NOT EXISTS RegistroFrequencia (
    id_frequencia INTEGER PRIMARY KEY AUTOINCREMENT,
    matricula_turma_id INTEGER NOT NULL,
    data_aula DATE NOT NULL,
    presente BOOLEAN NOT NULL DEFAULT 1,
    quantidade_aulas INTEGER NOT NULL DEFAULT 2,
    justificativa VARCHAR(255) NULL,
    UNIQUE (matricula_turma_id, data_aula),
    CONSTRAINT fk_RegistroFrequencia_MatriculaTurma
        FOREIGN KEY (matricula_turma_id)
        REFERENCES MatriculaTurma (id_matricula_turma)
        ON DELETE CASCADE
        ON UPDATE CASCADE
);

CREATE TABLE IF NOT EXISTS MovimentacaoAcademica (
    id_movimentacao INTEGER PRIMARY KEY AUTOINCREMENT,
    aluno_matricula INTEGER NOT NULL,
    periodo_letivo_id INTEGER NOT NULL,
    tipo_movimentacao VARCHAR(30) NOT NULL,
    motivo TEXT NOT NULL,
    status_movimentacao VARCHAR(25) NOT NULL DEFAULT 'DEFERIDO',
    data_registro DATETIME NOT NULL,
    CONSTRAINT fk_Movimentacao_Aluno
        FOREIGN KEY (aluno_matricula)
        REFERENCES Aluno (matricula)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,
    CONSTRAINT fk_Movimentacao_PeriodoLetivo
        FOREIGN KEY (periodo_letivo_id)
        REFERENCES PeriodoLetivo (id_periodo)
        ON DELETE RESTRICT
        ON UPDATE CASCADE
);

CREATE TABLE IF NOT EXISTS LogAuditoriaSistema (
    id_auditoria INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id INTEGER NULL,
    entidade_afetada VARCHAR(80) NOT NULL,
    id_registro_afetado VARCHAR(64) NULL,
    acao VARCHAR(50) NOT NULL,
    dados_anteriores TEXT NULL,
    dados_novos TEXT NULL,
    ip_origem VARCHAR(45) NOT NULL,
    data_hora DATETIME NOT NULL,
    CONSTRAINT fk_LogAuditoriaSistema_Usuario
        FOREIGN KEY (usuario_id)
        REFERENCES Usuario (id_usuario)
        ON DELETE SET NULL
        ON UPDATE CASCADE
);

CREATE TRIGGER IF NOT EXISTS trg_bloquear_update_log_auditoria
BEFORE UPDATE ON LogAuditoriaSistema
BEGIN
    SELECT RAISE(ABORT, 'LogAuditoriaSistema e imutavel: UPDATE proibido.');
END;

CREATE TRIGGER IF NOT EXISTS trg_bloquear_delete_log_auditoria
BEFORE DELETE ON LogAuditoriaSistema
BEGIN
    SELECT RAISE(ABORT, 'LogAuditoriaSistema e imutavel: DELETE proibido.');
END;

CREATE INDEX IF NOT EXISTS idx_dash_matricula_turma_turma ON MatriculaTurma (turma_id);
CREATE INDEX IF NOT EXISTS idx_dash_matricula_turma_aluno ON MatriculaTurma (aluno_matricula);
CREATE INDEX IF NOT EXISTS idx_dash_avaliacao_matricula ON AvaliacaoNota (matricula_turma_id);
CREATE INDEX IF NOT EXISTS idx_dash_frequencia_matricula ON RegistroFrequencia (matricula_turma_id);
CREATE INDEX IF NOT EXISTS idx_dash_turma_periodo_prof ON Turma (periodo_letivo_id, professor_id);
CREATE INDEX IF NOT EXISTS idx_dash_aluno_curso_status ON Aluno (curso_id, status_academico);
CREATE INDEX IF NOT EXISTS idx_dash_auditoria_entidade_data ON LogAuditoriaSistema (entidade_afetada, data_hora);
"""


def agora_iso_utc() -> str:
    """Retorna carimbo de data/hora em UTC no formato ISO-8601."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class DashboardsRepository:
    """Repositório relacional SQLite transacional para leitura analítica e auditoria de dashboards."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self._lock = threading.RLock()
        self._init_db()

    def _conectar(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_db(self) -> None:
        diretorio = os.path.dirname(self.db_path)
        if diretorio:
            os.makedirs(diretorio, exist_ok=True)
        with self._lock:
            with self._conectar() as conn:
                conn.executescript(SCHEMA_SQL)
                conn.executemany(
                    "INSERT OR IGNORE INTO Perfil (id_perfil, nome_perfil, descricao) VALUES (?, ?, ?)",
                    PERFIS_INICIAIS,
                )
                conn.commit()

    # ------------------------------------------------------------------
    # Identidade, RBAC e validação de existência
    # ------------------------------------------------------------------

    def buscar_usuario_por_id(self, usuario_id: int) -> Optional[dict[str, Any]]:
        """Busca usuário autenticado e resolve seus vínculos de aluno, docente e coordenação."""
        with self._lock:
            with self._conectar() as conn:
                row = conn.execute(
                    """
                    SELECT
                        u.id_usuario,
                        u.login,
                        u.perfil_RBAC,
                        u.statusCONTA,
                        p.nome_perfil,
                        a.matricula AS aluno_matricula,
                        UPPER(a.status_academico) AS aluno_status_academico,
                        pr.id AS professor_id
                    FROM Usuario u
                    INNER JOIN Perfil p ON p.id_perfil = u.perfil_RBAC
                    LEFT JOIN Aluno a ON a.Usuario_id_usuario = u.id_usuario
                    LEFT JOIN Professor pr ON pr.Usuario_id_usuario = u.id_usuario
                    WHERE u.id_usuario = ?
                    """,
                    (usuario_id,),
                ).fetchone()
                if row is None:
                    return None

                dados = dict(row)
                aluno_matricula = dados["aluno_matricula"]
                professor_id = dados["professor_id"]

                cursos_coordenados_ids: list[int] = []
                turmas_docente_ids: list[int] = []
                cursos_docente_ids: list[int] = []
                disciplinas_docente_ids: list[int] = []
                turmas_coordenacao_ids: list[int] = []
                disciplinas_coordenacao_ids: list[int] = []
                turmas_aluno_ids: list[int] = []
                disciplinas_aluno_ids: list[int] = []

                if professor_id is not None:
                    cursos_coordenados_ids = [
                        int(r["id_curso"])
                        for r in conn.execute(
                            "SELECT id_curso FROM Curso WHERE coordenador_id = ?",
                            (professor_id,),
                        ).fetchall()
                    ]
                    rows_doc = conn.execute(
                        """
                        SELECT DISTINCT t.id_turma, d.id_disciplina, mc.curso_id
                        FROM Turma t
                        INNER JOIN Disciplina d ON d.id_disciplina = t.disciplina_id
                        INNER JOIN MatrizCurricular mc ON mc.id_matriz = d.matriz_id
                        WHERE t.professor_id = ?
                        """,
                        (professor_id,),
                    ).fetchall()
                    turmas_docente_ids = sorted({int(r["id_turma"]) for r in rows_doc})
                    disciplinas_docente_ids = sorted({int(r["id_disciplina"]) for r in rows_doc})
                    cursos_docente_ids = sorted({int(r["curso_id"]) for r in rows_doc})

                    if cursos_coordenados_ids:
                        placeholders = ",".join("?" for _ in cursos_coordenados_ids)
                        rows_coord_t = conn.execute(
                            f"""
                            SELECT DISTINCT t.id_turma
                            FROM Turma t
                            INNER JOIN Disciplina d ON d.id_disciplina = t.disciplina_id
                            INNER JOIN MatrizCurricular mc ON mc.id_matriz = d.matriz_id
                            WHERE mc.curso_id IN ({placeholders})
                            """,
                            cursos_coordenados_ids,
                        ).fetchall()
                        turmas_coordenacao_ids = sorted({int(r["id_turma"]) for r in rows_coord_t})

                        rows_coord_d = conn.execute(
                            f"""
                            SELECT DISTINCT d.id_disciplina
                            FROM Disciplina d
                            INNER JOIN MatrizCurricular mc ON mc.id_matriz = d.matriz_id
                            WHERE mc.curso_id IN ({placeholders})
                            """,
                            cursos_coordenados_ids,
                        ).fetchall()
                        disciplinas_coordenacao_ids = sorted({int(r["id_disciplina"]) for r in rows_coord_d})

                if aluno_matricula is not None:
                    rows_aluno = conn.execute(
                        """
                        SELECT DISTINCT mt.turma_id, t.disciplina_id
                        FROM MatriculaTurma mt
                        INNER JOIN Turma t ON t.id_turma = mt.turma_id
                        WHERE mt.aluno_matricula = ?
                        """,
                        (aluno_matricula,),
                    ).fetchall()
                    turmas_aluno_ids = sorted({int(r["turma_id"]) for r in rows_aluno})
                    disciplinas_aluno_ids = sorted({int(r["disciplina_id"]) for r in rows_aluno})

                dados["cursos_coordenados_ids"] = cursos_coordenados_ids
                dados["turmas_docente_ids"] = turmas_docente_ids
                dados["cursos_docente_ids"] = cursos_docente_ids
                dados["disciplinas_docente_ids"] = disciplinas_docente_ids
                dados["turmas_coordenacao_ids"] = turmas_coordenacao_ids
                dados["disciplinas_coordenacao_ids"] = disciplinas_coordenacao_ids
                dados["turmas_aluno_ids"] = turmas_aluno_ids
                dados["disciplinas_aluno_ids"] = disciplinas_aluno_ids
                return dados

    def buscar_periodo_por_id(self, periodo_id: int) -> Optional[dict[str, Any]]:
        with self._lock:
            with self._conectar() as conn:
                row = conn.execute(
                    "SELECT id_periodo, codigo, ano, semestre, status_periodo FROM PeriodoLetivo WHERE id_periodo = ?",
                    (periodo_id,),
                ).fetchone()
                return dict(row) if row else None

    def buscar_periodo_por_codigo(self, codigo: str) -> Optional[dict[str, Any]]:
        with self._lock:
            with self._conectar() as conn:
                row = conn.execute(
                    "SELECT id_periodo, codigo, ano, semestre, status_periodo FROM PeriodoLetivo WHERE codigo = ?",
                    (codigo,),
                ).fetchone()
                return dict(row) if row else None

    def listar_periodos_ordenados(self) -> list[dict[str, Any]]:
        with self._lock:
            with self._conectar() as conn:
                rows = conn.execute(
                    "SELECT id_periodo, codigo, ano, semestre, status_periodo FROM PeriodoLetivo ORDER BY ano ASC, semestre ASC, id_periodo ASC"
                ).fetchall()
                return [dict(r) for r in rows]

    def curso_existe(self, curso_id: int) -> bool:
        with self._lock:
            with self._conectar() as conn:
                row = conn.execute("SELECT 1 FROM Curso WHERE id_curso = ?", (curso_id,)).fetchone()
                return row is not None

    def disciplina_existe(self, disciplina_id: int) -> bool:
        with self._lock:
            with self._conectar() as conn:
                row = conn.execute("SELECT 1 FROM Disciplina WHERE id_disciplina = ?", (disciplina_id,)).fetchone()
                return row is not None

    def turma_existe(self, turma_id: int) -> bool:
        with self._lock:
            with self._conectar() as conn:
                row = conn.execute("SELECT 1 FROM Turma WHERE id_turma = ?", (turma_id,)).fetchone()
                return row is not None

    # ------------------------------------------------------------------
    # Consultas Analíticas de Notas e Frequências (US1 / US2)
    # ------------------------------------------------------------------

    def listar_matriculas_analiticas(
        self,
        *,
        escopo_tipo: str,
        aluno_matricula: Optional[int] = None,
        professor_id: Optional[int] = None,
        cursos_permitidos_ids: Optional[tuple[int, ...]] = None,
        periodo_letivo_id: Optional[int] = None,
        periodos_janela_ids: Optional[tuple[int, ...]] = None,
        curso_id: Optional[int] = None,
        disciplina_id: Optional[int] = None,
        turma_id: Optional[int] = None,
        turno: Optional[str] = None,
        situacao_academica: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """Retorna vínculos MatriculaTurma enriquecidos com notas (AvaliacaoNota) e chamadas (RegistroFrequencia), sem campos sensíveis LGPD."""
        where_clauses: list[str] = []
        params: list[Any] = []

        if escopo_tipo == "DISCENTE":
            where_clauses.append("a.matricula = ?")
            params.append(aluno_matricula)
        elif escopo_tipo == "DOCENTE":
            where_clauses.append("t.professor_id = ?")
            params.append(professor_id)
        elif escopo_tipo == "COORDENACAO":
            if cursos_permitidos_ids:
                ph = ",".join("?" for _ in cursos_permitidos_ids)
                where_clauses.append(f"(mc.curso_id IN ({ph}) OR t.professor_id = ?)")
                params.extend(cursos_permitidos_ids)
                params.append(professor_id)
            else:
                where_clauses.append("t.professor_id = ?")
                params.append(professor_id)

        if periodo_letivo_id is not None:
            where_clauses.append("t.periodo_letivo_id = ?")
            params.append(periodo_letivo_id)
        elif periodos_janela_ids is not None:
            if not periodos_janela_ids:
                return []
            ph = ",".join("?" for _ in periodos_janela_ids)
            where_clauses.append(f"t.periodo_letivo_id IN ({ph})")
            params.extend(periodos_janela_ids)

        if curso_id is not None:
            where_clauses.append("mc.curso_id = ?")
            params.append(curso_id)
        if disciplina_id is not None:
            where_clauses.append("d.id_disciplina = ?")
            params.append(disciplina_id)
        if turma_id is not None:
            where_clauses.append("t.id_turma = ?")
            params.append(turma_id)
        if turno is not None:
            where_clauses.append("UPPER(t.turno) = ?")
            params.append(turno.upper())
        if situacao_academica is not None:
            where_clauses.append("UPPER(a.status_academico) = ?")
            params.append(situacao_academica.upper())

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

        sql = f"""
            SELECT
                mt.id_matricula_turma,
                mt.aluno_matricula,
                mt.media_final,
                mt.percentual_frequencia,
                mt.situacao,
                COALESCE(a.nome, 'Discente ' || a.matricula) AS aluno_nome,
                UPPER(a.status_academico) AS aluno_status_academico,
                a.ira AS aluno_ira,
                a.curso_id AS aluno_curso_id,
                t.id_turma,
                t.codigo_turma,
                UPPER(t.turno) AS turma_turno,
                t.vagas_totais,
                t.professor_id,
                d.id_disciplina,
                d.codigo AS disciplina_codigo,
                d.nome AS disciplina_nome,
                d.carga_horaria AS disciplina_carga_horaria,
                c.id_curso,
                c.codigo_mec AS curso_codigo,
                c.nome AS curso_nome,
                pl.id_periodo AS periodo_letivo_id,
                pl.codigo AS periodo_letivo_codigo,
                pl.ano AS periodo_ano,
                pl.semestre AS periodo_semestre,
                COALESCE(av.qtd_avaliacoes, 0) AS qtd_avaliacoes,
                av.media_avaliacoes,
                COALESCE(rf.qtd_chamadas, 0) AS qtd_chamadas,
                COALESCE(rf.total_aulas, 0) AS total_aulas_chamada,
                COALESCE(rf.aulas_presentes, 0) AS aulas_presentes_chamada
            FROM MatriculaTurma mt
            INNER JOIN Aluno a ON a.matricula = mt.aluno_matricula
            INNER JOIN Turma t ON t.id_turma = mt.turma_id
            INNER JOIN Disciplina d ON d.id_disciplina = t.disciplina_id
            INNER JOIN MatrizCurricular mc ON mc.id_matriz = d.matriz_id
            INNER JOIN Curso c ON c.id_curso = mc.curso_id
            INNER JOIN PeriodoLetivo pl ON pl.id_periodo = t.periodo_letivo_id
            LEFT JOIN (
                SELECT
                    matricula_turma_id,
                    COUNT(*) AS qtd_avaliacoes,
                    CASE
                        WHEN SUM(peso) > 0 THEN ROUND(CAST(SUM(nota * peso) AS REAL) / CAST(SUM(peso) AS REAL), 2)
                        ELSE NULL
                    END AS media_avaliacoes
                FROM AvaliacaoNota
                GROUP BY matricula_turma_id
            ) av ON av.matricula_turma_id = mt.id_matricula_turma
            LEFT JOIN (
                SELECT
                    matricula_turma_id,
                    COUNT(*) AS qtd_chamadas,
                    SUM(quantidade_aulas) AS total_aulas,
                    SUM(CASE WHEN presente = 1 THEN quantidade_aulas ELSE 0 END) AS aulas_presentes
                FROM RegistroFrequencia
                GROUP BY matricula_turma_id
            ) rf ON rf.matricula_turma_id = mt.id_matricula_turma
            {where_sql}
            ORDER BY pl.ano ASC, pl.semestre ASC, c.id_curso ASC, t.id_turma ASC, a.matricula ASC
        """
        with self._lock:
            with self._conectar() as conn:
                rows = conn.execute(sql, params).fetchall()
                return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Consultas Analíticas de Quantidade de Alunos e Turmas (US3)
    # ------------------------------------------------------------------

    def listar_alunos_vinculados(
        self,
        *,
        escopo_tipo: str,
        cursos_permitidos_ids: Optional[tuple[int, ...]] = None,
        curso_id: Optional[int] = None,
        situacao_academica: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """Retorna alunos vinculados sem colunas sensíveis LGPD para contagem global/por curso."""
        where_clauses: list[str] = []
        params: list[Any] = []

        if escopo_tipo == "COORDENACAO":
            if not cursos_permitidos_ids:
                return []
            ph = ",".join("?" for _ in cursos_permitidos_ids)
            where_clauses.append(f"a.curso_id IN ({ph})")
            params.extend(cursos_permitidos_ids)

        if curso_id is not None:
            where_clauses.append("a.curso_id = ?")
            params.append(curso_id)
        if situacao_academica is not None:
            where_clauses.append("UPPER(a.status_academico) = ?")
            params.append(situacao_academica.upper())

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
        sql = f"""
            SELECT
                a.matricula,
                UPPER(a.status_academico) AS status_academico,
                a.curso_id,
                c.codigo_mec AS curso_codigo,
                c.nome AS curso_nome
            FROM Aluno a
            LEFT JOIN Curso c ON c.id_curso = a.curso_id
            {where_sql}
            ORDER BY a.matricula ASC
        """
        with self._lock:
            with self._conectar() as conn:
                rows = conn.execute(sql, params).fetchall()
                return [dict(r) for r in rows]

    def listar_turmas_analiticas(
        self,
        *,
        escopo_tipo: str,
        aluno_matricula: Optional[int] = None,
        professor_id: Optional[int] = None,
        cursos_permitidos_ids: Optional[tuple[int, ...]] = None,
        periodo_letivo_id: Optional[int] = None,
        periodos_janela_ids: Optional[tuple[int, ...]] = None,
        curso_id: Optional[int] = None,
        disciplina_id: Optional[int] = None,
        turma_id: Optional[int] = None,
        turno: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """Retorna turmas ofertadas no recorte com vagas totais, disciplina, curso e período letivo."""
        where_clauses: list[str] = []
        params: list[Any] = []

        if escopo_tipo == "DISCENTE":
            where_clauses.append(
                "EXISTS (SELECT 1 FROM MatriculaTurma mt2 WHERE mt2.turma_id = t.id_turma AND mt2.aluno_matricula = ?)"
            )
            params.append(aluno_matricula)
        elif escopo_tipo == "DOCENTE":
            where_clauses.append("t.professor_id = ?")
            params.append(professor_id)
        elif escopo_tipo == "COORDENACAO":
            if cursos_permitidos_ids:
                ph = ",".join("?" for _ in cursos_permitidos_ids)
                where_clauses.append(f"(mc.curso_id IN ({ph}) OR t.professor_id = ?)")
                params.extend(cursos_permitidos_ids)
                params.append(professor_id)
            else:
                where_clauses.append("t.professor_id = ?")
                params.append(professor_id)

        if periodo_letivo_id is not None:
            where_clauses.append("t.periodo_letivo_id = ?")
            params.append(periodo_letivo_id)
        elif periodos_janela_ids is not None:
            if not periodos_janela_ids:
                return []
            ph = ",".join("?" for _ in periodos_janela_ids)
            where_clauses.append(f"t.periodo_letivo_id IN ({ph})")
            params.extend(periodos_janela_ids)

        if curso_id is not None:
            where_clauses.append("mc.curso_id = ?")
            params.append(curso_id)
        if disciplina_id is not None:
            where_clauses.append("d.id_disciplina = ?")
            params.append(disciplina_id)
        if turma_id is not None:
            where_clauses.append("t.id_turma = ?")
            params.append(turma_id)
        if turno is not None:
            where_clauses.append("UPPER(t.turno) = ?")
            params.append(turno.upper())

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
        sql = f"""
            SELECT
                t.id_turma,
                t.codigo_turma,
                UPPER(t.turno) AS turno,
                t.vagas_totais,
                d.id_disciplina,
                d.nome AS disciplina_nome,
                c.id_curso,
                c.codigo_mec AS curso_codigo,
                c.nome AS curso_nome,
                pl.id_periodo AS periodo_letivo_id,
                pl.codigo AS periodo_letivo_codigo,
                pl.ano AS periodo_ano,
                pl.semestre AS periodo_semestre
            FROM Turma t
            INNER JOIN Disciplina d ON d.id_disciplina = t.disciplina_id
            INNER JOIN MatrizCurricular mc ON mc.id_matriz = d.matriz_id
            INNER JOIN Curso c ON c.id_curso = mc.curso_id
            INNER JOIN PeriodoLetivo pl ON pl.id_periodo = t.periodo_letivo_id
            {where_sql}
            ORDER BY pl.ano ASC, pl.semestre ASC, t.id_turma ASC
        """
        with self._lock:
            with self._conectar() as conn:
                rows = conn.execute(sql, params).fetchall()
                return [dict(r) for r in rows]

    def contar_evasoes_deferidas_por_periodo(
        self,
        *,
        escopo_tipo: str,
        cursos_permitidos_ids: Optional[tuple[int, ...]] = None,
        periodo_letivo_id: Optional[int] = None,
        periodos_janela_ids: Optional[tuple[int, ...]] = None,
        curso_id: Optional[int] = None,
        situacao_academica: Optional[str] = None,
    ) -> dict[int, int]:
        """Conta movimentações acadêmicas de evasão deferidas agrupadas por periodo_letivo_id."""
        if escopo_tipo in {"DOCENTE", "DISCENTE"}:
            return {}

        where_clauses: list[str] = [
            "UPPER(m.status_movimentacao) = 'DEFERIDO'",
            "UPPER(m.tipo_movimentacao) IN ('TRANCAMENTO', 'TRANSFERENCIA', 'CANCELAMENTO', 'JUBILAMENTO')",
        ]
        params: list[Any] = []

        if escopo_tipo == "COORDENACAO":
            if not cursos_permitidos_ids:
                return {}
            ph = ",".join("?" for _ in cursos_permitidos_ids)
            where_clauses.append(f"a.curso_id IN ({ph})")
            params.extend(cursos_permitidos_ids)

        if periodo_letivo_id is not None:
            where_clauses.append("m.periodo_letivo_id = ?")
            params.append(periodo_letivo_id)
        elif periodos_janela_ids is not None:
            if not periodos_janela_ids:
                return {}
            ph = ",".join("?" for _ in periodos_janela_ids)
            where_clauses.append(f"m.periodo_letivo_id IN ({ph})")
            params.extend(periodos_janela_ids)

        if curso_id is not None:
            where_clauses.append("a.curso_id = ?")
            params.append(curso_id)
        if situacao_academica is not None:
            where_clauses.append("UPPER(a.status_academico) = ?")
            params.append(situacao_academica.upper())

        where_sql = f"WHERE {' AND '.join(where_clauses)}"
        sql = f"""
            SELECT m.periodo_letivo_id, COUNT(*) AS total
            FROM MovimentacaoAcademica m
            INNER JOIN Aluno a ON a.matricula = m.aluno_matricula
            {where_sql}
            GROUP BY m.periodo_letivo_id
        """
        with self._lock:
            with self._conectar() as conn:
                rows = conn.execute(sql, params).fetchall()
                return {int(r["periodo_letivo_id"]): int(r["total"]) for r in rows}

    # ------------------------------------------------------------------
    # Trilha Imutável de Auditoria
    # ------------------------------------------------------------------

    def registrar_auditoria(
        self,
        *,
        usuario_id: Optional[int],
        acao: str,
        ip_origem: str,
        id_registro_afetado: Optional[str] = None,
        dados_novos: Optional[dict[str, Any]] = None,
        entidade_afetada: str = "DashboardAcademico",
    ) -> int:
        """Grava evento sanitizado e imutável em LogAuditoriaSistema."""
        with self._lock:
            with self._conectar() as conn:
                cur = conn.execute(
                    """
                    INSERT INTO LogAuditoriaSistema (
                        usuario_id,
                        entidade_afetada,
                        id_registro_afetado,
                        acao,
                        dados_anteriores,
                        dados_novos,
                        ip_origem,
                        data_hora
                    ) VALUES (?, ?, ?, ?, NULL, ?, ?, ?)
                    """,
                    (
                        usuario_id,
                        entidade_afetada,
                        id_registro_afetado,
                        acao,
                        serializar_auditoria_json(dados_novos),
                        ip_origem[:45],
                        agora_iso_utc(),
                    ),
                )
                conn.commit()
                return int(cur.lastrowid)

    def listar_auditoria(
        self,
        *,
        acao: Optional[str] = None,
        limite: int = 50,
    ) -> list[dict[str, Any]]:
        """Lista eventos de auditoria do módulo em ordem cronológica decrescente."""
        with self._lock:
            with self._conectar() as conn:
                params: list[Any] = ["DashboardAcademico"]
                where = "WHERE entidade_afetada = ?"
                if acao:
                    where += " AND acao = ?"
                    params.append(acao)
                params.append(limite)
                rows = conn.execute(
                    f"""
                    SELECT
                        id_auditoria,
                        usuario_id,
                        entidade_afetada,
                        id_registro_afetado,
                        acao,
                        dados_novos,
                        ip_origem,
                        data_hora
                    FROM LogAuditoriaSistema
                    {where}
                    ORDER BY id_auditoria DESC
                    LIMIT ?
                    """,
                    params,
                ).fetchall()
                resultado: list[dict[str, Any]] = []
                for row in rows:
                    item = dict(row)
                    if item["dados_novos"]:
                        try:
                            item["dados_novos"] = json.loads(item["dados_novos"])
                        except Exception:
                            item["dados_novos"] = {"raw": item["dados_novos"]}
                    resultado.append(item)
                return resultado


_default_repo: Optional[DashboardsRepository] = None
_default_repo_lock = threading.Lock()


def get_repository() -> DashboardsRepository:
    """Fornece instância singleton do repositório configurada via SGA_DASHBOARDS_DB_PATH."""
    global _default_repo
    db_path = os.getenv(
        "SGA_DASHBOARDS_DB_PATH",
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "dashboards_academicos.db"),
    )
    with _default_repo_lock:
        if _default_repo is None or _default_repo.db_path != db_path:
            _default_repo = DashboardsRepository(db_path)
        return _default_repo
