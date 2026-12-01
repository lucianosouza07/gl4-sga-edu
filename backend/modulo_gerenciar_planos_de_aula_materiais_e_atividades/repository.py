"""Persistência relacional SQLite transacional para Planos de Ensino e Materiais (SGA-34)."""

from datetime import datetime, timezone
import json
import os
import sqlite3
import threading
from typing import Any, Optional

try:
    from .audit_service import serializar_snapshot_auditoria
    from .schemas import ACOES_AUDITORIA_PLANOS
except ImportError:
    from audit_service import serializar_snapshot_auditoria
    from schemas import ACOES_AUDITORIA_PLANOS

PERFIS_INICIAIS: tuple[tuple[int, str, str], ...] = (
    (1, "Aluno", "Acesso ao portal discente"),
    (2, "Professor", "Acesso ao portal docente"),
    (3, "Secretaria", "Gestão acadêmica"),
    (4, "Financeiro", "Gestão financeira"),
    (5, "Admin", "Governança de TI"),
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
    CONSTRAINT fk_Usuario_Perfil FOREIGN KEY (perfil_RBAC) REFERENCES Perfil (id_perfil)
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
    CONSTRAINT fk_Professor_Usuario1 FOREIGN KEY (Usuario_id_usuario) REFERENCES Usuario (id_usuario)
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
    ativo BOOLEAN NOT NULL DEFAULT 1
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
    ira DECIMAL(4,2) NOT NULL DEFAULT 0.00
);

CREATE TABLE IF NOT EXISTS MatrizCurricular (
    id_matriz INTEGER PRIMARY KEY AUTOINCREMENT,
    curso_id INTEGER NOT NULL,
    codigo_matriz VARCHAR(30) NOT NULL UNIQUE,
    ano_vigencia INTEGER NOT NULL,
    semestre_vigencia INTEGER NOT NULL,
    carga_horaria_minima INTEGER NOT NULL,
    ativa BOOLEAN NOT NULL DEFAULT 1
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
    ementa TEXT NULL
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
    status_turma VARCHAR(25) NOT NULL DEFAULT 'ABERTA'
);

CREATE TABLE IF NOT EXISTS MatriculaTurma (
    id_matricula_turma INTEGER PRIMARY KEY AUTOINCREMENT,
    aluno_matricula INTEGER NOT NULL,
    turma_id INTEGER NOT NULL,
    data_matricula DATETIME NOT NULL,
    media_final DECIMAL(4,2) NULL,
    percentual_frequencia DECIMAL(5,2) NOT NULL DEFAULT 100.00,
    situacao VARCHAR(30) NOT NULL DEFAULT 'CURSANDO',
    UNIQUE (aluno_matricula, turma_id)
);

CREATE TABLE IF NOT EXISTS PlanoEnsino (
    id_plano INTEGER PRIMARY KEY AUTOINCREMENT,
    turma_id INTEGER NOT NULL UNIQUE,
    objetivos TEXT NOT NULL,
    metodologia TEXT NOT NULL,
    criterios_avaliacao TEXT NOT NULL,
    bibliografia TEXT NOT NULL,
    status_aprovacao VARCHAR(25) NOT NULL DEFAULT 'PUBLICADO',
    atualizado_em DATETIME NOT NULL,
    CONSTRAINT fk_PlanoEnsino_Turma FOREIGN KEY (turma_id) REFERENCES Turma (id_turma) ON DELETE CASCADE ON UPDATE CASCADE
);

