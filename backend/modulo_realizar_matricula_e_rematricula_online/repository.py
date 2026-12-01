"""Persistência relacional SQLite transacional para Matrícula e Rematrícula Online (SGA-28)."""

from datetime import datetime, timezone
import json
import os
import sqlite3
import threading
from typing import Any, Optional

try:
    from .audit_service import serializar_snapshot_auditoria
    from .crypto_service import (
        calcular_hash_sha256,
        gerar_codigo_verificacao,
        gerar_url_validacao_qrcode,
        serializar_conteudo_canonico,
    )
    from .schemas import ACOES_AUDITORIA_MATRICULA, TIPO_DOCUMENTO_COMPROVANTE
except ImportError:
    from audit_service import serializar_snapshot_auditoria
    from crypto_service import (
        calcular_hash_sha256,
        gerar_codigo_verificacao,
        gerar_url_validacao_qrcode,
        serializar_conteudo_canonico,
    )
    from schemas import ACOES_AUDITORIA_MATRICULA, TIPO_DOCUMENTO_COMPROVANTE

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

CREATE TABLE IF NOT EXISTS PreRequisito (
    id_prerequisito INTEGER PRIMARY KEY AUTOINCREMENT,
    disciplina_id INTEGER NOT NULL,
    requisito_disciplina_id INTEGER NOT NULL,
    tipo_requisito VARCHAR(20) NOT NULL DEFAULT 'PRE_REQUISITO',
    UNIQUE (disciplina_id, requisito_disciplina_id),
    CHECK (disciplina_id <> requisito_disciplina_id),
    CONSTRAINT fk_PreRequisito_Disciplina
        FOREIGN KEY (disciplina_id)
        REFERENCES Disciplina (id_disciplina)
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    CONSTRAINT fk_PreRequisito_Requisito
        FOREIGN KEY (requisito_disciplina_id)
        REFERENCES Disciplina (id_disciplina)
        ON DELETE RESTRICT
        ON UPDATE CASCADE
);

CREATE TABLE IF NOT EXISTS EquivalenciaDisciplina (
    id_equivalencia INTEGER PRIMARY KEY AUTOINCREMENT,
    disciplina_origem_id INTEGER NOT NULL,
    disciplina_equivalente_id INTEGER NOT NULL,
    portaria_aprovacao VARCHAR(60) NULL,
    ativa BOOLEAN NOT NULL DEFAULT 1,
    UNIQUE (disciplina_origem_id, disciplina_equivalente_id),
    CHECK (disciplina_origem_id <> disciplina_equivalente_id),
    CONSTRAINT fk_Equivalencia_Origem
        FOREIGN KEY (disciplina_origem_id)
        REFERENCES Disciplina (id_disciplina)
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    CONSTRAINT fk_Equivalencia_Equivalente
        FOREIGN KEY (disciplina_equivalente_id)
        REFERENCES Disciplina (id_disciplina)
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
        ON UPDATE CASCADE,
    CONSTRAINT fk_Turma_Sala
        FOREIGN KEY (sala_id)
        REFERENCES Sala (id_sala)
        ON DELETE SET NULL
        ON UPDATE CASCADE
);

