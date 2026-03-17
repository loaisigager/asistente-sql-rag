from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from .api.routes import router as api_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("🚀 Iniciando SQL API Server...")
    print("📊 Base de datos: /home/germanl/database/databaseuno.sqlite")
    print("📚 Tablas disponibles: ventas, detalle_venta, products, categorias, inventories")
    print("⚠️  RAG initialization disabled for API server")
    yield
    print("🛑 Servidor detenido")


app = FastAPI(
    title="SQL Query Assistant API",
    description="API REST para generación y validación de consultas SQL usando LLM + RAG",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.get("/")
async def root():
    return {
        "message": "SQL Query Assistant API",
        "docs": "/docs",
        "redoc": "/redoc",
        "version": "1.0.0"
    }


@app.get("/health")
async def health_check():
    return {"status": "healthy"}
