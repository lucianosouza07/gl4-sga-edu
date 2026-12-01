"""Módulo SGA-32: Lançar notas, faltas e diário de classe digital."""

try:
    from .repository import DiarioClasseRepository, get_repository
    from .router import app, router
    from .service import DiarioClasseService
except ImportError:
    from repository import DiarioClasseRepository, get_repository
    from router import app, router
    from service import DiarioClasseService

__all__ = [
    "DiarioClasseRepository",
    "DiarioClasseService",
    "app",
    "get_repository",
    "router",
]
