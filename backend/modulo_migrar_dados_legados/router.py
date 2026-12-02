"""Endpoints FastAPI para migração e saneamento de dados legados."""

from fastapi import APIRouter, Depends, HTTPException, status

from .repository import repository
from .schemas import ConferenciaResponse, MigrationBatch, MigrationBatchRequest
from .security import require_migration_role
from .service import execute_migration_batch

router = APIRouter(prefix="/api/v1/migracao-legados", tags=["Migração de Dados Legados"])


@router.post("/executar", response_model=MigrationBatch, status_code=status.HTTP_200_OK)
def executar_migracao(
    payload: MigrationBatchRequest,
    operator_id: str = Depends(require_migration_role),
) -> MigrationBatch:
    """Executa a migração em lote com saneamento, validação referencial e idempotência."""
    return execute_migration_batch(payload, operator_id)


@router.get("/lotes/{batch_id}", response_model=MigrationBatch, status_code=status.HTTP_200_OK)
def consultar_lote(
    batch_id: str,
    _: str = Depends(require_migration_role),
) -> MigrationBatch:
    """Consulta o relatório detalhado e inconsistências de um lote."""
    batch = repository.get_batch(batch_id)
    if batch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lote de migração não encontrado.")
    return batch


@router.get("/conferencia", response_model=ConferenciaResponse, status_code=status.HTTP_200_OK)
def conferencia_pos_migracao(
    _: str = Depends(require_migration_role),
) -> ConferenciaResponse:
    """Retorna os totais consolidados para conferência pós-migração."""
    return repository.get_conferencia()
