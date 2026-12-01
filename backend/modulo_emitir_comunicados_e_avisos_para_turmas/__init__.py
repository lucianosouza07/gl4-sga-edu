"""Módulo de Emissão de Comunicados e Avisos para Turmas (SGA-35)."""

try:
    from main import app
    from router import router
    from services import servico_comunicados
except ImportError:
    from .main import app
    from .router import router
    from .services import servico_comunicados

__all__ = ["app", "router", "servico_comunicados"]