CREATE TABLE IF NOT EXISTS HorarioTurma (
    id_horario INTEGER PRIMARY KEY AUTOINCREMENT,
    turma_id INTEGER NOT NULL,
    dia_semana INTEGER NOT NULL CHECK (dia_semana >= 1 AND dia_semana <= 7),
    hora_inicio VARCHAR(5) NOT NULL,
    hora_fim VARCHAR(5) NOT NULL,
    UNIQUE (turma_id, dia_semana, hora_inicio),
    CONSTRAINT fk_HorarioTurma_Turma
        FOREIGN KEY (turma_id)
        REFERENCES Turma (id_turma)
        ON DELETE CASCADE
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

CREATE TABLE IF NOT EXISTS ContratoFinanceiro (
    id_contrato INTEGER PRIMARY KEY AUTOINCREMENT,
    numero_contrato VARCHAR(30) NOT NULL UNIQUE,
    aluno_matricula INTEGER NOT NULL,
    periodo_letivo_id INTEGER NOT NULL,
    valor_semestral_bruto DECIMAL(10,2) NOT NULL,
    quantidade_parcelas INTEGER NOT NULL DEFAULT 6,
    situacao_adimplencia VARCHAR(25) NOT NULL DEFAULT 'ADIMPLENTE',
    assinado_em DATETIME NOT NULL,
    UNIQUE (aluno_matricula, periodo_letivo_id),
    CONSTRAINT fk_Contrato_Aluno
        FOREIGN KEY (aluno_matricula)
        REFERENCES Aluno (matricula)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,
    CONSTRAINT fk_Contrato_PeriodoLetivo
        FOREIGN KEY (periodo_letivo_id)
        REFERENCES PeriodoLetivo (id_periodo)
        ON DELETE RESTRICT
        ON UPDATE CASCADE
);

CREATE TABLE IF NOT EXISTS CobrancaMensalidade (
    id_cobranca INTEGER PRIMARY KEY AUTOINCREMENT,
    nosso_numero VARCHAR(40) NOT NULL UNIQUE,
    contrato_id INTEGER NOT NULL,
    numero_parcela INTEGER NOT NULL,
    competencia VARCHAR(7) NOT NULL,
    valor_nominal DECIMAL(10,2) NOT NULL,
    valor_desconto DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    valor_final DECIMAL(10,2) NOT NULL,
    data_vencimento DATE NOT NULL,
    linha_digitavel_boleto VARCHAR(120) NULL,
    payload_pix_copia_cola TEXT NULL,
    status_cobranca VARCHAR(25) NOT NULL DEFAULT 'PENDENTE',
    UNIQUE (contrato_id, numero_parcela),
    CONSTRAINT fk_Cobranca_Contrato
        FOREIGN KEY (contrato_id)
        REFERENCES ContratoFinanceiro (id_contrato)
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

CREATE TABLE IF NOT EXISTS ComprovanteMatriculaDetalhe (
    id_detalhe INTEGER PRIMARY KEY AUTOINCREMENT,
    documento_id INTEGER NOT NULL UNIQUE,
    periodo_letivo_id INTEGER NOT NULL,
    tipo_operacao VARCHAR(30) NOT NULL,
    carga_horaria_total INTEGER NOT NULL,
    total_turmas INTEGER NOT NULL,
    conteudo_canonico_json TEXT NOT NULL,
    CONSTRAINT fk_ComprovanteDetalhe_Documento
        FOREIGN KEY (documento_id)
        REFERENCES DocumentoAcademico (id_documento)
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    CONSTRAINT fk_ComprovanteDetalhe_Periodo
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
"""


class ErroTransacionalConflito(Exception):
    """Exceção interna para conflito concorrente de vaga ou estado durante transação."""

    def __init__(self, codigo: str, mensagem: str) -> None:
        super().__init__(mensagem)
        self.codigo = codigo
        self.mensagem = mensagem


def _agora_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class MatriculaOnlineRepository:
    """Repositório SQLite transacional para matrícula e rematrícula online (SGA-28)."""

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
        """Cria tabelas compatíveis com SGA-18 e realiza seed idempotente dos 5 perfis RBAC."""
        with self._lock:
            conn = self._conectar()
            try:
                conn.executescript(SCHEMA_SQL)
                conn.execute("BEGIN IMMEDIATE")
                for id_perfil, nome_perfil, descricao in PERFIS_INICIAIS:
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO Perfil (id_perfil, nome_perfil, descricao)
                        VALUES (?, ?, ?)
                        """,
                        (id_perfil, nome_perfil, descricao),
                    )
                conn.execute("COMMIT")
            except Exception:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
            finally:
                conn.close()

    # ------------------------------------------------------------------
    # Leituras de Identidade, Discente e Período
    # ------------------------------------------------------------------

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

    def buscar_aluno_por_usuario_id(self, usuario_id: int) -> Optional[dict[str, Any]]:
        conn = self._conectar()
        try:
            row = conn.execute(
                """
                SELECT a.matricula, a.Usuario_id_usuario, a.nome, a.curso_id,
                       a.status_academico, a.ira, c.nome AS curso_nome
                FROM Aluno a
                LEFT JOIN Curso c ON c.id_curso = a.curso_id
                WHERE a.Usuario_id_usuario = ?
                """,
                (usuario_id,),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def buscar_aluno_por_matricula(self, matricula: int) -> Optional[dict[str, Any]]:
        conn = self._conectar()
        try:
            row = conn.execute(
                """
                SELECT a.matricula, a.Usuario_id_usuario, a.nome, a.curso_id,
                       a.status_academico, a.ira, c.nome AS curso_nome, c.ativo AS curso_ativo
                FROM Aluno a
                LEFT JOIN Curso c ON c.id_curso = a.curso_id
                WHERE a.matricula = ?
                """,
                (matricula,),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def buscar_periodo_letivo(self, periodo_letivo_id: int) -> Optional[dict[str, Any]]:
        conn = self._conectar()
        try:
            row = conn.execute(
                """
                SELECT id_periodo, codigo, ano, semestre, data_inicio, data_fim, status_periodo
                FROM PeriodoLetivo
                WHERE id_periodo = ?
                """,
                (periodo_letivo_id,),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    # ------------------------------------------------------------------
    # Leituras de Oferta, Turmas, Horários, Requisitos e Histórico
    # ------------------------------------------------------------------

    def _carregar_horarios_map(
        self, conn: sqlite3.Connection, turmas_ids: list[int]
    ) -> dict[int, list[dict[str, Any]]]:
        if not turmas_ids:
            return {}
        placeholders = ",".join("?" for _ in turmas_ids)
        rows = conn.execute(
            f"""
            SELECT turma_id, dia_semana, hora_inicio, hora_fim
            FROM HorarioTurma
            WHERE turma_id IN ({placeholders})
            ORDER BY dia_semana ASC, hora_inicio ASC, hora_fim ASC
            """,
            tuple(turmas_ids),
        ).fetchall()
        mapa: dict[int, list[dict[str, Any]]] = {tid: [] for tid in turmas_ids}
        for row in rows:
            mapa.setdefault(int(row["turma_id"]), []).append(
                {
                    "dia_semana": int(row["dia_semana"]),
                    "hora_inicio": str(row["hora_inicio"]),
                    "hora_fim": str(row["hora_fim"]),
                }
            )
        return mapa

    def listar_turmas_oferta_curso(
        self,
        curso_id: int,
        periodo_letivo_id: int,
        disciplina_id: Optional[int] = None,
        turno: Optional[str] = None,
        semestre_ideal: Optional[int] = None,
        codigo_turma: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        conn = self._conectar()
        try:
            clauses = [
                "m.curso_id = ?",
                "m.ativa = 1",
                "t.periodo_letivo_id = ?",
            ]
            params: list[Any] = [curso_id, periodo_letivo_id]
            if disciplina_id is not None:
                clauses.append("t.disciplina_id = ?")
                params.append(disciplina_id)
            if turno is not None:
                clauses.append("UPPER(t.turno) = UPPER(?)")
                params.append(turno.strip())
            if semestre_ideal is not None:
                clauses.append("d.semestre_ideal = ?")
                params.append(semestre_ideal)
            if codigo_turma is not None:
                clauses.append("UPPER(t.codigo_turma) = UPPER(?)")
                params.append(codigo_turma.strip())

            where_sql = " AND ".join(clauses)
            rows = conn.execute(
                f"""
                SELECT t.id_turma, t.codigo_turma, t.disciplina_id, t.periodo_letivo_id,
                       t.professor_id, t.sala_id, t.turno, t.vagas_totais, t.vagas_ocupadas,
                       t.status_turma,
                       d.codigo AS disciplina_codigo, d.nome AS disciplina_nome,
                       d.semestre_ideal, d.carga_horaria, d.creditos, d.natureza,
                       m.id_matriz, m.curso_id, m.ativa AS matriz_ativa,
                       p.nome AS professor_nome,
                       s.codigo_sala AS sala_codigo
                FROM Turma t
                JOIN Disciplina d ON d.id_disciplina = t.disciplina_id
                JOIN MatrizCurricular m ON m.id_matriz = d.matriz_id
                LEFT JOIN Professor p ON p.id = t.professor_id
                LEFT JOIN Sala s ON s.id_sala = t.sala_id
                WHERE {where_sql}
                ORDER BY d.semestre_ideal ASC, d.codigo ASC, t.codigo_turma ASC
                """,
                tuple(params),
            ).fetchall()
            turmas = [dict(r) for r in rows]
            horarios_map = self._carregar_horarios_map(
                conn, [int(t["id_turma"]) for t in turmas]
            )
            for t in turmas:
                t["horarios"] = horarios_map.get(int(t["id_turma"]), [])
            return turmas
        finally:
            conn.close()

    def buscar_turmas_por_ids(self, turmas_ids: list[int]) -> dict[int, dict[str, Any]]:
        if not turmas_ids:
            return {}
        unicos = list(dict.fromkeys(turmas_ids))
        placeholders = ",".join("?" for _ in unicos)
        conn = self._conectar()
        try:
            rows = conn.execute(
                f"""
                SELECT t.id_turma, t.codigo_turma, t.disciplina_id, t.periodo_letivo_id,
                       t.professor_id, t.sala_id, t.turno, t.vagas_totais, t.vagas_ocupadas,
                       t.status_turma,
                       d.codigo AS disciplina_codigo, d.nome AS disciplina_nome,
                       d.semestre_ideal, d.carga_horaria, d.creditos, d.natureza,
                       m.id_matriz, m.curso_id, m.ativa AS matriz_ativa,
                       p.nome AS professor_nome,
                       s.codigo_sala AS sala_codigo
                FROM Turma t
                JOIN Disciplina d ON d.id_disciplina = t.disciplina_id
                JOIN MatrizCurricular m ON m.id_matriz = d.matriz_id
                LEFT JOIN Professor p ON p.id = t.professor_id
                LEFT JOIN Sala s ON s.id_sala = t.sala_id
                WHERE t.id_turma IN ({placeholders})
                """,
                tuple(unicos),
            ).fetchall()
            horarios_map = self._carregar_horarios_map(
                conn, [int(r["id_turma"]) for r in rows]
            )
            resultado: dict[int, dict[str, Any]] = {}
            for r in rows:
                item = dict(r)
                item["horarios"] = horarios_map.get(int(item["id_turma"]), [])
                resultado[int(item["id_turma"])] = item
            return resultado
        finally:
            conn.close()

    def listar_historico_matriculas_aluno(self, aluno_matricula: int) -> list[dict[str, Any]]:
        conn = self._conectar()
        try:
            rows = conn.execute(
                """
                SELECT mt.id_matricula_turma, mt.aluno_matricula, mt.turma_id,
                       mt.data_matricula, mt.media_final, mt.percentual_frequencia, mt.situacao,
                       t.codigo_turma, t.disciplina_id, t.periodo_letivo_id, t.turno,
                       t.vagas_totais, t.vagas_ocupadas, t.status_turma,
                       d.codigo AS disciplina_codigo, d.nome AS disciplina_nome,
                       d.carga_horaria, d.creditos,
                       p.nome AS professor_nome,
                       s.codigo_sala AS sala_codigo,
                       pl.codigo AS periodo_codigo, pl.status_periodo
                FROM MatriculaTurma mt
                JOIN Turma t ON t.id_turma = mt.turma_id
                JOIN Disciplina d ON d.id_disciplina = t.disciplina_id
                JOIN PeriodoLetivo pl ON pl.id_periodo = t.periodo_letivo_id
                LEFT JOIN Professor p ON p.id = t.professor_id
                LEFT JOIN Sala s ON s.id_sala = t.sala_id
                WHERE mt.aluno_matricula = ?
                ORDER BY mt.id_matricula_turma ASC
                """,
                (aluno_matricula,),
            ).fetchall()
            itens = [dict(r) for r in rows]
            horarios_map = self._carregar_horarios_map(
                conn, list(dict.fromkeys(int(i["turma_id"]) for i in itens))
            )
            for item in itens:
                item["horarios"] = horarios_map.get(int(item["turma_id"]), [])
            return itens
        finally:
            conn.close()

    def buscar_matricula_turma_por_id(
        self, id_matricula_turma: int
    ) -> Optional[dict[str, Any]]:
        conn = self._conectar()
        try:
            row = conn.execute(
                """
                SELECT mt.id_matricula_turma, mt.aluno_matricula, mt.turma_id,
                       mt.data_matricula, mt.situacao,
                       a.status_academico AS aluno_status_academico,
                       t.codigo_turma, t.disciplina_id, t.periodo_letivo_id,
                       t.vagas_totais, t.vagas_ocupadas, t.status_turma,
                       d.codigo AS disciplina_codigo, d.nome AS disciplina_nome,
                       pl.codigo AS periodo_codigo, pl.status_periodo
                FROM MatriculaTurma mt
                JOIN Aluno a ON a.matricula = mt.aluno_matricula
                JOIN Turma t ON t.id_turma = mt.turma_id
                JOIN Disciplina d ON d.id_disciplina = t.disciplina_id
                JOIN PeriodoLetivo pl ON pl.id_periodo = t.periodo_letivo_id
                WHERE mt.id_matricula_turma = ?
                """,
                (id_matricula_turma,),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def listar_prerequisitos_por_disciplinas(
        self, disciplinas_ids: list[int]
    ) -> dict[int, list[dict[str, Any]]]:
        if not disciplinas_ids:
            return {}
        unicos = list(dict.fromkeys(disciplinas_ids))
        placeholders = ",".join("?" for _ in unicos)
        conn = self._conectar()
        try:
            rows = conn.execute(
                f"""
                SELECT pr.disciplina_id, pr.requisito_disciplina_id, pr.tipo_requisito,
                       d.codigo AS requisito_codigo, d.nome AS requisito_nome
                FROM PreRequisito pr
                JOIN Disciplina d ON d.id_disciplina = pr.requisito_disciplina_id
                WHERE pr.disciplina_id IN ({placeholders})
                ORDER BY pr.id_prerequisito ASC
                """,
                tuple(unicos),
            ).fetchall()
            mapa: dict[int, list[dict[str, Any]]] = {did: [] for did in unicos}
            for r in rows:
                mapa.setdefault(int(r["disciplina_id"]), []).append(dict(r))
            return mapa
        finally:
            conn.close()

    def listar_equivalencias_ativas(self) -> list[tuple[int, int]]:
        conn = self._conectar()
        try:
            rows = conn.execute(
                """
                SELECT disciplina_origem_id, disciplina_equivalente_id
                FROM EquivalenciaDisciplina
                WHERE ativa = 1
                """
            ).fetchall()
            return [
                (int(r["disciplina_origem_id"]), int(r["disciplina_equivalente_id"]))
                for r in rows
            ]
        finally:
            conn.close()

    def listar_contratos_e_cobrancas_aluno(
        self, aluno_matricula: int
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        conn = self._conectar()
        try:
            contratos = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT id_contrato, numero_contrato, aluno_matricula,
                           periodo_letivo_id, situacao_adimplencia, assinado_em
                    FROM ContratoFinanceiro
                    WHERE aluno_matricula = ?
                    ORDER BY id_contrato ASC
                    """,
                    (aluno_matricula,),
                ).fetchall()
            ]
            cobrancas = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT cm.id_cobranca, cm.nosso_numero, cm.contrato_id,
                           cm.numero_parcela, cm.competencia, cm.valor_final,
                           cm.data_vencimento, cm.status_cobranca,
                           cf.numero_contrato, cf.situacao_adimplencia
                    FROM CobrancaMensalidade cm
                    JOIN ContratoFinanceiro cf ON cf.id_contrato = cm.contrato_id
                    WHERE cf.aluno_matricula = ?
                    ORDER BY cm.data_vencimento ASC, cm.numero_parcela ASC
                    """,
                    (aluno_matricula,),
                ).fetchall()
            ]
            return contratos, cobrancas
        finally:
            conn.close()

    # ------------------------------------------------------------------
    # Operações Transacionais Atômicas (Matrícula, Cancelamento, Comprovante)
    # ------------------------------------------------------------------

    def _montar_grade_ativa_na_conexao(
        self, conn: sqlite3.Connection, aluno_matricula: int, periodo_letivo_id: int
    ) -> list[dict[str, Any]]:
        rows = conn.execute(
            """
            SELECT mt.id_matricula_turma, mt.turma_id, mt.data_matricula, mt.situacao,
                   t.codigo_turma, t.turno,
                   d.codigo AS disciplina_codigo, d.nome AS disciplina_nome, d.carga_horaria,
                   p.nome AS professor_nome,
                   s.codigo_sala AS sala_codigo
            FROM MatriculaTurma mt
            JOIN Turma t ON t.id_turma = mt.turma_id
            JOIN Disciplina d ON d.id_disciplina = t.disciplina_id
            LEFT JOIN Professor p ON p.id = t.professor_id
            LEFT JOIN Sala s ON s.id_sala = t.sala_id
            WHERE mt.aluno_matricula = ?
              AND t.periodo_letivo_id = ?
              AND UPPER(mt.situacao) = 'CURSANDO'
            ORDER BY d.codigo ASC, t.codigo_turma ASC
            """,
            (aluno_matricula, periodo_letivo_id),
        ).fetchall()
        itens = [dict(r) for r in rows]
        horarios_map = self._carregar_horarios_map(
            conn, [int(i["turma_id"]) for i in itens]
        )
        for item in itens:
            item["horarios"] = horarios_map.get(int(item["turma_id"]), [])
        return itens

    def _inserir_comprovante_na_conexao(
        self,
        conn: sqlite3.Connection,
        aluno: dict[str, Any],
        periodo: dict[str, Any],
        tipo_operacao: str,
        usuario_id: int,
        ip_origem: str,
        agora: str,
    ) -> dict[str, Any]:
        grade_ativa = self._montar_grade_ativa_na_conexao(
            conn, int(aluno["matricula"]), int(periodo["id_periodo"])
        )
        if not grade_ativa:
            raise ErroTransacionalConflito(
                "GRADE_VAZIA",
                "Não existem turmas em curso no período letivo para emissão de comprovante.",
            )

        turmas_doc = [
            {
                "codigo_turma": str(item["codigo_turma"]),
                "disciplina_codigo": str(item["disciplina_codigo"]),
                "disciplina_nome": str(item["disciplina_nome"]),
                "carga_horaria": int(item["carga_horaria"]),
                "turno": str(item["turno"]),
                "professor_nome": item["professor_nome"],
                "sala_codigo": item["sala_codigo"],
                "horarios": item["horarios"],
            }
            for item in grade_ativa
        ]
        carga_total = sum(int(t["carga_horaria"]) for t in turmas_doc)

        codigo_verificacao = ""
        for _ in range(10):
            candidato = gerar_codigo_verificacao(int(periodo["ano"]))
            existe = conn.execute(
                "SELECT 1 FROM DocumentoAcademico WHERE codigo_verificacao = ?",
                (candidato,),
            ).fetchone()
            if not existe:
                codigo_verificacao = candidato
                break
        if not codigo_verificacao:
            raise RuntimeError("Não foi possível gerar código de verificação único.")

        payload_canonico = {
            "tipo_documento": TIPO_DOCUMENTO_COMPROVANTE,
            "codigo_verificacao": codigo_verificacao,
            "aluno_matricula": int(aluno["matricula"]),
            "aluno_nome": str(aluno["nome"] or ""),
            "curso_nome": aluno.get("curso_nome"),
            "periodo_letivo_id": int(periodo["id_periodo"]),
            "periodo_codigo": str(periodo["codigo"]),
            "tipo_operacao": tipo_operacao,
            "total_turmas": len(turmas_doc),
            "carga_horaria_total": carga_total,
            "emitido_em": agora,
            "turmas": turmas_doc,
        }
        conteudo_canonico_json = serializar_conteudo_canonico(payload_canonico)
        hash_sha256 = calcular_hash_sha256(conteudo_canonico_json)
        url_qrcode = gerar_url_validacao_qrcode(codigo_verificacao)

        cur_doc = conn.execute(
            """
            INSERT INTO DocumentoAcademico (
                aluno_matricula, tipo_documento, codigo_verificacao,
                hash_sha256, url_validacao_qrcode, emitido_em, valido
            ) VALUES (?, ?, ?, ?, ?, ?, 1)
            """,
            (
                int(aluno["matricula"]),
                TIPO_DOCUMENTO_COMPROVANTE,
                codigo_verificacao,
                hash_sha256,
                url_qrcode,
                agora,
            ),
        )
        id_documento = int(cur_doc.lastrowid)

        conn.execute(
            """
            INSERT INTO ComprovanteMatriculaDetalhe (
                documento_id, periodo_letivo_id, tipo_operacao,
                carga_horaria_total, total_turmas, conteudo_canonico_json
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                id_documento,
                int(periodo["id_periodo"]),
                tipo_operacao,
                carga_total,
                len(turmas_doc),
                conteudo_canonico_json,
            ),
        )

        snapshot_doc = serializar_snapshot_auditoria(
            {
                "id_documento": id_documento,
                "aluno_matricula": int(aluno["matricula"]),
                "periodo_letivo_id": int(periodo["id_periodo"]),
                "periodo_codigo": str(periodo["codigo"]),
                "codigo_verificacao": codigo_verificacao,
                "hash_sha256": hash_sha256,
                "total_turmas": len(turmas_doc),
                "carga_horaria_total": carga_total,
                "tipo_operacao": tipo_operacao,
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
                "DocumentoAcademico",
                codigo_verificacao,
                "COMPROVANTE_MATRICULA_EMITIDO",
                None,
                snapshot_doc,
                ip_origem,
                agora,
            ),
        )

        return {
            "id_documento": id_documento,
            "tipo_documento": TIPO_DOCUMENTO_COMPROVANTE,
            "codigo_verificacao": codigo_verificacao,
            "hash_sha256": hash_sha256,
            "url_validacao_qrcode": url_qrcode,
            "emitido_em": agora,
            "valido": True,
            "aluno_matricula": int(aluno["matricula"]),
            "aluno_nome": str(aluno["nome"] or ""),
            "curso_nome": aluno.get("curso_nome"),
            "periodo_letivo_id": int(periodo["id_periodo"]),
            "periodo_codigo": str(periodo["codigo"]),
            "tipo_operacao": tipo_operacao,
            "total_turmas": len(turmas_doc),
            "carga_horaria_total": carga_total,
            "turmas": turmas_doc,
        }

    def confirmar_lote_transacional(
        self,
        aluno: dict[str, Any],
        periodo: dict[str, Any],
        turmas_ordenadas: list[dict[str, Any]],
        tipo_operacao: str,
        emitir_comprovante: bool,
        usuario_id: int,
        ip_origem: str,
    ) -> dict[str, Any]:
        """Efetiva atomicamente todas as turmas do lote com reserva segura de vagas e auditoria."""
        agora = _agora_iso()
        aluno_matricula = int(aluno["matricula"])
        periodo_id = int(periodo["id_periodo"])

        with self._lock:
            conn = self._conectar()
            try:
                conn.execute("BEGIN IMMEDIATE")

                efetivadas: list[dict[str, Any]] = []
                # Ordena por id_turma para aquisição determinística de recursos
                for turma in sorted(turmas_ordenadas, key=lambda item: int(item["id_turma"])):
                    turma_id = int(turma["id_turma"])
                    codigo_turma = str(turma["codigo_turma"])
                    disciplina_id = int(turma["disciplina_id"])

                    # Revalida sob trava exclusiva se já existe matrícula CURSANDO na turma ou na disciplina no período
                    dup_disc = conn.execute(
                        """
                        SELECT mt.id_matricula_turma, t.codigo_turma
                        FROM MatriculaTurma mt
                        JOIN Turma t ON t.id_turma = mt.turma_id
                        WHERE mt.aluno_matricula = ?
                          AND t.periodo_letivo_id = ?
                          AND t.disciplina_id = ?
                          AND UPPER(mt.situacao) = 'CURSANDO'
                        """,
                        (aluno_matricula, periodo_id, disciplina_id),
                    ).fetchone()
                    if dup_disc is not None:
                        raise ErroTransacionalConflito(
                            "DISCIPLINA_DUPLICADA",
                            f"Estudante já possui matrícula ativa na disciplina ({dup_disc['codigo_turma']}) neste período.",
                        )

                    # Atualização atômica condicional de vaga: impede qualquer superlotação concorrente
                    cur_vaga = conn.execute(
                        """
                        UPDATE Turma
                        SET vagas_ocupadas = vagas_ocupadas + 1
                        WHERE id_turma = ?
                          AND UPPER(status_turma) = 'ABERTA'
                          AND vagas_ocupadas < vagas_totais
                        """,
                        (turma_id,),
                    )
                    if cur_vaga.rowcount != 1:
                        raise ErroTransacionalConflito(
                            "SEM_VAGAS",
                            f"A turma {codigo_turma} não possui vagas disponíveis ou não está mais aberta.",
                        )

                    existente = conn.execute(
                        """
                        SELECT id_matricula_turma, situacao
                        FROM MatriculaTurma
                        WHERE aluno_matricula = ? AND turma_id = ?
                        """,
                        (aluno_matricula, turma_id),
                    ).fetchone()

                    if existente is not None:
                        if str(existente["situacao"]).upper() != "CANCELADA":
                            raise ErroTransacionalConflito(
                                "TURMA_DUPLICADA",
                                f"Já existe vínculo em estado {existente['situacao']} na turma {codigo_turma}.",
                            )
                        id_matricula_turma = int(existente["id_matricula_turma"])
                        conn.execute(
                            """
                            UPDATE MatriculaTurma
                            SET situacao = 'CURSANDO',
                                data_matricula = ?,
                                media_final = NULL,
                                percentual_frequencia = 100.00
                            WHERE id_matricula_turma = ?
                            """,
                            (agora, id_matricula_turma),
                        )
                        reativada = True
                    else:
                        cur_mat = conn.execute(
                            """
                            INSERT INTO MatriculaTurma (
                                aluno_matricula, turma_id, data_matricula,
                                media_final, percentual_frequencia, situacao
                            ) VALUES (?, ?, ?, NULL, 100.00, 'CURSANDO')
                            """,
                            (aluno_matricula, turma_id, agora),
                        )
                        id_matricula_turma = int(cur_mat.lastrowid)
                        reativada = False

                    efetivadas.append(
                        {
                            "id_matricula_turma": id_matricula_turma,
                            "turma_id": turma_id,
                            "codigo_turma": codigo_turma,
                            "disciplina_codigo": str(turma["disciplina_codigo"]),
                            "disciplina_nome": str(turma["disciplina_nome"]),
                            "carga_horaria": int(turma["carga_horaria"]),
                            "situacao": "CURSANDO",
                            "reativada": reativada,
                            "data_matricula": agora,
                            "horarios": turma["horarios"],
                        }
                    )

                acao_auditoria = (
                    "MATRICULA_INICIAL_CONFIRMADA"
                    if tipo_operacao == "MATRICULA_INICIAL"
                    else "REMATRICULA_CONFIRMADA"
                )
                snapshot_novo = serializar_snapshot_auditoria(
                    {
                        "aluno_matricula": aluno_matricula,
                        "periodo_letivo_id": periodo_id,
                        "periodo_codigo": str(periodo["codigo"]),
                        "tipo_operacao": tipo_operacao,
                        "turmas_confirmadas": [
                            {
                                "id_matricula_turma": item["id_matricula_turma"],
                                "turma_id": item["turma_id"],
                                "codigo_turma": item["codigo_turma"],
                                "reativada": item["reativada"],
                            }
                            for item in efetivadas
                        ],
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
                        "MatriculaTurma",
                        f"{aluno_matricula}:{periodo['codigo']}",
                        acao_auditoria,
                        None,
                        snapshot_novo,
                        ip_origem,
                        agora,
                    ),
                )

                comprovante = None
                if emitir_comprovante:
                    comprovante = self._inserir_comprovante_na_conexao(
                        conn=conn,
                        aluno=aluno,
                        periodo=periodo,
                        tipo_operacao=tipo_operacao,
                        usuario_id=usuario_id,
                        ip_origem=ip_origem,
                        agora=agora,
                    )

                grade_total_row = conn.execute(
                    """
                    SELECT COALESCE(SUM(d.carga_horaria), 0) AS total_ch
                    FROM MatriculaTurma mt
                    JOIN Turma t ON t.id_turma = mt.turma_id
                    JOIN Disciplina d ON d.id_disciplina = t.disciplina_id
                    WHERE mt.aluno_matricula = ?
                      AND t.periodo_letivo_id = ?
                      AND UPPER(mt.situacao) = 'CURSANDO'
                    """,
                    (aluno_matricula, periodo_id),
                ).fetchone()
                carga_total_periodo = int(grade_total_row["total_ch"]) if grade_total_row else 0

                conn.execute("COMMIT")
                return {
                    "efetivadas": efetivadas,
                    "carga_horaria_total_periodo": carga_total_periodo,
                    "comprovante": comprovante,
                }
            except Exception:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
            finally:
                conn.close()

    def cancelar_matricula_turma_transacional(
        self,
        id_matricula_turma: int,
        motivo: Optional[str],
        usuario_id: int,
        ip_origem: str,
    ) -> dict[str, Any]:
        """Cancela atomicamente a matrícula em turma, libera vaga e registra auditoria."""
        agora = _agora_iso()
        with self._lock:
            conn = self._conectar()
            try:
                conn.execute("BEGIN IMMEDIATE")

                row = conn.execute(
                    """
                    SELECT mt.id_matricula_turma, mt.aluno_matricula, mt.turma_id, mt.situacao,
                           t.codigo_turma, t.vagas_totais, t.vagas_ocupadas
                    FROM MatriculaTurma mt
                    JOIN Turma t ON t.id_turma = mt.turma_id
                    WHERE mt.id_matricula_turma = ?
                    """,
                    (id_matricula_turma,),
                ).fetchone()
                if row is None:
                    raise ErroTransacionalConflito(
                        "NAO_ENCONTRADA",
                        "Registro de matrícula em turma não encontrado.",
                    )
                situacao_anterior = str(row["situacao"])
                if situacao_anterior.upper() != "CURSANDO":
                    raise ErroTransacionalConflito(
                        "SITUACAO_INVALIDA",
                        f"Apenas matrículas em situação CURSANDO podem ser canceladas (atual: {situacao_anterior}).",
                    )

                conn.execute(
                    "UPDATE MatriculaTurma SET situacao = 'CANCELADA' WHERE id_matricula_turma = ?",
                    (id_matricula_turma,),
                )
                conn.execute(
                    """
                    UPDATE Turma
                    SET vagas_ocupadas = CASE WHEN vagas_ocupadas > 0 THEN vagas_ocupadas - 1 ELSE 0 END
                    WHERE id_turma = ?
                    """,
                    (int(row["turma_id"]),),
                )
                turma_atualizada = conn.execute(
                    "SELECT vagas_totais, vagas_ocupadas FROM Turma WHERE id_turma = ?",
                    (int(row["turma_id"]),),
                ).fetchone()
                vagas_totais = int(turma_atualizada["vagas_totais"])
                vagas_ocupadas = int(turma_atualizada["vagas_ocupadas"])

                snapshot_anterior = serializar_snapshot_auditoria(
                    {
                        "id_matricula_turma": id_matricula_turma,
                        "aluno_matricula": int(row["aluno_matricula"]),
                        "turma_id": int(row["turma_id"]),
                        "codigo_turma": str(row["codigo_turma"]),
                        "situacao": situacao_anterior,
                    }
                )
                snapshot_novo = serializar_snapshot_auditoria(
                    {
                        "id_matricula_turma": id_matricula_turma,
                        "aluno_matricula": int(row["aluno_matricula"]),
                        "turma_id": int(row["turma_id"]),
                        "codigo_turma": str(row["codigo_turma"]),
                        "situacao": "CANCELADA",
                        "motivo": motivo,
                        "vagas_ocupadas_turma": vagas_ocupadas,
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
                        "MatriculaTurma",
                        str(id_matricula_turma),
                        "MATRICULA_TURMA_CANCELADA",
                        snapshot_anterior,
                        snapshot_novo,
                        ip_origem,
                        agora,
                    ),
                )
                conn.execute("COMMIT")
                return {
                    "id_matricula_turma": id_matricula_turma,
                    "aluno_matricula": int(row["aluno_matricula"]),
                    "turma_id": int(row["turma_id"]),
                    "codigo_turma": str(row["codigo_turma"]),
                    "situacao_anterior": situacao_anterior,
                    "situacao_atual": "CANCELADA",
                    "vagas_ocupadas_turma": vagas_ocupadas,
                    "vagas_disponiveis_turma": max(0, vagas_totais - vagas_ocupadas),
                }
            except Exception:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
            finally:
                conn.close()

    def registrar_comprovante_transacional(
        self,
        aluno: dict[str, Any],
        periodo: dict[str, Any],
        tipo_operacao: str,
        usuario_id: int,
        ip_origem: str,
    ) -> dict[str, Any]:
        """Emite comprovante digital sob demanda em transação única com auditoria."""
        agora = _agora_iso()
        with self._lock:
            conn = self._conectar()
            try:
                conn.execute("BEGIN IMMEDIATE")
                comprovante = self._inserir_comprovante_na_conexao(
                    conn=conn,
                    aluno=aluno,
                    periodo=periodo,
                    tipo_operacao=tipo_operacao,
                    usuario_id=usuario_id,
                    ip_origem=ip_origem,
                    agora=agora,
                )
                conn.execute("COMMIT")
                return comprovante
            except Exception:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
            finally:
                conn.close()

    # ------------------------------------------------------------------
    # Leitura de Comprovantes e Auditoria
    # ------------------------------------------------------------------

    def listar_comprovantes_aluno(
        self, aluno_matricula: int, periodo_letivo_id: Optional[int] = None
    ) -> list[dict[str, Any]]:
        conn = self._conectar()
        try:
            clauses = [
                "da.aluno_matricula = ?",
                "da.tipo_documento = ?",
            ]
            params: list[Any] = [aluno_matricula, TIPO_DOCUMENTO_COMPROVANTE]
            if periodo_letivo_id is not None:
                clauses.append("cmd.periodo_letivo_id = ?")
                params.append(periodo_letivo_id)

            rows = conn.execute(
                f"""
                SELECT da.id_documento, da.aluno_matricula, da.tipo_documento,
                       da.codigo_verificacao, da.hash_sha256, da.url_validacao_qrcode,
                       da.emitido_em, da.valido,
                       cmd.periodo_letivo_id, cmd.tipo_operacao, cmd.carga_horaria_total,
                       cmd.total_turmas, cmd.conteudo_canonico_json,
                       pl.codigo AS periodo_codigo,
                       a.nome AS aluno_nome,
                       c.nome AS curso_nome
                FROM DocumentoAcademico da
                JOIN ComprovanteMatriculaDetalhe cmd ON cmd.documento_id = da.id_documento
                JOIN PeriodoLetivo pl ON pl.id_periodo = cmd.periodo_letivo_id
                JOIN Aluno a ON a.matricula = da.aluno_matricula
                LEFT JOIN Curso c ON c.id_curso = a.curso_id
                WHERE {' AND '.join(clauses)}
                ORDER BY da.id_documento DESC
                """,
                tuple(params),
            ).fetchall()
            resultado: list[dict[str, Any]] = []
            for r in rows:
                item = dict(r)
                payload = json.loads(item["conteudo_canonico_json"])
                item["valido"] = bool(item["valido"])
                item["turmas"] = payload.get("turmas", [])
                resultado.append(item)
            return resultado
        finally:
            conn.close()

    def buscar_comprovante_por_codigo(
        self, codigo_verificacao: str
    ) -> Optional[dict[str, Any]]:
        conn = self._conectar()
        try:
            row = conn.execute(
                """
                SELECT da.id_documento, da.aluno_matricula, da.tipo_documento,
                       da.codigo_verificacao, da.hash_sha256, da.url_validacao_qrcode,
                       da.emitido_em, da.valido,
                       cmd.periodo_letivo_id, cmd.tipo_operacao, cmd.carga_horaria_total,
                       cmd.total_turmas, cmd.conteudo_canonico_json,
                       pl.codigo AS periodo_codigo,
                       a.nome AS aluno_nome,
                       c.nome AS curso_nome
                FROM DocumentoAcademico da
                JOIN ComprovanteMatriculaDetalhe cmd ON cmd.documento_id = da.id_documento
                JOIN PeriodoLetivo pl ON pl.id_periodo = cmd.periodo_letivo_id
                JOIN Aluno a ON a.matricula = da.aluno_matricula
                LEFT JOIN Curso c ON c.id_curso = a.curso_id
                WHERE da.codigo_verificacao = ?
                  AND da.tipo_documento = ?
                """,
                (codigo_verificacao.strip(), TIPO_DOCUMENTO_COMPROVANTE),
            ).fetchone()
            if row is None:
                return None
            item = dict(row)
            item["valido"] = bool(item["valido"])
            return item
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
            placeholders = ",".join("?" for _ in ACOES_AUDITORIA_MATRICULA)
            clauses = [f"acao IN ({placeholders})"]
            params: list[Any] = list(ACOES_AUDITORIA_MATRICULA)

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
                    json.loads(item["dados_anteriores"])
                    if item["dados_anteriores"]
                    else None
                )
                item["dados_novos"] = (
                    json.loads(item["dados_novos"])
                    if item["dados_novos"]
                    else None
                )
                eventos.append(item)
            return eventos
        finally:
            conn.close()


_DEFAULT_REPO: Optional[MatriculaOnlineRepository] = None


def get_repository() -> MatriculaOnlineRepository:
    """Fornece instância padrão do repositório (sobrescrita em testes via dependency_overrides)."""
    global _DEFAULT_REPO
    if _DEFAULT_REPO is None:
        db_path = os.getenv(
            "SGA_MATRICULA_DB_PATH",
            os.path.join(os.path.dirname(__file__), "matricula_online.db"),
        )
        _DEFAULT_REPO = MatriculaOnlineRepository(db_path)
    return _DEFAULT_REPO
