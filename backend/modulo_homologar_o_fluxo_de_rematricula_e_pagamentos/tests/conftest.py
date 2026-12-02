"""Fixtures isoladas para testes de Homologação Rematrícula + Pagamentos (SGA-42)."""

from pathlib import Path
from typing import Any
from fastapi.testclient import TestClient
import pytest

try:
    from ..repository import HomologacaoRepository, get_repository
    from ..router import app
    from ..security import criar_token_sessao
except ImportError:
    from repository import HomologacaoRepository, get_repository
    from router import app
    from security import criar_token_sessao


def _popular_usuarios(repo: HomologacaoRepository) -> dict[str, Any]:
    conn = repo._conectar()
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.executemany(
            "INSERT INTO Usuario (id_usuario, login, senha_hash, perfil_RBAC, statusCONTA) VALUES (?, ?, '$2b$12$hash', ?, ?)",
            [
                (101, "aluno@sga.edu", 1, 1),
                (201, "prof@sga.edu", 2, 1),
                (301, "sec@sga.edu", 3, 1),
                (401, "fin@sga.edu", 4, 1),
                (501, "admin@sga.edu", 5, 1),
                (502, "inativo@sga.edu", 3, 0),
            ],
        )
        conn.execute("COMMIT")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()

    return {
        "tokens": {
            "aluno": criar_token_sessao(101, 1),
            "professor": criar_token_sessao(201, 2),
            "secretaria": criar_token_sessao(301, 3),
            "financeiro": criar_token_sessao(401, 4),
            "admin": criar_token_sessao(501, 5),
            "inativo": criar_token_sessao(502, 3),
            "expirado": criar_token_sessao(301, 3, ttl_segundos=-10),
        }
    }


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def contexto(tmp_path: Path) -> dict[str, Any]:
    repo = HomologacaoRepository(str(tmp_path / "test_homologacao.db"))
    dados = _popular_usuarios(repo)
    app.dependency_overrides[get_repository] = lambda: repo
    client = TestClient(app)
    try:
        yield {"client": client, "repo": repo, **dados}
    finally:
        app.dependency_overrides.clear()
