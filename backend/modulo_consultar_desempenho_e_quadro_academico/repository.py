from typing import Dict, List, Optional

from .schemas import DesempenhoDisciplina


class DesempenhoRepository:
    """Repositório em memória para consulta de registros acadêmicos validados."""

    def __init__(self, registros: Optional[List[DesempenhoDisciplina]] = None) -> None:
        self._registros: List[DesempenhoDisciplina] = registros if registros is not None else []
        self._vinculos_docente: Dict[str, List[str]] = {}

    def definir_vinculos_docente(self, docente_id: str, estudantes_ids: List[str]) -> None:
        self._vinculos_docente[docente_id] = estudantes_ids

    def docente_possui_vinculo(self, docente_id: str, estudante_id: str) -> bool:
        return estudante_id in self._vinculos_docente.get(docente_id, [])

    def listar_desempenho_validado(
        self,
        estudante_id: str,
        periodo_letivo: Optional[str] = None,
        disciplina_id: Optional[str] = None,
    ) -> List[DesempenhoDisciplina]:
        resultado = [
            r
            for r in self._registros
            if r.validado
            and r.estudante_id == estudante_id
            and (periodo_letivo is None or r.periodo_letivo == periodo_letivo)
            and (disciplina_id is None or r.disciplina_id == disciplina_id)
        ]
        return resultado
