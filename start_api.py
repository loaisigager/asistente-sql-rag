#!/usr/bin/env python3
"""
Iniciar servidor FastAPI para SQL Query Assistant.

Uso:
    python start_api.py              # Inicia en localhost:8000
    python start_api.py --reload     # Auto-reload para desarrollo
    python start_api.py --host 0.0.0.0 --port 8000
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import uvicorn

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Iniciar SQL API Server")
    parser.add_argument("--host", default="0.0.0.0", help="Host del servidor")
    parser.add_argument("--port", type=int, default=8000, help="Puerto del servidor")
    parser.add_argument("--reload", action="store_true", help="Auto-reload para desarrollo")
    parser.add_argument("--workers", type=int, default=1, help="Número de workers")
    
    args = parser.parse_args()
    
    print(f"🚀 Iniciando SQL API Server en http://{args.host}:{args.port}")
    print(f"📊 Documentación: http://{args.host}:{args.port}/docs")
    print(f"📚 Redoc: http://{args.host}:{args.port}/redoc")
    print(f"🔧 Modo reload: {args.reload}")
    print("=" * 70)
    
    uvicorn.run(
        "app.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        workers=args.workers if args.workers > 1 else None
    )
