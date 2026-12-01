"""Persistência relacional SQLite transacional para Diário de Classe Digital (SGA-32)."""

from datetime import datetime, timezone
import json
import os
import sqlite3
import threading
from typing import Any, Optional

try:
    from .audit_service import serializar_snapshot_auditoria
    from .schemas import (
        ACOES_AUDITORIA_DIARIO,
        FREQUENCIA_MINIMA_PERCENTUAL,
        MEDIA_MINIMA_APROVACAO,
    )
except ImportError:
    from audit_service import serializar_snapshot_auditoria
    from schemas import (
        ACOES_AUDITORIA_DIARIO,
        FREQUENCIA_MINIMA_PERCENTUAL,
        MEDIA_MINIMA_APROVACAO,
    )

PERFIS_INICIAIS: tuple[tuple[int, str, str], ...] = (
    (1, "Aluno", "Acesso ao portal discente, matrícula online, consulta de notas, frequência, requerimentos e financeiro"),
    (2, "Professor", "Acesso ao portal docente, lançamento de notas, frequência, plano de ensino, materiais e comunicados"),
    (3, "Secretaria", "Gestão acadêmica, matrizes curriculares, turmas, salas, movimentação discente e acervo digital MEC"),
    (4, "Financeiro", "Gestão de contratos educacionais, emissão de boletos/Pix, bolsas, descontos e conciliação bancária"),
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
        FOREIGN KEY (perfil_RBAC) REFERENCES Perfil (id_perfil)
        ON DELETE RESTRICT ON UPDATE CASCADE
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
        FOREIGN KEY (Usuario_id_usuario) REFERENCES Usuario (id_usuario)
        ON DELETE SET NULL ON UPDATE CASCADE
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
        FOREIGN KEY (departamento_id) REFERENCES Departamento (id_departamento)
        ON DELETE RESTRICT ON UPDATE CASCADE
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
        FOREIGN KEY (Usuario_id_usuario) REFERENCES Usuario (id_usuario)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_Aluno_Curso
        FOREIGN KEY (curso_id) REFERENCES Curso (id_curso)
        ON DELETE SET NULL ON UPDATE CASCADE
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
        FOREIGN KEY (curso_id) REFERENCES Curso (id_curso)
        ON DELETE RESTRICT ON UPDATE CASCADE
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
        FOREIGN KEY (matriz_id) REFERENCES MatrizCurricular (id_matriz)
        ON DELETE RESTRICT ON UPDATE CASCADE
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

CREATE TABLE IF NOT EXISTS Sala (
    id_sala INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo_sala VARCHAR(30) NOT NULL UNIQUE,
    bloco VARCHAR(40) NOT NULL,
    capacidade INTEGER NOT NULL,
    tipo_sala VARCHAR(30) NOT NULL DEFAULT 'SALA_AULA',
    ativa BOOLEAN NOT NULL DEFAULT 1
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
        FOREIGN KEY (disciplina_id) REFERENCES Disciplina (id_disciplina)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_Turma_PeriodoLetivo
        FOREIGN KEY (periodo_letivo_id) REFERENCES PeriodoLetivo (id_periodo)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_Turma_Professor
        FOREIGN KEY (professor_id) REFERENCES Professor (id)
        ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT fk_Turma_Sala
        FOREIGN KEY (sala_id) REFERENCES Sala (id_sala)
        ON DELETE SET NULL ON UPDATE CASCADE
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
        FOREIGN KEY (aluno_matricula) REFERENCES Aluno (matricula)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_MatriculaTurma_Turma
        FOREIGN KEY (turma_id) REFERENCES Turma (id_turma)
        ON DELETE RESTRICT ON UPDATE CASCADE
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
        FOREIGN KEY (matricula_turma_id) REFERENCES MatriculaTurma (id_matricula_turma)
        ON DELETE CASCADE ON UPDATE CASCADE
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
        FOREIGN KEY (matricula_turma_id) REFERENCES MatriculaTurma (id_matricula_turma)
        ON DELETE CASCADE ON UPDATE CASCADE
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
        FOREIGN KEY (usuario_id) REFERENCES Usuario (id_usuario)
        ON DELETE SET NULL ON UPDATE CASCADE
);
"""


def _agora_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class ErroNegocioDiario(Exception):
    """Exceção de negócio capturada na camada de serviço."""

    def __init__(self, status_code: int, detail: Any) -> None:
        super().__init__(str(detail))
        self.status_code = status_code
        self.detail = detail


class DiarioClasseRepository:
    """Repositório SQLite transacional para diário de classe digital (SGA-32)."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self._lock = threading.RLock()
        self.inicializar_banco()

    def _conectar(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            self.db_path,
            timeout=30.0,
            isolation_level=None,
            check_same_thread=False,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def inicializar_banco(self) -> None:
        with self._lock:
            conn = self._conectar()
            try:
                conn.executescript(SCHEMA_SQL)
                conn.execute("BEGIN IMMEDIATE")
                for id_perfil, nome_perfil, descricao in PERFIS_INICIAIS:
                    conn.execute(
                        "INSERT OR IGNORE INTO Perfil (id_perfil, nome_perfil, descricao) VALUES (?, ?, ?)",
                        (id_perfil, nome_perfil, descricao),
                    )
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
                """
                SELECT u.id_usuario, u.login, u.perfil_RBAC, u.statusCONTA, p.nome_perfil
                FROM Usuario u
                JOIN Perfil p ON p.id_perfil = u.perfil_RBAC
                WHERE u.id_usuario = ?
                """,
                (usuario_id,),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def buscar_professor_por_usuario_id(self, usuario_id: int) -> Optional[dict[str, Any]]:
        conn = self._conectar()
        try:
            row = conn.execute(
                "SELECT id, nome, departamento, titulacao, Usuario_id_usuario FROM Professor WHERE Usuario_id_usuario = ?",
                (usuario_id,),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def listar_turmas(
        self,
        professor_id: Optional[int] = None,
        periodo_letivo_id: Optional[int] = None,
    ) -> list[dict[str, Any]]:
        conn = self._conectar()
        try:
            clauses: list[str] = []
            params: list[Any] = []
            if professor_id is not None:
                clauses.append("t.professor_id = ?")
                params.append(professor_id)
            if periodo_letivo_id is not None:
                clauses.append("t.periodo_letivo_id = ?")
                params.append(periodo_letivo_id)
            where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
            rows = conn.execute(
                f"""
                SELECT t.id_turma, t.codigo_turma, t.periodo_letivo_id, t.professor_id,
                       t.turno, t.status_turma,
                       d.codigo AS disciplina_codigo, d.nome AS disciplina_nome,
                       pl.codigo AS periodo_codigo,
                       p.nome AS professor_nome,
                       s.codigo_sala AS sala_codigo,
                       (
                           SELECT COUNT(*)
                           FROM MatriculaTurma mt
                           WHERE mt.turma_id = t.id_turma AND UPPER(mt.situacao) <> 'CANCELADA'
                       ) AS total_alunos_ativos
                FROM Turma t
                JOIN Disciplina d ON d.id_disciplina = t.disciplina_id
                JOIN PeriodoLetivo pl ON pl.id_periodo = t.periodo_letivo_id
                LEFT JOIN Professor p ON p.id = t.professor_id
                LEFT JOIN Sala s ON s.id_sala = t.sala_id
                {where_sql}
                ORDER BY t.periodo_letivo_id DESC, t.codigo_turma ASC
                """,
                tuple(params),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def buscar_turma_por_id(self, turma_id: int) -> Optional[dict[str, Any]]:
        conn = self._conectar()
        try:
            row = conn.execute(
                """
                SELECT t.id_turma, t.codigo_turma, t.periodo_letivo_id, t.professor_id,
                       t.turno, t.status_turma,
                       d.codigo AS disciplina_codigo, d.nome AS disciplina_nome,
                       pl.codigo AS periodo_codigo,
                       p.nome AS professor_nome,
                       s.codigo_sala AS sala_codigo,
                       (
                           SELECT COUNT(*)
                           FROM MatriculaTurma mt
                           WHERE mt.turma_id = t.id_turma AND UPPER(mt.situacao) <> 'CANCELADA'
                       ) AS total_alunos_ativos
                FROM Turma t
                JOIN Disciplina d ON d.id_disciplina = t.disciplina_id
                JOIN PeriodoLetivo pl ON pl.id_periodo = t.periodo_letivo_id
                LEFT JOIN Professor p ON p.id = t.professor_id
                LEFT JOIN Sala s ON s.id_sala = t.sala_id
                WHERE t.id_turma = ?
                """,
                (turma_id,),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def listar_alunos_diario(self, turma_id: int) -> list[dict[str, Any]]:
        conn = self._conectar()
        try:
            mats = conn.execute(
                """
                SELECT mt.id_matricula_turma, mt.aluno_matricula, mt.media_final,
                       mt.percentual_frequencia, mt.situacao,
                       a.nome AS aluno_nome
                FROM MatriculaTurma mt
                JOIN Aluno a ON a.matricula = mt.aluno_matricula
                WHERE mt.turma_id = ? AND UPPER(mt.situacao) <> 'CANCELADA'
                ORDER BY a.nome ASC, mt.aluno_matricula ASC
                """,
                (turma_id,),
            ).fetchall()
            alunos = [dict(m) for m in mats]
            for aluno in alunos:
                mid = int(aluno["id_matricula_turma"])
                avs = conn.execute(
                    """
                    SELECT id_avaliacao, etapa, nota, peso, data_lancamento, observacao
                    FROM AvaliacaoNota
                    WHERE matricula_turma_id = ?
                    ORDER BY id_avaliacao ASC
                    """,
                    (mid,),
                ).fetchall()
                freqs = conn.execute(
                    """
                    SELECT id_frequencia, data_aula, presente, quantidade_aulas, justificativa
                    FROM RegistroFrequencia
                    WHERE matricula_turma_id = ?
                    ORDER BY data_aula ASC
                    """,
                    (mid,),
                ).fetchall()
                aluno["avaliacoes"] = [dict(a) for a in avs]
                aluno["frequencias"] = [
                    {**dict(f), "presente": bool(f["presente"])} for f in freqs
                ]
            return alunos
        finally:
            conn.close()

    def _recalcular_media_na_conexao(
        self, conn: sqlite3.Connection, matricula_turma_id: int
    ) -> float:
        rows = conn.execute(
            "SELECT nota, peso FROM AvaliacaoNota WHERE matricula_turma_id = ?",
            (matricula_turma_id,),
        ).fetchall()
        if not rows:
            media = 0.0
        else:
            soma_pond = sum(float(r["nota"]) * float(r["peso"]) for r in rows)
            soma_pesos = sum(float(r["peso"]) for r in rows)
            media = round(soma_pond / soma_pesos, 2) if soma_pesos > 0 else 0.0
        conn.execute(
            "UPDATE MatriculaTurma SET media_final = ? WHERE id_matricula_turma = ?",
            (media, matricula_turma_id),
        )
        return media

    def _recalcular_frequencia_na_conexao(
        self, conn: sqlite3.Connection, matricula_turma_id: int
    ) -> tuple[float, int, int]:
        rows = conn.execute(
            "SELECT presente, quantidade_aulas FROM RegistroFrequencia WHERE matricula_turma_id = ?",
            (matricula_turma_id,),
        ).fetchall()
        total_aulas = sum(int(r["quantidade_aulas"]) for r in rows)
        if total_aulas == 0:
            pct = 100.0
            total_faltas = 0
        else:
            aulas_presentes = sum(
                int(r["quantidade_aulas"]) for r in rows if bool(r["presente"])
            )
            total_faltas = total_aulas - aulas_presentes
            pct = round((aulas_presentes / total_aulas) * 100.0, 2)
        conn.execute(
            "UPDATE MatriculaTurma SET percentual_frequencia = ? WHERE id_matricula_turma = ?",
            (pct, matricula_turma_id),
        )
        return pct, total_aulas, total_faltas

    def lancar_notas_transacional(
        self,
        turma_id: int,
        lancamentos: list[dict[str, Any]],
        usuario_id: int,
        ip_origem: str,
    ) -> list[dict[str, Any]]:
        agora = _agora_iso()
        with self._lock:
            conn = self._conectar()
            try:
                conn.execute("BEGIN IMMEDIATE")
                turma = conn.execute(
                    "SELECT id_turma, codigo_turma, status_turma FROM Turma WHERE id_turma = ?",
                    (turma_id,),
                ).fetchone()
                if turma is None:
                    raise ErroNegocioDiario(404, f"Turma {turma_id} não encontrada.")
                if str(turma["status_turma"]).upper() != "ABERTA":
                    raise ErroNegocioDiario(
                        409,
                        f"O diário da turma {turma['codigo_turma']} está '{turma['status_turma']}' e não aceita lançamentos.",
                    )

                resultados: list[dict[str, Any]] = []
                for item in lancamentos:
                    mat = conn.execute(
                        """
                        SELECT id_matricula_turma, situacao
                        FROM MatriculaTurma
                        WHERE turma_id = ? AND aluno_matricula = ?
                        """,
                        (turma_id, item["aluno_matricula"]),
                    ).fetchone()
                    if mat is None:
                        raise ErroNegocioDiario(
                            404,
                            f"Estudante {item['aluno_matricula']} não está matriculado na turma {turma_id}.",
                        )
                    if str(mat["situacao"]).upper() != "CURSANDO":
                        raise ErroNegocioDiario(
                            422,
                            f"Matrícula do estudante {item['aluno_matricula']} está em situação '{mat['situacao']}'.",
                        )

                    mid = int(mat["id_matricula_turma"])
                    existente = conn.execute(
                        "SELECT id_avaliacao FROM AvaliacaoNota WHERE matricula_turma_id = ? AND etapa = ?",
                        (mid, item["etapa"]),
                    ).fetchone()
                    if existente is not None:
                        conn.execute(
                            """
                            UPDATE AvaliacaoNota
                            SET nota = ?, peso = ?, data_lancamento = ?, observacao = ?
                            WHERE id_avaliacao = ?
                            """,
                            (
                                item["nota"],
                                item["peso"],
                                agora,
                                item["observacao"],
                                int(existente["id_avaliacao"]),
                            ),
                        )
                    else:
                        conn.execute(
                            """
                            INSERT INTO AvaliacaoNota (
                                matricula_turma_id, etapa, nota, peso, data_lancamento, observacao
                            ) VALUES (?, ?, ?, ?, ?, ?)
                            """,
                            (
                                mid,
                                item["etapa"],
                                item["nota"],
                                item["peso"],
                                agora,
                                item["observacao"],
                            ),
                        )

                    media_atualizada = self._recalcular_media_na_conexao(conn, mid)
                    resultados.append(
                        {
                            "aluno_matricula": item["aluno_matricula"],
                            "etapa": item["etapa"],
                            "nota": round(float(item["nota"]), 2),
                            "peso": round(float(item["peso"]), 2),
                            "media_atualizada": media_atualizada,
                        }
                    )

                conn.execute(
                    """
                    INSERT INTO LogAuditoriaSistema (
                        usuario_id, entidade_afetada, id_registro_afetado, acao,
                        dados_anteriores, dados_novos, ip_origem, data_hora
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        usuario_id,
                        "AvaliacaoNota",
                        str(turma_id),
                        "NOTA_LANCADA",
                        None,
                        serializar_snapshot_auditoria(
                            {"turma_id": turma_id, "resultados": resultados}
                        ),
                        ip_origem,
                        agora,
                    ),
                )
                conn.execute("COMMIT")
                return resultados
            except Exception:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
            finally:
                conn.close()

    def registrar_frequencia_transacional(
        self,
        turma_id: int,
        data_aula: str,
        quantidade_aulas: int,
        chamadas: list[dict[str, Any]],
        usuario_id: int,
        ip_origem: str,
    ) -> list[dict[str, Any]]:
        agora = _agora_iso()
        with self._lock:
            conn = self._conectar()
            try:
                conn.execute("BEGIN IMMEDIATE")
                turma = conn.execute(
                    "SELECT id_turma, codigo_turma, status_turma FROM Turma WHERE id_turma = ?",
                    (turma_id,),
                ).fetchone()
                if turma is None:
                    raise ErroNegocioDiario(404, f"Turma {turma_id} não encontrada.")
                if str(turma["status_turma"]).upper() != "ABERTA":
                    raise ErroNegocioDiario(
                        409,
                        f"O diário da turma {turma['codigo_turma']} está '{turma['status_turma']}' e não aceita chamadas.",
                    )

                resultados: list[dict[str, Any]] = []
                for item in chamadas:
                    mat = conn.execute(
                        """
                        SELECT id_matricula_turma, situacao
                        FROM MatriculaTurma
                        WHERE turma_id = ? AND aluno_matricula = ?
                        """,
                        (turma_id, item["aluno_matricula"]),
                    ).fetchone()
                    if mat is None:
                        raise ErroNegocioDiario(
                            404,
                            f"Estudante {item['aluno_matricula']} não está matriculado na turma {turma_id}.",
                        )
                    if str(mat["situacao"]).upper() != "CURSANDO":
                        raise ErroNegocioDiario(
                            422,
                            f"Matrícula do estudante {item['aluno_matricula']} está em situação '{mat['situacao']}'.",
                        )

                    mid = int(mat["id_matricula_turma"])
                    existente = conn.execute(
                        "SELECT id_frequencia FROM RegistroFrequencia WHERE matricula_turma_id = ? AND data_aula = ?",
                        (mid, data_aula),
                    ).fetchone()
                    if existente is not None:
                        conn.execute(
                            """
                            UPDATE RegistroFrequencia
                            SET presente = ?, quantidade_aulas = ?, justificativa = ?
                            WHERE id_frequencia = ?
                            """,
                            (
                                1 if item["presente"] else 0,
                                quantidade_aulas,
                                item["justificativa"],
                                int(existente["id_frequencia"]),
                            ),
                        )
                    else:
                        conn.execute(
                            """
                            INSERT INTO RegistroFrequencia (
                                matricula_turma_id, data_aula, presente, quantidade_aulas, justificativa
                            ) VALUES (?, ?, ?, ?, ?)
                            """,
                            (
                                mid,
                                data_aula,
                                1 if item["presente"] else 0,
                                quantidade_aulas,
                                item["justificativa"],
                            ),
                        )

                    pct, total_aulas, total_faltas = self._recalcular_frequencia_na_conexao(
                        conn, mid
                    )
                    resultados.append(
                        {
                            "aluno_matricula": item["aluno_matricula"],
                            "data_aula": data_aula,
                            "presente": bool(item["presente"]),
                            "percentual_frequencia": pct,
                            "total_aulas": total_aulas,
                            "total_faltas": total_faltas,
                        }
                    )

                conn.execute(
                    """
                    INSERT INTO LogAuditoriaSistema (
                        usuario_id, entidade_afetada, id_registro_afetado, acao,
                        dados_anteriores, dados_novos, ip_origem, data_hora
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        usuario_id,
                        "RegistroFrequencia",
                        str(turma_id),
                        "FREQUENCIA_REGISTRADA",
                        None,
                        serializar_snapshot_auditoria(
                            {"turma_id": turma_id, "data_aula": data_aula, "resultados": resultados}
                        ),
                        ip_origem,
                        agora,
                    ),
                )
                conn.execute("COMMIT")
                return resultados
            except Exception:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
            finally:
                conn.close()

    def fechar_diario_transacional(
        self, turma_id: int, usuario_id: int, ip_origem: str
    ) -> dict[str, Any]:
        agora = _agora_iso()
        with self._lock:
            conn = self._conectar()
            try:
                conn.execute("BEGIN IMMEDIATE")
                turma = conn.execute(
                    "SELECT id_turma, codigo_turma, status_turma FROM Turma WHERE id_turma = ?",
                    (turma_id,),
                ).fetchone()
                if turma is None:
                    raise ErroNegocioDiario(404, f"Turma {turma_id} não encontrada.")
                if str(turma["status_turma"]).upper() != "ABERTA":
                    raise ErroNegocioDiario(
                        409,
                        f"O diário da turma {turma['codigo_turma']} já está em situação '{turma['status_turma']}'.",
                    )

                mats = conn.execute(
                    """
                    SELECT mt.id_matricula_turma, mt.aluno_matricula, mt.media_final,
                           mt.percentual_frequencia, a.nome AS aluno_nome
                    FROM MatriculaTurma mt
                    JOIN Aluno a ON a.matricula = mt.aluno_matricula
                    WHERE mt.turma_id = ? AND UPPER(mt.situacao) = 'CURSANDO'
                    ORDER BY a.nome ASC, mt.aluno_matricula ASC
                    """,
                    (turma_id,),
                ).fetchall()

                consolidados: list[dict[str, Any]] = []
                for m in mats:
                    mid = int(m["id_matricula_turma"])
                    media = float(m["media_final"]) if m["media_final"] is not None else 0.0
                    freq = float(m["percentual_frequencia"])
                    if freq < FREQUENCIA_MINIMA_PERCENTUAL:
                        situacao_final = "REPROVADO_POR_FALTA"
                    elif media >= MEDIA_MINIMA_APROVACAO:
                        situacao_final = "APROVADO"
                    else:
                        situacao_final = "REPROVADO_POR_NOTA"

                    conn.execute(
                        "UPDATE MatriculaTurma SET media_final = ?, situacao = ? WHERE id_matricula_turma = ?",
                        (media, situacao_final, mid),
                    )
                    consolidados.append(
                        {
                            "aluno_matricula": int(m["aluno_matricula"]),
                            "aluno_nome": str(m["aluno_nome"] or ""),
                            "media_final": round(media, 2),
                            "percentual_frequencia": round(freq, 2),
                            "situacao_final": situacao_final,
                        }
                    )

                conn.execute(
                    "UPDATE Turma SET status_turma = 'ENCERRADA' WHERE id_turma = ?",
                    (turma_id,),
                )
                conn.execute(
                    """
                    INSERT INTO LogAuditoriaSistema (
                        usuario_id, entidade_afetada, id_registro_afetado, acao,
                        dados_anteriores, dados_novos, ip_origem, data_hora
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        usuario_id,
                        "Turma",
                        str(turma_id),
                        "DIARIO_FECHADO",
                        serializar_snapshot_auditoria({"status_turma": "ABERTA"}),
                        serializar_snapshot_auditoria(
                            {"status_turma": "ENCERRADA", "total_alunos": len(consolidados)}
                        ),
                        ip_origem,
                        agora,
                    ),
                )
                conn.execute("COMMIT")
                return {
                    "turma_id": turma_id,
                    "codigo_turma": str(turma["codigo_turma"]),
                    "status_turma": "ENCERRADA",
                    "total_alunos_consolidados": len(consolidados),
                    "alunos": consolidados,
                }
            except Exception:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
            finally:
                conn.close()

    def reabrir_diario_transacional(
        self, turma_id: int, justificativa: str, usuario_id: int, ip_origem: str
    ) -> dict[str, Any]:
        agora = _agora_iso()
        with self._lock:
            conn = self._conectar()
            try:
                conn.execute("BEGIN IMMEDIATE")
                turma = conn.execute(
                    "SELECT id_turma, codigo_turma, status_turma FROM Turma WHERE id_turma = ?",
                    (turma_id,),
                ).fetchone()
                if turma is None:
                    raise ErroNegocioDiario(404, f"Turma {turma_id} não encontrada.")
                status_anterior = str(turma["status_turma"])
                if status_anterior.upper() != "ENCERRADA":
                    raise ErroNegocioDiario(
                        409,
                        f"Apenas diários encerrados podem ser reabertos (atual: '{status_anterior}').",
                    )

                conn.execute(
                    "UPDATE Turma SET status_turma = 'ABERTA' WHERE id_turma = ?",
                    (turma_id,),
                )
                conn.execute(
                    """
                    UPDATE MatriculaTurma
                    SET situacao = 'CURSANDO'
                    WHERE turma_id = ? AND situacao IN ('APROVADO', 'REPROVADO_POR_NOTA', 'REPROVADO_POR_FALTA')
                    """,
                    (turma_id,),
                )
                conn.execute(
                    """
                    INSERT INTO LogAuditoriaSistema (
                        usuario_id, entidade_afetada, id_registro_afetado, acao,
                        dados_anteriores, dados_novos, ip_origem, data_hora
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        usuario_id,
                        "Turma",
                        str(turma_id),
                        "DIARIO_REABERTO",
                        serializar_snapshot_auditoria({"status_turma": status_anterior}),
                        serializar_snapshot_auditoria(
                            {"status_turma": "ABERTA", "justificativa": justificativa}
                        ),
                        ip_origem,
                        agora,
                    ),
                )
                conn.execute("COMMIT")
                return {
                    "turma_id": turma_id,
                    "codigo_turma": str(turma["codigo_turma"]),
                    "status_anterior": status_anterior,
                    "status_atual": "ABERTA",
                    "justificativa": justificativa,
                }
            except Exception:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
            finally:
                conn.close()

    def listar_auditoria(
        self,
        registro_id: Optional[str] = None,
        acao: Optional[str] = None,
        limite: int = 100,
    ) -> list[dict[str, Any]]:
        conn = self._conectar()
        try:
            placeholders = ",".join("?" for _ in ACOES_AUDITORIA_DIARIO)
            clauses = [f"acao IN ({placeholders})"]
            params: list[Any] = list(ACOES_AUDITORIA_DIARIO)
            if registro_id is not None and registro_id.strip():
                clauses.append("id_registro_afetado = ?")
                params.append(registro_id.strip())
            if acao is not None and acao.strip():
                clauses.append("acao = ?")
                params.append(acao.strip())
            params.append(int(limite))
            rows = conn.execute(
                f"""
                SELECT id_auditoria, usuario_id, entidade_afetada, id_registro_afetado,
                       acao, dados_anteriores, dados_novos, ip_origem, data_hora
                FROM LogAuditoriaSistema
                WHERE {' AND '.join(clauses)}
                ORDER BY id_auditoria DESC
                LIMIT ?
                """,
                tuple(params),
            ).fetchall()
            eventos: list[dict[str, Any]] = []
            for r in rows:
                item = dict(r)
                item["dados_anteriores"] = (
                    json.loads(item["dados_anteriores"]) if item["dados_anteriores"] else None
                )
                item["dados_novos"] = (
                    json.loads(item["dados_novos"]) if item["dados_novos"] else None
                )
                eventos.append(item)
            return eventos
        finally:
            conn.close()


_DEFAULT_REPO: Optional[DiarioClasseRepository] = None


def get_repository() -> DiarioClasseRepository:
    global _DEFAULT_REPO
    if _DEFAULT_REPO is None:
        db_path = os.getenv(
            "SGA_DIARIO_DB_PATH",
            os.path.join(os.path.dirname(__file__), "diario_classe.db"),
        )
        _DEFAULT_REPO = DiarioClasseRepository(db_path)
    return _DEFAULT_REPO
