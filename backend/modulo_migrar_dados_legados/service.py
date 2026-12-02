"""Serviço ETL de saneamento, validação referencial e carga idempotente."""

import re
import uuid
from datetime import datetime, timezone

from .audit_service import audit_service
from .repository import repository
from .schemas import (
    BatchTotals,
    LegacyDocenteInput,
    LegacyHistoricoInput,
    LegacyMatrizInput,
    MigrationBatch,
    MigrationBatchRequest,
    MigrationIssue,
)

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _normalize_whitespace(value: str) -> str:
    return " ".join(value.strip().split())


def _normalize_cpf(cpf: str) -> str:
    return re.sub(r"\D", "", cpf)


def _normalize_code(code: str) -> str:
    return _normalize_whitespace(code).upper()


def _process_docentes(
    docentes: list[LegacyDocenteInput], totals: BatchTotals, issues: list[MigrationIssue]
) -> None:
    for item in docentes:
        totals.processed += 1
        cpf = _normalize_cpf(item.cpf)
        nome = _normalize_whitespace(item.nome)
        email = _normalize_whitespace(item.email).lower()
        titulacao = _normalize_code(item.titulacao or "GRADUADO")

        if len(cpf) != 11:
            totals.rejected += 1
            issues.append(
                MigrationIssue(domain="docente", source_id=item.cpf, reason="CPF inválido: deve conter 11 dígitos.")
            )
            continue

        if not nome or not EMAIL_REGEX.match(email):
            totals.rejected += 1
            issues.append(
                MigrationIssue(domain="docente", source_id=cpf, reason="Nome ou e-mail inválido após saneamento.")
            )
            continue

        inserted = repository.save_docente(
            cpf,
            {"cpf": cpf, "nome": nome, "email": email, "titulacao": titulacao},
        )
        if inserted:
            totals.migrated += 1
        else:
            totals.ignored_duplicates += 1


def _process_matrizes(
    matrizes: list[LegacyMatrizInput], totals: BatchTotals, issues: list[MigrationIssue]
) -> None:
    for item in matrizes:
        totals.processed += 1
        codigo_matriz = _normalize_code(item.codigo_matriz)
        curso = _normalize_whitespace(item.curso)
        disciplina_codigo = _normalize_code(item.disciplina_codigo)

        if not codigo_matriz or not curso or not disciplina_codigo:
            totals.rejected += 1
            issues.append(
                MigrationIssue(
                    domain="matriz",
                    source_id=item.codigo_matriz,
                    reason="Campos obrigatórios da matriz ou disciplina ausentes.",
                )
            )
            continue

        inserted = repository.save_matriz(
            codigo_matriz,
            disciplina_codigo,
            {
                "codigo_matriz": codigo_matriz,
                "curso": curso,
                "disciplina_codigo": disciplina_codigo,
                "carga_horaria": item.carga_horaria,
            },
        )
        if inserted:
            totals.migrated += 1
        else:
            totals.ignored_duplicates += 1


def _process_historicos(
    historicos: list[LegacyHistoricoInput], totals: BatchTotals, issues: list[MigrationIssue]
) -> None:
    for item in historicos:
        totals.processed += 1
        matricula = _normalize_code(item.matricula_aluno)
        codigo_matriz = _normalize_code(item.codigo_matriz)
        codigo_disciplina = _normalize_code(item.codigo_disciplina)
        periodo = _normalize_code(item.periodo_letivo)

        if not repository.has_matriz_disciplina(codigo_matriz, codigo_disciplina):
            totals.rejected += 1
            issues.append(
                MigrationIssue(
                    domain="historico",
                    source_id=f"{matricula}:{codigo_disciplina}:{periodo}",
                    reason=f"Quebra de integridade referencial: matriz '{codigo_matriz}' ou disciplina '{codigo_disciplina}' inexistente.",
                )
            )
            continue

        inserted = repository.save_historico(
            matricula,
            codigo_disciplina,
            periodo,
            {
                "matricula_aluno": matricula,
                "codigo_matriz": codigo_matriz,
                "codigo_disciplina": codigo_disciplina,
                "periodo_letivo": periodo,
                "nota_final": item.nota_final,
                "situacao": item.situacao,
            },
        )
        if inserted:
            totals.migrated += 1
        else:
            totals.ignored_duplicates += 1


def execute_migration_batch(payload: MigrationBatchRequest, operator_id: str) -> MigrationBatch:
    """Executa o pipeline ETL ordenado e registra lote e auditoria."""
    started_at = datetime.now(timezone.utc)
    batch_id = str(uuid.uuid4())
    totals = BatchTotals()
    issues: list[MigrationIssue] = []

    _process_docentes(payload.docentes, totals, issues)
    _process_matrizes(payload.matrizes, totals, issues)
    _process_historicos(payload.historicos, totals, issues)

    finished_at = datetime.now(timezone.utc)
    if totals.processed == 0:
        status = "EMPTY"
    elif totals.rejected > 0:
        status = "COMPLETED_WITH_ISSUES"
    else:
        status = "COMPLETED"

    batch = MigrationBatch(
        batch_id=batch_id,
        executed_by=operator_id,
        started_at=started_at,
        finished_at=finished_at,
        status=status,
        totals=totals,
        issues=issues,
    )
    repository.save_batch(batch)
    audit_service.log_event(
        action="MIGRATION_BATCH_EXECUTED",
        actor=operator_id,
        batch_id=batch_id,
        details=totals.model_dump(),
    )
    return batch
