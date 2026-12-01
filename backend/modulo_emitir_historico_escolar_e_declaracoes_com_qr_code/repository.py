"""Persistência relacional SQLite transacional para emissão de histórico e declarações (SGA-30)."""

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

CREATE TABLE IF NOT EXISTS DocumentoAcademico (
    id_documento INTEGER PRIMARY KEY AUTOINCREMENT,
    aluno_matricula INTEGER NOT NULL,
    tipo_documento VARCHAR(40) NOT NULL,
    codigo_verificacao VARCHAR(64) NOT NULL UNIQUE,
    hash_sha256 VARCHAR(64) NOT NULL,
    url_validacao_qrcode VARCHAR(255) NOT NULL,
    emitido_em DATETIME NOT NULL,
    valido BOOLEAN NOT NULL DEFAULT 1,
    CONSTRAINT fk_DocumentoAcademico_Aluno
        FOREIGN KEY (aluno_matricula)
        REFERENCES Aluno (matricula)
        ON DELETE RESTRICT
        ON UPDATE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_documento_aluno ON DocumentoAcademico (aluno_matricula);
CREATE INDEX IF NOT EXISTS idx_documento_codigo ON DocumentoAcademico (codigo_verificacao);

CREATE TABLE IF NOT EXISTS DocumentoDiscenteDetalhe (
    documento_id INTEGER PRIMARY KEY,
    escopo_referencia VARCHAR(60) NOT NULL DEFAULT 'COMPLETO',
    periodo_letivo_codigo VARCHAR(15) NULL,
    emitido_por_usuario_id INTEGER NOT NULL,
    conteudo_canonico_json TEXT NOT NULL,
    pdf_hash_sha256 VARCHAR(64) NOT NULL,
    pdf_conteudo BLOB NOT NULL,
    revogado_em DATETIME NULL,
    revogado_por_usuario_id INTEGER NULL,
    motivo_revogacao VARCHAR(500) NULL,
    CONSTRAINT fk_Detalhe_Documento
        FOREIGN KEY (documento_id)
        REFERENCES DocumentoAcademico (id_documento)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,
    CONSTRAINT fk_Detalhe_EmitidoPor
        FOREIGN KEY (emitido_por_usuario_id)
        REFERENCES Usuario (id_usuario)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,
    CONSTRAINT fk_Detalhe_RevogadoPor
        FOREIGN KEY (revogado_por_usuario_id)
        REFERENCES Usuario (id_usuario)
        ON DELETE SET NULL
        ON UPDATE CASCADE
);

CREATE TABLE IF NOT EXISTS AcervoDigitalMEC (
    id_acervo INTEGER PRIMARY KEY AUTOINCREMENT,
    documento_id INTEGER NOT NULL UNIQUE,
    portaria_referencia VARCHAR(40) NOT NULL DEFAULT 'PORTARIA_MEC_360_2022',
    formato_arquivo VARCHAR(30) NOT NULL DEFAULT 'PDF_A_ASSINADO',
    assinatura_icp_brasil VARCHAR(128) NOT NULL,
    carimbo_tempo DATETIME NOT NULL,
    prazo_guarda VARCHAR(30) NOT NULL DEFAULT 'PERMANENTE',
    status_custodia VARCHAR(25) NOT NULL DEFAULT 'INTEGRO',
    CONSTRAINT fk_AcervoDigitalMEC_Documento
        FOREIGN KEY (documento_id)
        REFERENCES DocumentoAcademico (id_documento)
        ON DELETE RESTRICT
        ON UPDATE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_acervo_documento ON AcervoDigitalMEC (documento_id);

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

CREATE INDEX IF NOT EXISTS idx_auditoria_sis_usuario ON LogAuditoriaSistema (usuario_id);
CREATE INDEX IF NOT EXISTS idx_auditoria_sis_data ON LogAuditoriaSistema (data_hora);
"""


def utc_now_iso() -> str:
    """Retorna carimbo de data e hora UTC padronizado em ISO-8601."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class DocumentoDiscenteRepository:
    """Repositório SQLite transacional para emissão, custódia e auditoria documental."""

    def __init__(self, db_path: Optional[str] = None) -> None:
        self._db_path = db_path or os.getenv("SGA_DOC_DISCENTE_DB_PATH") or ":memory:"
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(
            self._db_path,
            check_same_thread=False,
            isolation_level=None,  # Controle explícito BEGIN / COMMIT / ROLLBACK
        )
        self._conn.row_factory = sqlite3.Row
        self._inicializar_esquema()

    def _inicializar_esquema(self) -> None:
        with self._lock:
            self._conn.executescript(SCHEMA_SQL)
            self._conn.execute("PRAGMA foreign_keys = ON;")
            self._conn.execute("BEGIN")
            try:
                self._conn.executemany(
                    "INSERT OR IGNORE INTO Perfil (id_perfil, nome_perfil, descricao) VALUES (?, ?, ?)",
                    PERFIS_INICIAIS,
                )
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def execute_raw(self, sql: str, params: tuple[Any, ...] = ()) -> None:
        """Auxiliar usado em seeds/testes controlados."""
        with self._lock:
            self._conn.execute("BEGIN")
            try:
                self._conn.execute(sql, params)
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise

    # -------------------------------------------------------------------------
    # Consultas de Identidade e Escopo Acadêmico
    # -------------------------------------------------------------------------

    def buscar_usuario_por_id(self, usuario_id: int) -> Optional[dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT u.id_usuario, u.login, u.perfil_RBAC, u.statusCONTA, p.nome_perfil
                FROM Usuario u
                INNER JOIN Perfil p ON p.id_perfil = u.perfil_RBAC
                WHERE u.id_usuario = ?
                """,
                (usuario_id,),
            ).fetchone()
            if row is None:
                return None

            usuario = dict(row)
            aluno_row = self._conn.execute(
                "SELECT matricula FROM Aluno WHERE Usuario_id_usuario = ?",
                (usuario_id,),
            ).fetchone()
            usuario["aluno_matricula"] = int(aluno_row["matricula"]) if aluno_row else None

            prof_row = self._conn.execute(
                "SELECT id FROM Professor WHERE Usuario_id_usuario = ?",
                (usuario_id,),
            ).fetchone()
            if prof_row:
                prof_id = int(prof_row["id"])
                usuario["professor_id"] = prof_id
                cursos_rows = self._conn.execute(
                    "SELECT id_curso FROM Curso WHERE coordenador_id = ? AND ativo = 1",
                    (prof_id,),
                ).fetchall()
                usuario["cursos_coordenados_ids"] = tuple(int(r["id_curso"]) for r in cursos_rows)
            else:
                usuario["professor_id"] = None
                usuario["cursos_coordenados_ids"] = ()

            return usuario

    def buscar_aluno_completo(self, aluno_matricula: int) -> Optional[dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT
                    a.matricula,
                    a.Usuario_id_usuario,
                    a.nome AS aluno_nome,
                    a.email AS aluno_email,
                    a.cpf AS aluno_cpf,
                    a.telefone AS aluno_telefone,
                    a.curso_id,
                    a.status_academico,
                    a.ira AS ira_armazenado,
                    c.codigo_mec,
                    c.nome AS curso_nome,
                    c.grau_academico,
                    c.modalidade,
                    c.carga_horaria_total,
                    c.duracao_semestres,
                    m.id_matriz,
                    m.codigo_matriz,
                    m.carga_horaria_minima
                FROM Aluno a
                LEFT JOIN Curso c ON c.id_curso = a.curso_id
                LEFT JOIN MatrizCurricular m ON m.curso_id = c.id_curso AND m.ativa = 1
                WHERE a.matricula = ?
                """,
                (aluno_matricula,),
            ).fetchone()
            return dict(row) if row else None

    def listar_matriculas_discente(self, aluno_matricula: int) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT
                    mt.id_matricula_turma,
                    mt.aluno_matricula,
                    mt.media_final,
                    mt.percentual_frequencia,
                    mt.situacao,
                    t.id_turma,
                    t.codigo_turma,
                    t.turno,
                    d.id_disciplina,
                    d.codigo AS codigo_disciplina,
                    d.nome AS nome_disciplina,
                    d.carga_horaria,
                    d.creditos,
                    d.natureza,
                    pl.codigo AS periodo_letivo,
                    pl.ano,
                    pl.semestre,
                    pl.status_periodo
                FROM MatriculaTurma mt
                INNER JOIN Turma t ON t.id_turma = mt.turma_id
                INNER JOIN Disciplina d ON d.id_disciplina = t.disciplina_id
                INNER JOIN PeriodoLetivo pl ON pl.id_periodo = t.periodo_letivo_id
                WHERE mt.aluno_matricula = ?
                ORDER BY pl.ano ASC, pl.semestre ASC, d.codigo ASC
                """,
                (aluno_matricula,),
            ).fetchall()
            return [dict(r) for r in rows]

    def buscar_periodo_letivo(self, codigo: Optional[str] = None) -> Optional[dict[str, Any]]:
        with self._lock:
            if codigo:
                row = self._conn.execute(
                    "SELECT * FROM PeriodoLetivo WHERE codigo = ?",
                    (codigo,),
                ).fetchone()
                return dict(row) if row else None

            row = self._conn.execute(
                """
                SELECT * FROM PeriodoLetivo
                WHERE status_periodo = 'EM_ANDAMENTO'
                ORDER BY ano DESC, semestre DESC
                LIMIT 1
                """
            ).fetchone()
            if row is not None:
                return dict(row)

            fallback = self._conn.execute(
                "SELECT * FROM PeriodoLetivo ORDER BY ano DESC, semestre DESC LIMIT 1"
            ).fetchone()
            return dict(fallback) if fallback else None

    # -------------------------------------------------------------------------
    # Persistência Atômica, Custódia MEC e Revogação sem Exclusão Física
    # -------------------------------------------------------------------------

    def salvar_documento_atomico(
        self,
        *,
        aluno_matricula: int,
        tipo_documento: str,
        escopo_referencia: str,
        periodo_letivo_codigo: Optional[str],
        emitido_por_usuario_id: int,
        codigo_verificacao: str,
        hash_sha256: str,
        pdf_hash_sha256: str,
        pdf_conteudo: bytes,
        url_validacao_qrcode: str,
        emitido_em: str,
        conteudo_canonico_json: str,
        portaria_referencia: str,
        formato_arquivo: str,
        assinatura_icp_brasil: str,
        prazo_guarda: str,
        ip_origem: str,
    ) -> int:
        """Persiste DocumentoAcademico, Detalhe, AcervoDigitalMEC e Auditoria em uma única transação."""
        with self._lock:
            self._conn.execute("BEGIN")
            try:
                cur = self._conn.execute(
                    """
                    INSERT INTO DocumentoAcademico (
                        aluno_matricula, tipo_documento, codigo_verificacao,
                        hash_sha256, url_validacao_qrcode, emitido_em, valido
                    ) VALUES (?, ?, ?, ?, ?, ?, 1)
                    """,
                    (
                        aluno_matricula,
                        tipo_documento,
                        codigo_verificacao,
                        hash_sha256,
                        url_validacao_qrcode,
                        emitido_em,
                    ),
                )
                documento_id = int(cur.lastrowid)

                self._conn.execute(
                    """
                    INSERT INTO DocumentoDiscenteDetalhe (
                        documento_id, escopo_referencia, periodo_letivo_codigo,
                        emitido_por_usuario_id, conteudo_canonico_json,
                        pdf_hash_sha256, pdf_conteudo
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        documento_id,
                        escopo_referencia,
                        periodo_letivo_codigo,
                        emitido_por_usuario_id,
                        conteudo_canonico_json,
                        pdf_hash_sha256,
                        sqlite3.Binary(pdf_conteudo),
                    ),
                )

                self._conn.execute(
                    """
                    INSERT INTO AcervoDigitalMEC (
                        documento_id, portaria_referencia, formato_arquivo,
                        assinatura_icp_brasil, carimbo_tempo, prazo_guarda, status_custodia
                    ) VALUES (?, ?, ?, ?, ?, ?, 'INTEGRO')
                    """,
                    (
                        documento_id,
                        portaria_referencia,
                        formato_arquivo,
                        assinatura_icp_brasil,
                        emitido_em,
                        prazo_guarda,
                    ),
                )

                dados_novos_json = serializar_auditoria_json({
                    "id_documento": documento_id,
                    "aluno_matricula": aluno_matricula,
                    "tipo_documento": tipo_documento,
                    "escopo_referencia": escopo_referencia,
                    "codigo_verificacao": codigo_verificacao,
                    "portaria_referencia": portaria_referencia,
                })
                self._conn.execute(
                    """
                    INSERT INTO LogAuditoriaSistema (
                        usuario_id, entidade_afetada, id_registro_afetado,
                        acao, dados_anteriores, dados_novos, ip_origem, data_hora
                    ) VALUES (?, 'DocumentoAcademico', ?, 'EMISSAO_DOCUMENTO', NULL, ?, ?, ?)
                    """,
                    (
                        emitido_por_usuario_id,
                        str(documento_id),
                        dados_novos_json,
                        ip_origem,
                        emitido_em,
                    ),
                )

                self._conn.execute("COMMIT")
                return documento_id
            except Exception:
                self._conn.execute("ROLLBACK")
                raise

    def _query_base_documento(self) -> str:
        return """
            SELECT
                d.id_documento,
                d.aluno_matricula,
                d.tipo_documento,
                d.codigo_verificacao,
                d.hash_sha256,
                d.url_validacao_qrcode,
                d.emitido_em,
                d.valido,
                det.escopo_referencia,
                det.periodo_letivo_codigo,
                det.emitido_por_usuario_id,
                det.conteudo_canonico_json,
                det.pdf_hash_sha256,
                det.pdf_conteudo,
                det.revogado_em,
                det.revogado_por_usuario_id,
                det.motivo_revogacao,
                ac.id_acervo,
                ac.portaria_referencia,
                ac.formato_arquivo,
                ac.assinatura_icp_brasil,
                ac.carimbo_tempo,
                ac.prazo_guarda,
                ac.status_custodia,
                a.nome AS aluno_nome,
                a.curso_id,
                COALESCE(c.nome, 'Curso não vinculado') AS curso_nome
            FROM DocumentoAcademico d
            INNER JOIN DocumentoDiscenteDetalhe det ON det.documento_id = d.id_documento
            INNER JOIN AcervoDigitalMEC ac ON ac.documento_id = d.id_documento
            INNER JOIN Aluno a ON a.matricula = d.aluno_matricula
            LEFT JOIN Curso c ON c.id_curso = a.curso_id
        """

    def buscar_documento_por_id(self, id_documento: int) -> Optional[dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                self._query_base_documento() + " WHERE d.id_documento = ?",
                (id_documento,),
            ).fetchone()
            return dict(row) if row else None

    def buscar_documento_por_codigo(self, codigo_verificacao: str) -> Optional[dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                self._query_base_documento() + " WHERE UPPER(d.codigo_verificacao) = UPPER(?)",
                (codigo_verificacao,),
            ).fetchone()
            return dict(row) if row else None

    def listar_documentos(
        self,
        *,
        aluno_matricula: Optional[int] = None,
        cursos_coordenados_ids: Optional[tuple[int, ...]] = None,
        tipo_documento: Optional[str] = None,
        valido: Optional[bool] = None,
        data_inicio: Optional[str] = None,
        data_fim: Optional[str] = None,
        pagina: int = 1,
        limite: int = 20,
    ) -> tuple[int, list[dict[str, Any]]]:
        condicoes: list[str] = []
        params: list[Any] = []

        if aluno_matricula is not None:
            condicoes.append("d.aluno_matricula = ?")
            params.append(aluno_matricula)
        if cursos_coordenados_ids is not None:
            placeholders = ",".join("?" for _ in cursos_coordenados_ids)
            condicoes.append(f"a.curso_id IN ({placeholders})")
            params.extend(cursos_coordenados_ids)
        if tipo_documento is not None:
            condicoes.append("d.tipo_documento = ?")
            params.append(tipo_documento)
        if valido is not None:
            condicoes.append("d.valido = ?")
            params.append(1 if valido else 0)
        if data_inicio is not None:
            condicoes.append("SUBSTR(d.emitido_em, 1, 10) >= ?")
            params.append(data_inicio)
        if data_fim is not None:
            condicoes.append("SUBSTR(d.emitido_em, 1, 10) <= ?")
            params.append(data_fim)

        where_clause = (" WHERE " + " AND ".join(condicoes)) if condicoes else ""
        offset = (pagina - 1) * limite

        with self._lock:
            total_row = self._conn.execute(
                f"""
                SELECT COUNT(*) AS total
                FROM DocumentoAcademico d
                INNER JOIN DocumentoDiscenteDetalhe det ON det.documento_id = d.id_documento
                INNER JOIN AcervoDigitalMEC ac ON ac.documento_id = d.id_documento
                INNER JOIN Aluno a ON a.matricula = d.aluno_matricula
                {where_clause}
                """,
                tuple(params),
            ).fetchone()
            total = int(total_row["total"]) if total_row else 0

            rows = self._conn.execute(
                f"""
                SELECT
                    d.id_documento,
                    d.aluno_matricula,
                    d.tipo_documento,
                    det.escopo_referencia,
                    d.codigo_verificacao,
                    d.emitido_em,
                    d.valido,
                    det.revogado_em,
                    ac.status_custodia
                FROM DocumentoAcademico d
                INNER JOIN DocumentoDiscenteDetalhe det ON det.documento_id = d.id_documento
                INNER JOIN AcervoDigitalMEC ac ON ac.documento_id = d.id_documento
                INNER JOIN Aluno a ON a.matricula = d.aluno_matricula
                {where_clause}
                ORDER BY d.emitido_em DESC, d.id_documento DESC
                LIMIT ? OFFSET ?
                """,
                tuple(params + [limite, offset]),
            ).fetchall()
            return total, [dict(r) for r in rows]

    def atualizar_status_custodia(self, documento_id: int, status_custodia: str) -> None:
        with self._lock:
            self._conn.execute("BEGIN")
            try:
                self._conn.execute(
                    "UPDATE AcervoDigitalMEC SET status_custodia = ? WHERE documento_id = ?",
                    (status_custodia, documento_id),
                )
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise

    def revogar_documento_atomico(
        self,
        *,
        id_documento: int,
        operador_usuario_id: int,
        motivo: str,
        revogado_em: str,
        ip_origem: str,
    ) -> None:
        """Revoga documento sem exclusão física, preservando o registro histórico probatório."""
        with self._lock:
            self._conn.execute("BEGIN")
            try:
                self._conn.execute(
                    "UPDATE DocumentoAcademico SET valido = 0 WHERE id_documento = ?",
                    (id_documento,),
                )
                self._conn.execute(
                    """
                    UPDATE DocumentoDiscenteDetalhe
                    SET revogado_em = ?, revogado_por_usuario_id = ?, motivo_revogacao = ?
                    WHERE documento_id = ?
                    """,
                    (revogado_em, operador_usuario_id, motivo, id_documento),
                )
                self._conn.execute(
                    "UPDATE AcervoDigitalMEC SET status_custodia = 'REVOGADO' WHERE documento_id = ?",
                    (id_documento,),
                )
                dados_ant = serializar_auditoria_json({"valido": True, "status_custodia": "INTEGRO"})
                dados_nov = serializar_auditoria_json({
                    "valido": False,
                    "status_custodia": "REVOGADO",
                    "motivo_revogacao": motivo,
                    "revogado_em": revogado_em,
                })
                self._conn.execute(
                    """
                    INSERT INTO LogAuditoriaSistema (
                        usuario_id, entidade_afetada, id_registro_afetado,
                        acao, dados_anteriores, dados_novos, ip_origem, data_hora
                    ) VALUES (?, 'DocumentoAcademico', ?, 'REVOGACAO_DOCUMENTO', ?, ?, ?, ?)
                    """,
                    (
                        operador_usuario_id,
                        str(id_documento),
                        dados_ant,
                        dados_nov,
                        ip_origem,
                        revogado_em,
                    ),
                )
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise

    # -------------------------------------------------------------------------
    # Trilha Imutável de Auditoria (Append-Only)
    # -------------------------------------------------------------------------

    def registrar_auditoria(
        self,
        *,
        usuario_id: Optional[int],
        entidade_afetada: str,
        id_registro_afetado: Optional[str],
        acao: str,
        ip_origem: str,
        dados_anteriores: Optional[dict[str, Any]] = None,
        dados_novos: Optional[dict[str, Any]] = None,
        data_hora: Optional[str] = None,
    ) -> int:
        carimbo = data_hora or utc_now_iso()
        with self._lock:
            self._conn.execute("BEGIN")
            try:
                cur = self._conn.execute(
                    """
                    INSERT INTO LogAuditoriaSistema (
                        usuario_id, entidade_afetada, id_registro_afetado,
                        acao, dados_anteriores, dados_novos, ip_origem, data_hora
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        usuario_id,
                        entidade_afetada,
                        id_registro_afetado,
                        acao,
                        serializar_auditoria_json(dados_anteriores),
                        serializar_auditoria_json(dados_novos),
                        ip_origem,
                        carimbo,
                    ),
                )
                log_id = int(cur.lastrowid)
                self._conn.execute("COMMIT")
                return log_id
            except Exception:
                self._conn.execute("ROLLBACK")
                raise

    def listar_auditoria(
        self,
        *,
        acao: Optional[str] = None,
        pagina: int = 1,
        limite: int = 20,
    ) -> tuple[int, list[dict[str, Any]]]:
        condicao = " WHERE acao = ?" if acao else ""
        params: list[Any] = [acao] if acao else []
        offset = (pagina - 1) * limite

        with self._lock:
            total_row = self._conn.execute(
                f"SELECT COUNT(*) AS total FROM LogAuditoriaSistema{condicao}",
                tuple(params),
            ).fetchone()
            total = int(total_row["total"]) if total_row else 0

            rows = self._conn.execute(
                f"""
                SELECT
                    id_auditoria, usuario_id, entidade_afetada, id_registro_afetado,
                    acao, dados_anteriores, dados_novos, ip_origem, data_hora
                FROM LogAuditoriaSistema
                {condicao}
                ORDER BY data_hora DESC, id_auditoria DESC
                LIMIT ? OFFSET ?
                """,
                tuple(params + [limite, offset]),
            ).fetchall()

            itens: list[dict[str, Any]] = []
            for row in rows:
                item = dict(row)
                item["dados_anteriores"] = (
                    json.loads(item["dados_anteriores"]) if item["dados_anteriores"] else None
                )
                item["dados_novos"] = (
                    json.loads(item["dados_novos"]) if item["dados_novos"] else None
                )
                itens.append(item)
            return total, itens


_default_repository: Optional[DocumentoDiscenteRepository] = None
_default_repo_lock = threading.Lock()


def get_repository() -> DocumentoDiscenteRepository:
    """Fornece a instância padrão do repositório para injeção de dependências FastAPI."""
    global _default_repository
    if _default_repository is None:
        with _default_repo_lock:
            if _default_repository is None:
                _default_repository = DocumentoDiscenteRepository()
    return _default_repository
