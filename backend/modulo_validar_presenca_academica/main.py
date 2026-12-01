from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

try:
    from router import router
except ImportError:
    from .router import router

app = FastAPI(
    title="SGA-Edu | Validação de Presença Acadêmica",
    version="0.1.0",
    description=(
        "API para validação de presença por aula e turma, apuração automatizada de "
        "frequência com alerta de 25% de faltas, retificação e trilha de auditoria no SGA-Edu."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


@app.get("/")
def raiz():
    """Healthcheck do módulo de Validação de Presença Acadêmica."""
    return {
        "status": "API de Validação de Presença Acadêmica rodando",
        "modulo": "SGA-33",
        "docs": "/docs",
    }
