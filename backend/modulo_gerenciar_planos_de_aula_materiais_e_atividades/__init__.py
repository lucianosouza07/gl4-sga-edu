"""Módulo SGA-34: Gerenciar planos de aula, materiais e atividades."""

try:
    from .repository import PlanosMateriaisRepository, get_repository
    from .router import app, router
    from .service import PlanosMateriaisService
except ImportError:
    from repository import PlanosMateriaisRepository, get_repository
    from router import app, router
    from service import PlanosMateriaisService

__all__ = ["PlanosMateriaisRepository", "PlanosMateriaisService", "app", "get_repository", "router"]
