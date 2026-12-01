"""Módulo SGA-28: Realizar matrícula e rematrícula online."""

try:
    from .repository import MatriculaOnlineRepository, get_repository
    from .router import app, router
    from .service import MatriculaOnlineService
except ImportError:
    from repository import MatriculaOnlineRepository, get_repository
    from router import app, router
    from service import MatriculaOnlineService

__all__ = [
    "MatriculaOnlineRepository",
    "MatriculaOnlineService",
    "app",
    "get_repository",
    "router",
]