CREATE TABLE IF NOT EXISTS MaterialAula (
    id_material INTEGER PRIMARY KEY AUTOINCREMENT,
    turma_id INTEGER NOT NULL,
    titulo VARCHAR(120) NOT NULL,
    descricao VARCHAR(255) NULL,
    url_recurso VARCHAR(255) NOT NULL,
    data_publicacao DATETIME NOT NULL,
    CONSTRAINT fk_MaterialAula_Turma FOREIGN KEY (turma_id) REFERENCES Turma (id_turma) ON DELETE CASCADE ON UPDATE CASCADE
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
    data_hora DATETIME NOT NULL
);
"""


def _agora_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class PlanosMateriaisRepository:
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self._lock = threading.RLock()
        self.inicializar_banco()

    def _conectar(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30.0, isolation_level=None, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def inicializar_banco(self) -> None:
        with self._lock:
            conn = self._conectar()
            try:
                conn.executescript(SCHEMA_SQL)
                conn.execute("BEGIN IMMEDIATE")
                for pid, nome, desc in PERFIS_INICIAIS:
                    conn.execute("INSERT OR IGNORE INTO Perfil (id_perfil, nome_perfil, descricao) VALUES (?, ?, ?)", (pid, nome, desc))
                conn.execute("COMMIT")
            except Exception:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
            finally:
                conn.close()

    def buscar_usuario_por_id(self, usuario_id: int) -> Optional[dict[str, Any]]:
        conn = self._conectar()
        try:
            row = conn.execute(
                "SELECT u.id_usuario, u.login, u.perfil_RBAC, u.statusCONTA, p.nome_perfil FROM Usuario u JOIN Perfil p ON p.id_perfil = u.perfil_RBAC WHERE u.id_usuario = ?",
                (usuario_id,),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def buscar_professor_por_usuario_id(self, usuario_id: int) -> Optional[dict[str, Any]]:
        conn = self._conectar()
        try:
            row = conn.execute("SELECT id, nome FROM Professor WHERE Usuario_id_usuario = ?", (usuario_id,)).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def buscar_aluno_por_usuario_id(self, usuario_id: int) -> Optional[dict[str, Any]]:
        conn = self._conectar()
        try:
            row = conn.execute("SELECT matricula, nome FROM Aluno WHERE Usuario_id_usuario = ?", (usuario_id,)).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def aluno_matriculado_na_turma(self, aluno_matricula: int, turma_id: int) -> bool:
        conn = self._conectar()
        try:
            row = conn.execute(
                "SELECT 1 FROM MatriculaTurma WHERE aluno_matricula = ? AND turma_id = ? AND UPPER(situacao) IN ('CURSANDO', 'APROVADO')",
                (aluno_matricula, turma_id),
            ).fetchone()
            return row is not None
        finally:
            conn.close()

    def buscar_turma_por_id(self, turma_id: int) -> Optional[dict[str, Any]]:
        conn = self._conectar()
        try:
            row = conn.execute("SELECT id_turma, codigo_turma, professor_id, status_turma FROM Turma WHERE id_turma = ?", (turma_id,)).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def buscar_plano_por_turma(self, turma_id: int) -> Optional[dict[str, Any]]:
        conn = self._conectar()
        try:
            row = conn.execute("SELECT * FROM PlanoEnsino WHERE turma_id = ?", (turma_id,)).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def salvar_plano_transacional(
        self, turma_id: int, dados: dict[str, Any], usuario_id: int, ip_origem: str
    ) -> dict[str, Any]:
        agora = _agora_iso()
        with self._lock:
            conn = self._conectar()
            try:
                conn.execute("BEGIN IMMEDIATE")
                existente = conn.execute("SELECT * FROM PlanoEnsino WHERE turma_id = ?", (turma_id,)).fetchone()
                anterior = dict(existente) if existente else None
                if existente is not None:
                    conn.execute(
                        "UPDATE PlanoEnsino SET objetivos = ?, metodologia = ?, criterios_avaliacao = ?, bibliografia = ?, status_aprovacao = ?, atualizado_em = ? WHERE turma_id = ?",
                        (dados["objetivos"], dados["metodologia"], dados["criterios_avaliacao"], dados["bibliografia"], dados["status_aprovacao"], agora, turma_id),
                    )
                    id_plano = int(existente["id_plano"])
                else:
                    cur = conn.execute(
                        "INSERT INTO PlanoEnsino (turma_id, objetivos, metodologia, criterios_avaliacao, bibliografia, status_aprovacao, atualizado_em) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (turma_id, dados["objetivos"], dados["metodologia"], dados["criterios_avaliacao"], dados["bibliografia"], dados["status_aprovacao"], agora),
                    )
                    id_plano = int(cur.lastrowid)

                salvo = dict(conn.execute("SELECT * FROM PlanoEnsino WHERE id_plano = ?", (id_plano,)).fetchone())
                conn.execute(
                    "INSERT INTO LogAuditoriaSistema (usuario_id, entidade_afetada, id_registro_afetado, acao, dados_anteriores, dados_novos, ip_origem, data_hora) VALUES (?, 'PlanoEnsino', ?, 'PLANO_ENSINO_SALVO', ?, ?, ?, ?)",
                    (usuario_id, str(turma_id), serializar_snapshot_auditoria(anterior), serializar_snapshot_auditoria(salvo), ip_origem, agora),
                )
                conn.execute("COMMIT")
                return salvo
            except Exception:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
            finally:
                conn.close()

    def listar_materiais_turma(self, turma_id: int) -> list[dict[str, Any]]:
        conn = self._conectar()
        try:
            rows = conn.execute("SELECT * FROM MaterialAula WHERE turma_id = ? ORDER BY data_publicacao DESC, id_material DESC", (turma_id,)).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def buscar_material_por_id(self, turma_id: int, material_id: int) -> Optional[dict[str, Any]]:
        conn = self._conectar()
        try:
            row = conn.execute("SELECT * FROM MaterialAula WHERE id_material = ? AND turma_id = ?", (material_id, turma_id)).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def publicar_material_transacional(
        self, turma_id: int, dados: dict[str, Any], usuario_id: int, ip_origem: str
    ) -> dict[str, Any]:
        agora = _agora_iso()
        with self._lock:
            conn = self._conectar()
            try:
                conn.execute("BEGIN IMMEDIATE")
                cur = conn.execute(
                    "INSERT INTO MaterialAula (turma_id, titulo, descricao, url_recurso, data_publicacao) VALUES (?, ?, ?, ?, ?)",
                    (turma_id, dados["titulo"], dados["descricao"], dados["url_recurso"], agora),
                )
                id_material = int(cur.lastrowid)
                criado = dict(conn.execute("SELECT * FROM MaterialAula WHERE id_material = ?", (id_material,)).fetchone())
                conn.execute(
                    "INSERT INTO LogAuditoriaSistema (usuario_id, entidade_afetada, id_registro_afetado, acao, dados_anteriores, dados_novos, ip_origem, data_hora) VALUES (?, 'MaterialAula', ?, 'MATERIAL_PUBLICADO', NULL, ?, ?, ?)",
                    (usuario_id, str(id_material), serializar_snapshot_auditoria(criado), ip_origem, agora),
                )
                conn.execute("COMMIT")
                return criado
            except Exception:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
            finally:
                conn.close()

    def atualizar_material_transacional(
        self, turma_id: int, material_id: int, dados: dict[str, Any], usuario_id: int, ip_origem: str
    ) -> Optional[dict[str, Any]]:
        agora = _agora_iso()
        with self._lock:
            conn = self._conectar()
            try:
                conn.execute("BEGIN IMMEDIATE")
                existente = conn.execute("SELECT * FROM MaterialAula WHERE id_material = ? AND turma_id = ?", (material_id, turma_id)).fetchone()
                if existente is None:
                    conn.execute("ROLLBACK")
                    return None
                anterior = dict(existente)
                conn.execute(
                    "UPDATE MaterialAula SET titulo = ?, descricao = ?, url_recurso = ? WHERE id_material = ?",
                    (dados["titulo"], dados["descricao"], dados["url_recurso"], material_id),
                )
                atualizado = dict(conn.execute("SELECT * FROM MaterialAula WHERE id_material = ?", (material_id,)).fetchone())
                conn.execute(
                    "INSERT INTO LogAuditoriaSistema (usuario_id, entidade_afetada, id_registro_afetado, acao, dados_anteriores, dados_novos, ip_origem, data_hora) VALUES (?, 'MaterialAula', ?, 'MATERIAL_ATUALIZADO', ?, ?, ?, ?)",
                    (usuario_id, str(material_id), serializar_snapshot_auditoria(anterior), serializar_snapshot_auditoria(atualizado), ip_origem, agora),
                )
                conn.execute("COMMIT")
                return atualizado
            except Exception:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
            finally:
                conn.close()

    def remover_material_transacional(
        self, turma_id: int, material_id: int, usuario_id: int, ip_origem: str
    ) -> bool:
        agora = _agora_iso()
        with self._lock:
            conn = self._conectar()
            try:
                conn.execute("BEGIN IMMEDIATE")
                existente = conn.execute("SELECT * FROM MaterialAula WHERE id_material = ? AND turma_id = ?", (material_id, turma_id)).fetchone()
                if existente is None:
                    conn.execute("ROLLBACK")
                    return False
                anterior = dict(existente)
                conn.execute("DELETE FROM MaterialAula WHERE id_material = ?", (material_id,))
                conn.execute(
                    "INSERT INTO LogAuditoriaSistema (usuario_id, entidade_afetada, id_registro_afetado, acao, dados_anteriores, dados_novos, ip_origem, data_hora) VALUES (?, 'MaterialAula', ?, 'MATERIAL_REMOVIDO', ?, NULL, ?, ?)",
                    (usuario_id, str(material_id), serializar_snapshot_auditoria(anterior), ip_origem, agora),
                )
                conn.execute("COMMIT")
                return True
            except Exception:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
            finally:
                conn.close()

    def listar_auditoria(self, limite: int = 100) -> list[dict[str, Any]]:
        conn = self._conectar()
        try:
            placeholders = ",".join("?" for _ in ACOES_AUDITORIA_PLANOS)
            rows = conn.execute(
                f"SELECT * FROM LogAuditoriaSistema WHERE acao IN ({placeholders}) ORDER BY id_auditoria DESC LIMIT ?",
                (*ACOES_AUDITORIA_PLANOS, int(limite)),
            ).fetchall()
            eventos: list[dict[str, Any]] = []
            for r in rows:
                item = dict(r)
                item["dados_anteriores"] = json.loads(item["dados_anteriores"]) if item["dados_anteriores"] else None
                item["dados_novos"] = json.loads(item["dados_novos"]) if item["dados_novos"] else None
                eventos.append(item)
            return eventos
        finally:
            conn.close()


_DEFAULT_REPO: Optional[PlanosMateriaisRepository] = None


def get_repository() -> PlanosMateriaisRepository:
    global _DEFAULT_REPO
    if _DEFAULT_REPO is None:
        db_path = os.getenv("SGA_PLANOS_DB_PATH", os.path.join(os.path.dirname(__file__), "planos_materiais.db"))
        _DEFAULT_REPO = PlanosMateriaisRepository(db_path)
    return _DEFAULT_REPO
