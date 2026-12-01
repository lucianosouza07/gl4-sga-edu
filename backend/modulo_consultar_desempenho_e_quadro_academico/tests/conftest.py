from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from ..repository import DesempenhoRepository
from ..router import get_repository, router
from ..schemas import DesempenhoDisciplina, SituacaoDisciplina


@pytest.fixture
def sample_repository() -> DesempenhoRepository:
    registros = [
        DesempenhoDisciplina(
            estudante_id="alu-1",
            periodo_letivo="2026.1",
            disciplina_id="MAT101",
            disciplina_nome="Cálculo I",
            carga_horaria=60,
            notas=[8.0, 9.0],
            faltas=2,
            media_final=8.5,
            frequencia_percentual=95.0,
            situacao=SituacaoDisciplina.APROVADO,
            validado=True,
        ),
        DesempenhoDisciplina(
            estudante_id="alu-1",
            periodo_letivo="2026.1",
            disciplina_id="COMP102",
            disciplina_nome="Algoritmos",
            carga_horaria=40,
            notas=[7.0, 7.0],
            faltas=4,
            media_final=7.0,
            frequencia_percentual=90.0,
            situacao=SituacaoDisciplina.APROVADO,
            validado=True,
        ),
        DesempenhoDisciplina(
            estudante_id="alu-1",
            periodo_letivo="2026.2",
            disciplina_id="COMP201",
            disciplina_nome="Estruturas de Dados",
            carga_horaria=60,
            notas=[6.0],
            faltas=0,
            media_final=6.0,
            frequencia_percentual=100.0,
            situacao=SituacaoDisciplina.CURSANDO,
            validado=True,
        ),
        DesempenhoDisciplina(
            estudante_id="alu-1",
            periodo_letivo="2026.2",
            disciplina_id="COMP999",
            disciplina_nome="Disciplina Pendente",
            carga_horaria=40,
            notas=[10.0],
            faltas=0,
            media_final=10.0,
            frequencia_percentual=100.0,
            situacao=SituacaoDisciplina.APROVADO,
            validado=False,
        ),
    ]
    repo = DesempenhoRepository(registros=registros)
    repo.definir_vinculos_docente("doc-1", ["alu-1"])
    return repo


@pytest.fixture
def client(sample_repository: DesempenhoRepository) -> TestClient:
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_repository] = lambda: sample_repository
    return TestClient(app)
