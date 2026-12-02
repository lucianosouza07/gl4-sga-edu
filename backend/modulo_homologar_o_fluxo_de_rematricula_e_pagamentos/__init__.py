"""Módulo SGA-42: Homologar o fluxo de rematrícula e pagamentos."""

try:
    from .repository import HomologacaoRepository, get_repository
    from .router import app, router
    from .service import HomologacaoService
except ImportError:
    from repository import HomologacaoRepository, get_repository
    from router import app, router
    from service import HomologacaoService

__all__ = ["HomologacaoRepository", "HomologacaoService", "app", "get_repository", "router"]
