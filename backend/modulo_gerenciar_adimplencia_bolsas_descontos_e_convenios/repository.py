"""Persistência relacional SQLite transacional para Adimplência, Bolsas, Descontos e Convênios (SGA-37)."""

from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
import os
from pathlib import Path
import sqlite3
from typing import Any, Iterator, Optional

try:
    from .audit_service import serializar_auditoria_json
    from .schemas import ENTIDADE_AUDITORIA_PADRAO, formatar_decimal
except ImportError:
    from audit_service import serializar_auditoria_json
    from schemas import ENTIDADE_AUDITORIA_PADRAO, formatar_decimal

_DEFAULT_DB_PATH = str(Path(__file__).resolve().parent / "adimplencia_beneficios.db")
_REPOSITORY_INSTANCE: Optional["AdimplenciaBeneficiosRepository"] = None


def _agora_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class AdimplenciaBeneficiosRepository:
    """Repositório SQLite compatível com o esquema canônico financeiro SGA-Edu."""

    def __init__(self, db_path: Optional[str] = None) -> None:
        self.db_path = db_path or os.getenv("SGA_ADIMPLENCIA_DB_PATH") or _DEFAULT_DB_PATH
        self._inicializar_esquema()

    @contextmanager
    def _conexao(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _garantir_colunas_aditivas(
        self, conn: sqlite3.Connection, tabela: str, colunas: list[tuple[str, str]]
    ) -> None:
        existentes = {
            str(row["name"]).lower()
            for row in conn.execute(f"PRAGMA table_info({tabela});").fetchall()
        }
        for nome_coluna, definicao in colunas:
            if nome_coluna.lower() not in existentes:
                conn.execute(f"ALTER TABLE {tabela} ADD COLUMN {nome_coluna} {definicao};")

    def _inicializar_esquema(self) -> None:
        with self._conexao() as conn:
            conn.executescript(
                """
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
                    FOREIGN KEY (perfil_RBAC) REFERENCES Perfil (id_perfil)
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
                    FOREIGN KEY (Usuario_id_usuario) REFERENCES Usuario (id_usuario)
                        ON DELETE CASCADE ON UPDATE CASCADE
                );

                CREATE TABLE IF NOT EXISTS ContratoFinanceiro (
                    id_contrato INTEGER PRIMARY KEY AUTOINCREMENT,
                    numero_contrato VARCHAR(30) NOT NULL UNIQUE,
                    aluno_matricula INTEGER NOT NULL,
                    periodo_letivo_id INTEGER NOT NULL,
                    valor_semestral_bruto DECIMAL(10,2) NOT NULL CHECK (valor_semestral_bruto > 0),
                    quantidade_parcelas INTEGER NOT NULL DEFAULT 6 CHECK (quantidade_parcelas > 0),
                    situacao_adimplencia VARCHAR(25) NOT NULL DEFAULT 'ADIMPLENTE',
                    assinado_em DATETIME NOT NULL,
                    justificativa_adimplencia TEXT NULL,
                    atualizado_em DATETIME NULL,
                    UNIQUE (aluno_matricula, periodo_letivo_id),
                    FOREIGN KEY (aluno_matricula) REFERENCES Aluno (matricula)
                        ON DELETE RESTRICT ON UPDATE CASCADE,
                    FOREIGN KEY (periodo_letivo_id) REFERENCES PeriodoLetivo (id_periodo)
                        ON DELETE RESTRICT ON UPDATE CASCADE
                );

                CREATE TABLE IF NOT EXISTS BolsaDesconto (
                    id_beneficio INTEGER PRIMARY KEY AUTOINCREMENT,
                    contrato_id INTEGER NOT NULL,
                    tipo_beneficio VARCHAR(40) NOT NULL,
                    percentual_desconto DECIMAL(5,2) NOT NULL
                        CHECK (percentual_desconto >= 0.00 AND percentual_desconto <= 100.00),
                    ativo INTEGER NOT NULL DEFAULT 1,
                    descricao VARCHAR(200) NULL,
                    justificativa VARCHAR(255) NULL,
                    criado_em DATETIME NULL,
                    atualizado_em DATETIME NULL,
                    desativado_em DATETIME NULL,
                    FOREIGN KEY (contrato_id) REFERENCES ContratoFinanceiro (id_contrato)
                        ON DELETE CASCADE ON UPDATE CASCADE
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
                    FOREIGN KEY (contrato_id) REFERENCES ContratoFinanceiro (id_contrato)
                        ON DELETE RESTRICT ON UPDATE CASCADE
                );

                CREATE TABLE IF NOT EXISTS PagamentoConciliacao (
                    id_pagamento INTEGER PRIMARY KEY AUTOINCREMENT,
                    cobranca_id INTEGER NOT NULL,
                    identificador_transacao VARCHAR(64) NOT NULL UNIQUE,
                    meio_pagamento VARCHAR(20) NOT NULL,
                    valor_pago DECIMAL(10,2) NOT NULL,
                    data_pagamento DATETIME NOT NULL,
                    conciliado_automaticamente INTEGER NOT NULL DEFAULT 1,
                    FOREIGN KEY (cobranca_id) REFERENCES CobrancaMensalidade (id_cobranca)
                        ON DELETE RESTRICT ON UPDATE CASCADE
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
                    FOREIGN KEY (usuario_id) REFERENCES Usuario (id_usuario)
                        ON DELETE SET NULL ON UPDATE CASCADE
                );

                CREATE TRIGGER IF NOT EXISTS trg_fin_log_auditoria_no_update
                BEFORE UPDATE ON LogAuditoriaSistema
                BEGIN
                    SELECT RAISE(ABORT, 'Trilha de auditoria e imutavel: UPDATE proibido.');
                END;

                CREATE TRIGGER IF NOT EXISTS trg_fin_log_auditoria_no_delete
                BEFORE DELETE ON LogAuditoriaSistema
                BEGIN
                    SELECT RAISE(ABORT, 'Trilha de auditoria e imutavel: DELETE proibido.');
                END;

                CREATE INDEX IF NOT EXISTS idx_fin_contrato_aluno
                    ON ContratoFinanceiro (aluno_matricula);
                CREATE INDEX IF NOT EXISTS idx_fin_contrato_periodo_situacao
                    ON ContratoFinanceiro (periodo_letivo_id, situacao_adimplencia);
                CREATE INDEX IF NOT EXISTS idx_fin_bolsa_contrato_ativo
                    ON BolsaDesconto (contrato_id, ativo);
                CREATE INDEX IF NOT EXISTS idx_fin_bolsa_tipo_ativo
                    ON BolsaDesconto (tipo_beneficio, ativo);
                CREATE INDEX IF NOT EXISTS idx_fin_cobranca_contrato_status_venc
                    ON CobrancaMensalidade (contrato_id, status_cobranca, data_vencimento);
                CREATE INDEX IF NOT EXISTS idx_fin_pagamento_cobranca
                    ON PagamentoConciliacao (cobranca_id);
                CREATE INDEX IF NOT EXISTS idx_fin_auditoria_entidade_data
                    ON LogAuditoriaSistema (entidade_afetada, data_hora);
                """
            )
            self._garantir_colunas_aditivas(
                conn,
                "ContratoFinanceiro",
                [
                    ("justificativa_adimplencia", "TEXT NULL"),
                    ("atualizado_em", "DATETIME NULL"),
                ],
            )
            self._garantir_colunas_aditivas(
                conn,
                "BolsaDesconto",
                [
                    ("descricao", "VARCHAR(200) NULL"),
                    ("justificativa", "VARCHAR(255) NULL"),
                    ("criado_em", "DATETIME NULL"),
                    ("atualizado_em", "DATETIME NULL"),
                    ("desativado_em", "DATETIME NULL"),
                ],
            )
            conn.executemany(
                "INSERT OR IGNORE INTO Perfil (id_perfil, nome_perfil, descricao) VALUES (?, ?, ?)",
                [
                    (1, "Aluno", "Discente autenticado"),
                    (2, "Professor", "Corpo docente"),
                    (3, "Secretaria", "Secretaria acadêmica"),
                    (4, "Financeiro", "Gestão de contratos, adimplência, bolsas e convênios"),
                    (5, "Admin", "Administração geral do sistema"),
                ],
            )

    # -----------------------------------------------------------------------
    # Consultas base de identidade, alunos, períodos e auditoria
    # -----------------------------------------------------------------------

    def buscar_usuario_por_id(self, usuario_id: int) -> Optional[dict[str, Any]]:
        with self._conexao() as conn:
            row = conn.execute(
                """
                SELECT u.id_usuario, u.login, u.perfil_RBAC, u.statusCONTA,
                       p.nome_perfil, a.matricula AS aluno_matricula
                FROM Usuario u
                JOIN Perfil p ON p.id_perfil = u.perfil_RBAC
                LEFT JOIN Aluno a ON a.Usuario_id_usuario = u.id_usuario
                WHERE u.id_usuario = ?
                """,
                (usuario_id,),
            ).fetchone()
            return dict(row) if row else None

    def buscar_aluno_por_matricula(self, matricula: int) -> Optional[dict[str, Any]]:
        """Retorna dados acadêmicos mínimos do aluno (sem CPF, e-mail, telefone ou nascimento)."""
        with self._conexao() as conn:
            row = conn.execute(
                """
                SELECT matricula, Usuario_id_usuario, nome, status_academico
                FROM Aluno
                WHERE matricula = ?
                """,
                (matricula,),
            ).fetchone()
            return dict(row) if row else None

    def buscar_periodo_letivo(
        self,
        *,
        periodo_letivo_id: Optional[int] = None,
        periodo_letivo_codigo: Optional[str] = None,
    ) -> Optional[dict[str, Any]]:
        if periodo_letivo_id is None and periodo_letivo_codigo is None:
            return None
        with self._conexao() as conn:
            if periodo_letivo_id is not None and periodo_letivo_codigo is not None:
                row = conn.execute(
                    """
                    SELECT id_periodo, codigo, ano, semestre, status_periodo
                    FROM PeriodoLetivo
                    WHERE id_periodo = ? AND codigo = ?
                    """,
                    (periodo_letivo_id, periodo_letivo_codigo),
                ).fetchone()
            elif periodo_letivo_id is not None:
                row = conn.execute(
                    """
                    SELECT id_periodo, codigo, ano, semestre, status_periodo
                    FROM PeriodoLetivo
                    WHERE id_periodo = ?
                    """,
                    (periodo_letivo_id,),
                ).fetchone()
            else:
                row = conn.execute(
                    """
                    SELECT id_periodo, codigo, ano, semestre, status_periodo
                    FROM PeriodoLetivo
                    WHERE codigo = ?
                    """,
                    (periodo_letivo_codigo,),
                ).fetchone()
            return dict(row) if row else None

    def registrar_auditoria(
        self,
        *,
        usuario_id: Optional[int],
        acao: str,
        ip_origem: str,
        id_registro_afetado: Optional[str] = None,
        dados_anteriores: Optional[dict[str, Any]] = None,
        dados_novos: Optional[dict[str, Any]] = None,
        entidade_afetada: str = ENTIDADE_AUDITORIA_PADRAO,
    ) -> int:
        with self._conexao() as conn:
            cur = conn.execute(
                """
                INSERT INTO LogAuditoriaSistema (
                    usuario_id, entidade_afetada, id_registro_afetado, acao,
                    dados_anteriores, dados_novos, ip_origem, data_hora
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    usuario_id,
                    entidade_afetada,
                    id_registro_afetado,
                    acao,
                    serializar_auditoria_json(dados_anteriores),
                    serializar_auditoria_json(dados_novos),
                    ip_origem[:45],
                    _agora_iso(),
                ),
            )
            return int(cur.lastrowid)

    def listar_auditoria(
        self,
        *,
        acao: Optional[str] = None,
        usuario_id: Optional[int] = None,
        limite: int = 50,
    ) -> list[dict[str, Any]]:
        clausulas = ["entidade_afetada = ?"]
        params: list[Any] = [ENTIDADE_AUDITORIA_PADRAO]
        if acao:
            clausulas.append("acao = ?")
            params.append(acao.strip().upper())
        if usuario_id is not None:
            clausulas.append("usuario_id = ?")
            params.append(usuario_id)
        params.append(limite)
        sql = f"""
            SELECT id_auditoria, usuario_id, entidade_afetada, id_registro_afetado,
                   acao, dados_anteriores, dados_novos, ip_origem, data_hora
            FROM LogAuditoriaSistema
            WHERE {' AND '.join(clausulas)}
            ORDER BY id_auditoria DESC
            LIMIT ?
        """
        with self._conexao() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    # -----------------------------------------------------------------------
    # US1: Contratos financeiros e cobranças/pagamentos
    # -----------------------------------------------------------------------

    def criar_contrato(
        self,
        *,
        numero_contrato: str,
        aluno_matricula: int,
        periodo_letivo_id: int,
        valor_semestral_bruto: Decimal,
        quantidade_parcelas: int,
        situacao_adimplencia: str,
    ) -> dict[str, Any]:
        agora = _agora_iso()
        with self._conexao() as conn:
            cur = conn.execute(
                """
                INSERT INTO ContratoFinanceiro (
                    numero_contrato, aluno_matricula, periodo_letivo_id,
                    valor_semestral_bruto, quantidade_parcelas, situacao_adimplencia,
                    assinado_em, justificativa_adimplencia, atualizado_em
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?)
                """,
                (
                    numero_contrato,
                    aluno_matricula,
                    periodo_letivo_id,
                    formatar_decimal(valor_semestral_bruto),
                    quantidade_parcelas,
                    situacao_adimplencia,
                    agora,
                    agora,
                ),
            )
            contrato_id = int(cur.lastrowid)
        contrato = self.buscar_contrato_por_id(contrato_id)
        assert contrato is not None
        return contrato

    def buscar_contrato_por_id(self, id_contrato: int) -> Optional[dict[str, Any]]:
        with self._conexao() as conn:
            row = conn.execute(
                """
                SELECT c.id_contrato, c.numero_contrato, c.aluno_matricula,
                       a.nome AS aluno_nome, c.periodo_letivo_id,
                       pl.codigo AS periodo_letivo_codigo,
                       c.valor_semestral_bruto, c.quantidade_parcelas,
                       c.situacao_adimplencia, c.assinado_em,
                       c.justificativa_adimplencia, c.atualizado_em
                FROM ContratoFinanceiro c
                JOIN Aluno a ON a.matricula = c.aluno_matricula
                JOIN PeriodoLetivo pl ON pl.id_periodo = c.periodo_letivo_id
                WHERE c.id_contrato = ?
                """,
                (id_contrato,),
            ).fetchone()
            return dict(row) if row else None

    def buscar_contrato_por_numero(self, numero_contrato: str) -> Optional[dict[str, Any]]:
        with self._conexao() as conn:
            row = conn.execute(
                "SELECT id_contrato, numero_contrato FROM ContratoFinanceiro WHERE numero_contrato = ?",
                (numero_contrato,),
            ).fetchone()
            return dict(row) if row else None

    def buscar_contrato_por_aluno_periodo(
        self, aluno_matricula: int, periodo_letivo_id: int
    ) -> Optional[dict[str, Any]]:
        with self._conexao() as conn:
            row = conn.execute(
                """
                SELECT id_contrato, numero_contrato
                FROM ContratoFinanceiro
                WHERE aluno_matricula = ? AND periodo_letivo_id = ?
                """,
                (aluno_matricula, periodo_letivo_id),
            ).fetchone()
            return dict(row) if row else None

    def listar_contratos(
        self,
        *,
        aluno_matricula: Optional[int] = None,
        periodo_letivo_id: Optional[int] = None,
        periodo_letivo_codigo: Optional[str] = None,
        situacao_adimplencia: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        clausulas: list[str] = []
        params: list[Any] = []
        if aluno_matricula is not None:
            clausulas.append("c.aluno_matricula = ?")
            params.append(aluno_matricula)
        if periodo_letivo_id is not None:
            clausulas.append("c.periodo_letivo_id = ?")
            params.append(periodo_letivo_id)
        if periodo_letivo_codigo is not None:
            clausulas.append("pl.codigo = ?")
            params.append(periodo_letivo_codigo)
        if situacao_adimplencia is not None:
            clausulas.append("UPPER(c.situacao_adimplencia) = ?")
            params.append(situacao_adimplencia.upper())
        where_sql = f"WHERE {' AND '.join(clausulas)}" if clausulas else ""
        sql = f"""
            SELECT c.id_contrato, c.numero_contrato, c.aluno_matricula,
                   a.nome AS aluno_nome, c.periodo_letivo_id,
                   pl.codigo AS periodo_letivo_codigo,
                   c.valor_semestral_bruto, c.quantidade_parcelas,
                   c.situacao_adimplencia, c.assinado_em,
                   c.justificativa_adimplencia, c.atualizado_em
            FROM ContratoFinanceiro c
            JOIN Aluno a ON a.matricula = c.aluno_matricula
            JOIN PeriodoLetivo pl ON pl.id_periodo = c.periodo_letivo_id
            {where_sql}
            ORDER BY pl.ano DESC, pl.semestre DESC, c.id_contrato ASC
        """
        with self._conexao() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def atualizar_contrato(
        self,
        id_contrato: int,
        *,
        valor_semestral_bruto: Optional[Decimal] = None,
        quantidade_parcelas: Optional[int] = None,
        situacao_adimplencia: Optional[str] = None,
        justificativa_adimplencia: Optional[str] = None,
        atualizar_justificativa: bool = False,
    ) -> dict[str, Any]:
        campos: list[str] = []
        params: list[Any] = []
        if valor_semestral_bruto is not None:
            campos.append("valor_semestral_bruto = ?")
            params.append(formatar_decimal(valor_semestral_bruto))
        if quantidade_parcelas is not None:
            campos.append("quantidade_parcelas = ?")
            params.append(quantidade_parcelas)
        if situacao_adimplencia is not None:
            campos.append("situacao_adimplencia = ?")
            params.append(situacao_adimplencia)
        if atualizar_justificativa:
            campos.append("justificativa_adimplencia = ?")
            params.append(justificativa_adimplencia)
        campos.append("atualizado_em = ?")
        params.append(_agora_iso())
        params.append(id_contrato)

        with self._conexao() as conn:
            conn.execute(
                f"UPDATE ContratoFinanceiro SET {', '.join(campos)} WHERE id_contrato = ?",
                params,
            )
        atualizado = self.buscar_contrato_por_id(id_contrato)
        assert atualizado is not None
        return atualizado

    def listar_cobrancas_com_pagamentos_por_contrato(
        self, contrato_id: int
    ) -> list[dict[str, Any]]:
        """Consulta cobranças do contrato com total conciliado, omitindo dados bancários sensíveis."""
        with self._conexao() as conn:
            rows = conn.execute(
                """
                SELECT cm.id_cobranca, cm.contrato_id, cm.numero_parcela, cm.competencia,
                       cm.valor_nominal, cm.valor_desconto, cm.valor_final,
                       cm.data_vencimento, cm.status_cobranca,
                       COALESCE(SUM(pc.valor_pago), 0) AS total_pago
                FROM CobrancaMensalidade cm
                LEFT JOIN PagamentoConciliacao pc ON pc.cobranca_id = cm.id_cobranca
                WHERE cm.contrato_id = ?
                GROUP BY cm.id_cobranca
                ORDER BY cm.numero_parcela ASC
                """,
                (contrato_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    # -----------------------------------------------------------------------
    # US2: Bolsas, descontos e convênios
    # -----------------------------------------------------------------------

    def criar_beneficio(
        self,
        *,
        contrato_id: int,
        tipo_beneficio: str,
        descricao: str,
        percentual_desconto: Decimal,
        justificativa: str,
    ) -> dict[str, Any]:
        agora = _agora_iso()
        with self._conexao() as conn:
            cur = conn.execute(
                """
                INSERT INTO BolsaDesconto (
                    contrato_id, tipo_beneficio, percentual_desconto, ativo,
                    descricao, justificativa, criado_em, atualizado_em, desativado_em
                )
                VALUES (?, ?, ?, 1, ?, ?, ?, ?, NULL)
                """,
                (
                    contrato_id,
                    tipo_beneficio,
                    formatar_decimal(percentual_desconto),
                    descricao,
                    justificativa,
                    agora,
                    agora,
                ),
            )
            beneficio_id = int(cur.lastrowid)
        criado = self.buscar_beneficio_por_id(beneficio_id)
        assert criado is not None
        return criado

    def buscar_beneficio_por_id(self, id_beneficio: int) -> Optional[dict[str, Any]]:
        with self._conexao() as conn:
            row = conn.execute(
                """
                SELECT id_beneficio, contrato_id, tipo_beneficio, percentual_desconto,
                       ativo, descricao, justificativa, criado_em, atualizado_em, desativado_em
                FROM BolsaDesconto
                WHERE id_beneficio = ?
                """,
                (id_beneficio,),
            ).fetchone()
            return dict(row) if row else None

    def listar_beneficios_por_contrato(
        self,
        contrato_id: int,
        *,
        apenas_ativos: bool = False,
        tipo_beneficio: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        clausulas = ["contrato_id = ?"]
        params: list[Any] = [contrato_id]
        if apenas_ativos:
            clausulas.append("ativo = 1")
        if tipo_beneficio is not None:
            clausulas.append("UPPER(tipo_beneficio) = ?")
            params.append(tipo_beneficio.upper())
        sql = f"""
            SELECT id_beneficio, contrato_id, tipo_beneficio, percentual_desconto,
                   ativo, descricao, justificativa, criado_em, atualizado_em, desativado_em
            FROM BolsaDesconto
            WHERE {' AND '.join(clausulas)}
            ORDER BY ativo DESC, id_beneficio ASC
        """
        with self._conexao() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def listar_beneficios_por_contratos(
        self, contrato_ids: list[int], *, tipo_beneficio: Optional[str] = None
    ) -> dict[int, list[dict[str, Any]]]:
        if not contrato_ids:
            return {}
        placeholders = ", ".join("?" for _ in contrato_ids)
        clausulas = [f"contrato_id IN ({placeholders})"]
        params: list[Any] = list(contrato_ids)
        if tipo_beneficio is not None:
            clausulas.append("UPPER(tipo_beneficio) = ?")
            params.append(tipo_beneficio.upper())
        sql = f"""
            SELECT id_beneficio, contrato_id, tipo_beneficio, percentual_desconto,
                   ativo, descricao, justificativa, criado_em, atualizado_em, desativado_em
            FROM BolsaDesconto
            WHERE {' AND '.join(clausulas)}
            ORDER BY contrato_id ASC, ativo DESC, id_beneficio ASC
        """
        agrupado: dict[int, list[dict[str, Any]]] = {cid: [] for cid in contrato_ids}
        with self._conexao() as conn:
            for row in conn.execute(sql, params).fetchall():
                item = dict(row)
                agrupado.setdefault(int(item["contrato_id"]), []).append(item)
        return agrupado

    def atualizar_beneficio(
        self,
        id_beneficio: int,
        *,
        tipo_beneficio: Optional[str] = None,
        descricao: Optional[str] = None,
        percentual_desconto: Optional[Decimal] = None,
        justificativa: str,
    ) -> dict[str, Any]:
        campos: list[str] = []
        params: list[Any] = []
        if tipo_beneficio is not None:
            campos.append("tipo_beneficio = ?")
            params.append(tipo_beneficio)
        if descricao is not None:
            campos.append("descricao = ?")
            params.append(descricao)
        if percentual_desconto is not None:
            campos.append("percentual_desconto = ?")
            params.append(formatar_decimal(percentual_desconto))
        campos.append("justificativa = ?")
        params.append(justificativa)
        campos.append("atualizado_em = ?")
        params.append(_agora_iso())
        params.append(id_beneficio)
        with self._conexao() as conn:
            conn.execute(
                f"UPDATE BolsaDesconto SET {', '.join(campos)} WHERE id_beneficio = ?",
                params,
            )
        atualizado = self.buscar_beneficio_por_id(id_beneficio)
        assert atualizado is not None
        return atualizado

    def desativar_beneficio(self, id_beneficio: int, *, justificativa: str) -> dict[str, Any]:
        agora = _agora_iso()
        with self._conexao() as conn:
            conn.execute(
                """
                UPDATE BolsaDesconto
                SET ativo = 0, justificativa = ?, atualizado_em = ?, desativado_em = ?
                WHERE id_beneficio = ?
                """,
                (justificativa, agora, agora, id_beneficio),
            )
        atualizado = self.buscar_beneficio_por_id(id_beneficio)
        assert atualizado is not None
        return atualizado

    def reativar_beneficio(self, id_beneficio: int, *, justificativa: str) -> dict[str, Any]:
        agora = _agora_iso()
        with self._conexao() as conn:
            conn.execute(
                """
                UPDATE BolsaDesconto
                SET ativo = 1, justificativa = ?, atualizado_em = ?, desativado_em = NULL
                WHERE id_beneficio = ?
                """,
                (justificativa, agora, id_beneficio),
            )
        atualizado = self.buscar_beneficio_por_id(id_beneficio)
        assert atualizado is not None
        return atualizado

    # -----------------------------------------------------------------------
    # US3: Elegibilidade financeira por aluno
    # -----------------------------------------------------------------------

    def listar_contratos_e_cobrancas_por_aluno(
        self, aluno_matricula: int
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Retorna contratos e cobranças do aluno (com total pago) sem colunas bancárias sensíveis."""
        with self._conexao() as conn:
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
                    SELECT cm.id_cobranca, cm.contrato_id, cm.numero_parcela, cm.competencia,
                           cm.valor_final, cm.data_vencimento, cm.status_cobranca,
                           cf.numero_contrato, cf.situacao_adimplencia,
                           COALESCE(SUM(pc.valor_pago), 0) AS total_pago
                    FROM CobrancaMensalidade cm
                    JOIN ContratoFinanceiro cf ON cf.id_contrato = cm.contrato_id
                    LEFT JOIN PagamentoConciliacao pc ON pc.cobranca_id = cm.id_cobranca
                    WHERE cf.aluno_matricula = ?
                    GROUP BY cm.id_cobranca
                    ORDER BY cm.data_vencimento ASC, cm.numero_parcela ASC
                    """,
                    (aluno_matricula,),
                ).fetchall()
            ]
        return contratos, cobrancas


def get_repository() -> AdimplenciaBeneficiosRepository:
    """Fornece a instância compartilhada do repositório respeitando SGA_ADIMPLENCIA_DB_PATH."""
    global _REPOSITORY_INSTANCE
    db_path = os.getenv("SGA_ADIMPLENCIA_DB_PATH") or _DEFAULT_DB_PATH
    if _REPOSITORY_INSTANCE is None or _REPOSITORY_INSTANCE.db_path != db_path:
        _REPOSITORY_INSTANCE = AdimplenciaBeneficiosRepository(db_path=db_path)
    return _REPOSITORY_INSTANCE


def reset_repository_cache() -> None:
    """Limpa o cache global do repositório (utilizado em isolamento de testes)."""
    global _REPOSITORY_INSTANCE
    _REPOSITORY_INSTANCE = None
