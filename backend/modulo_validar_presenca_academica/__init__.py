"""Módulo de Validação de Presença Acadêmica (SGA-33)."""

try:
    from main import app
    from router import router
    from services import servico_presenca
except ImportError:
    from .main import app
    from .router import router
    from .services import servico_presenca

__all__ = ["app", "router", "servico_presenca"]
