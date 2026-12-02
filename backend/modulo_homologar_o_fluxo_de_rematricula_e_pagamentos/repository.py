"""Persistência SQLite transacional para Homologação Rematrícula + Pagamentos (SGA-42)."""

from datetime import datetime, timezone
import json
import os
import secrets
import sqlite3
import threading
from typing import Any, Optional

try:
    from .audit_service import serializar_snapshot_auditoria
    from .schemas import ACOES_AUDITORIA_HOMOLOGACAO
except ImportError:
    from audit_service import serializar_snapshot_auditoria
    from schemas import ACOES_AUDITORIA_HOMOLOGACAO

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

CREATE TABLE IF NOT EXISTS ExecucaoHomologacao (
    id_execucao INTEGER PRIMARY KEY AUTOINCREMENT,
    protocolo VARCHAR(40) NOT NULL UNIQUE,
    ambiente VARCHAR(40) NOT NULL,
    ciclo_referencia VARCHAR(20) NOT NULL,
    status_execucao VARCHAR(20) NOT NULL,
    total_cenarios INTEGER NOT NULL,
    cenarios_aprovados INTEGER NOT NULL,
    cenarios_reprovados INTEGER NOT NULL,
    cenarios_json TEXT NOT NULL,
    decisao_parecer VARCHAR(20) NOT NULL DEFAULT 'PENDENTE',
    parecer_observacao VARCHAR(500) NULL,
    parecer_usuario_id INTEGER NULL,
    parecer_em DATETIME NULL,
    executado_por_usuario_id INTEGER NOT NULL,
    executado_em DATETIME NOT NULL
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


class HomologacaoRepository:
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

    def registrar_execucao_transacional(
        self,
        ambiente: str,
        ciclo_referencia: str,
        status_execucao: str,
        cenarios: list[dict[str, Any]],
        usuario_id: int,
        ip_origem: str,
    ) -> dict[str, Any]:
        agora = _agora_iso()
        ano = datetime.now(timezone.utc).year
        protocolo = f"HOM-{ano}-{secrets.token_hex(4).upper()}"
        aprovados = sum(1 for c in cenarios if c["aprovado"])
        reprovados = len(cenarios) - aprovados

        with self._lock:
            conn = self._conectar()
            try:
                conn.execute("BEGIN IMMEDIATE")
                cur = conn.execute(
                    """
                    INSERT INTO ExecucaoHomologacao (
                        protocolo, ambiente, ciclo_referencia, status_execucao,
                        total_cenarios, cenarios_aprovados, cenarios_reprovados,
                        cenarios_json, decisao_parecer, executado_por_usuario_id, executado_em
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'PENDENTE', ?, ?)
                    """,
                    (
                        protocolo,
                        ambiente,
                        ciclo_referencia,
                        status_execucao,
                        len(cenarios),
                        aprovados,
                        reprovados,
                        json.dumps(cenarios, ensure_ascii=False),
                        usuario_id,
                        agora,
                    ),
                )
                id_exec = int(cur.lastrowid)
                criado = dict(conn.execute("SELECT * FROM ExecucaoHomologacao WHERE id_execucao = ?", (id_exec,)).fetchone())
                criado["cenarios"] = json.loads(criado["cenarios_json"])
                conn.execute(
                    "INSERT INTO LogAuditoriaSistema (usuario_id, entidade_afetada, id_registro_afetado, acao, dados_anteriores, dados_novos, ip_origem, data_hora) VALUES (?, 'ExecucaoHomologacao', ?, 'HOMOLOGACAO_EXECUTADA', NULL, ?, ?, ?)",
                    (usuario_id, protocolo, serializar_snapshot_auditoria({"protocolo": protocolo, "status_execucao": status_execucao, "aprovados": aprovados, "reprovados": reprovados}), ip_origem, agora),
                )
                conn.execute("COMMIT")
                return criado
            except Exception:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
            finally:
                conn.close()

    def listar_execucoes(self) -> list[dict[str, Any]]:
        conn = self._conectar()
        try:
            rows = conn.execute("SELECT * FROM ExecucaoHomologacao ORDER BY id_execucao DESC").fetchall()
            res: list[dict[str, Any]] = []
            for r in rows:
                item = dict(r)
                item["cenarios"] = json.loads(item["cenarios_json"])
                res.append(item)
            return res
        finally:
            conn.close()

    def buscar_execucao_por_protocolo(self, protocolo: str) -> Optional[dict[str, Any]]:
        conn = self._conectar()
        try:
            row = conn.execute("SELECT * FROM ExecucaoHomologacao WHERE protocolo = ?", (protocolo.strip(),)).fetchone()
            if row is None:
                return None
            item = dict(row)
            item["cenarios"] = json.loads(item["cenarios_json"])
            return item
        finally:
            conn.close()

    def registrar_parecer_transacional(
        self, protocolo: str, decisao: str, observacao: str, usuario_id: int, ip_origem: str
    ) -> dict[str, Any]:
        agora = _agora_iso()
        with self._lock:
            conn = self._conectar()
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    """
                    UPDATE ExecucaoHomologacao
                    SET decisao_parecer = ?, parecer_observacao = ?, parecer_usuario_id = ?, parecer_em = ?
                    WHERE protocolo = ?
                    """,
                    (decisao, observacao, usuario_id, agora, protocolo),
                )
                atualizado = dict(conn.execute("SELECT * FROM ExecucaoHomologacao WHERE protocolo = ?", (protocolo,)).fetchone())
                atualizado["cenarios"] = json.loads(atualizado["cenarios_json"])
                conn.execute(
                    "INSERT INTO LogAuditoriaSistema (usuario_id, entidade_afetada, id_registro_afetado, acao, dados_anteriores, dados_novos, ip_origem, data_hora) VALUES (?, 'ExecucaoHomologacao', ?, 'PARECER_HOMOLOGACAO_REGISTRADO', ?, ?, ?, ?)",
                    (usuario_id, protocolo, serializar_snapshot_auditoria({"decisao_parecer": "PENDENTE"}), serializar_snapshot_auditoria({"decisao_parecer": decisao, "observacao": observacao}), ip_origem, agora),
                )
                conn.execute("COMMIT")
                return atualizado
            except Exception:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
            finally:
                conn.close()

    def listar_auditoria(self, limite: int = 100) -> list[dict[str, Any]]:
        conn = self._conectar()
        try:
            placeholders = ",".join("?" for _ in ACOES_AUDITORIA_HOMOLOGACAO)
            rows = conn.execute(
                f"SELECT * FROM LogAuditoriaSistema WHERE acao IN ({placeholders}) ORDER BY id_auditoria DESC LIMIT ?",
                (*ACOES_AUDITORIA_HOMOLOGACAO, int(limite)),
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


_DEFAULT_REPO: Optional[HomologacaoRepository] = None


def get_repository() -> HomologacaoRepository:
    global _DEFAULT_REPO
    if _DEFAULT_REPO is None:
        db_path = os.getenv("SGA_HOMOLOGACAO_DB_PATH", os.path.join(os.path.dirname(__file__), "homologacao.db"))
        _DEFAULT_REPO = HomologacaoRepository(db_path)
    return _DEFAULT_REPO
