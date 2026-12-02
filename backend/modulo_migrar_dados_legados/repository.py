"""Repositório em memória com chaves naturais idempotentes para migração."""

from typing import Any

from .schemas import ConferenciaResponse, MigrationBatch


class MigrationRepository:
    """Armazena docentes, matrizes, históricos e lotes com garantia de idempotência."""

    def __init__(self) -> None:
        self._docentes: dict[str, dict[str, Any]] = {}
        self._matrizes: dict[tuple[str, str], dict[str, Any]] = {}
        self._historicos: dict[tuple[str, str, str], dict[str, Any]] = {}
        self._batches: dict[str, MigrationBatch] = {}

    def save_docente(self, cpf: str, data: dict[str, Any]) -> bool:
        """Persiste docente se CPF ainda não existir; retorna True se inserido."""
        if cpf in self._docentes:
            return False
        self._docentes[cpf] = data
        return True

    def save_matriz(self, codigo_matriz: str, disciplina_codigo: str, data: dict[str, Any]) -> bool:
        """Persiste item de matriz se a chave (codigo_matriz, disciplina_codigo) for nova."""
        key = (codigo_matriz, disciplina_codigo)
        if key in self._matrizes:
            return False
        self._matrizes[key] = data
        return True

    def has_matriz_disciplina(self, codigo_matriz: str, disciplina_codigo: str) -> bool:
        """Verifica se a combinação matriz + disciplina existe na base migrada."""
        return (codigo_matriz, disciplina_codigo) in self._matrizes

    def save_historico(
        self, matricula_aluno: str, codigo_disciplina: str, periodo_letivo: str, data: dict[str, Any]
    ) -> bool:
        """Persiste histórico se a chave (matricula, disciplina, período) for nova."""
        key = (matricula_aluno, codigo_disciplina, periodo_letivo)
        if key in self._historicos:
            return False
        self._historicos[key] = data
        return True

    def save_batch(self, batch: MigrationBatch) -> None:
        """Registra o resultado de um lote de migração."""
        self._batches[batch.batch_id] = batch

    def get_batch(self, batch_id: str) -> MigrationBatch | None:
        """Busca um lote pelo identificador."""
        return self._batches.get(batch_id)

    def get_conferencia(self) -> ConferenciaResponse:
        """Retorna os totais consolidados para conferência pós-migração."""
        return ConferenciaResponse(
            docentes_migrados=len(self._docentes),
            matrizes_migradas=len(self._matrizes),
            historicos_migrados=len(self._historicos),
            total_lotes_executados=len(self._batches),
        )

    def clear(self) -> None:
        """Reinicia o repositório (uso em testes)."""
        self._docentes.clear()
        self._matrizes.clear()
        self._historicos.clear()
        self._batches.clear()


repository = MigrationRepository()
