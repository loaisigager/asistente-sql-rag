from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import sys
import os

# Agregar directorios al path para que funcionen los imports
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
app_dir = os.path.dirname(os.path.abspath(__file__))

# Asegurar que el path raíz y app estén disponibles
for p in [project_root, app_dir]:
    if p not in sys.path:
        sys.path.insert(0, p)


def setup_routes(app: FastAPI):
    """Setup routes lazily para evitar carga de RAG al inicio."""
    from .api.routes import router as api_router

    app.include_router(api_router)


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("🚀 Iniciando SQL API Server...")
    print(
        "📊 Base de datos: /home/germanl/Code/sqlitequery-project/database/database.sqlite"
    )
    print(
        "📚 Tablas disponibles: ventas, detalle_venta, products, categorias, inventories"
    )
    print("⚡ RAG se carga bajo demanda (lazy load)")

    # Setup routes lazily
    setup_routes(app)

    yield
    print("🛑 Servidor detenido")


app = FastAPI(
    title="SQL Query Assistant API",
    description="API REST para generación y validación de consultas SQL usando LLM + RAG",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root():
    return {
        "message": "SQL Query Assistant API",
        "docs": "/docs",
        "redoc": "/redoc",
        "version": "1.0.0",
    }


@app.get("/health")
async def health_check():
    return {"status": "healthy"}
