"""Módulo de Dashboards Acadêmicos: Notas, frequências e quantidade de alunos (SGA-Edu)."""

try:
    from .router import app, router
except ImportError:
    from router import app, router

__all__ = ["app", "router"]
