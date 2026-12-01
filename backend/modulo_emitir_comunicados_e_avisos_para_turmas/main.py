from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

try:
    from router import router
except ImportError:
    from .router import router

app = FastAPI(
    title="SGA-Edu | Emissão de Comunicados e Avisos para Turmas",
    version="0.1.0",
    description=(
        "API para emissão direcionada, consulta ordenada, busca textual, edição, "
        "remoção lógica e trilha de auditoria de comunicados e avisos para turmas no SGA-Edu."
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
    """Healthcheck do módulo de Emissão de Comunicados e Avisos para Turmas."""
    return {
        "status": "API de Comunicados e Avisos para Turmas rodando",
        "modulo": "SGA-35",
        "docs": "/docs",
    }
