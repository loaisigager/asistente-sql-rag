"""Configuración centralizada de la aplicación."""

import os
from copy import deepcopy
from typing import Any

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.environ.get("ASISTENTE_SQL_DB") or os.path.join(PROJECT_ROOT, "database", "database.sqlite")

PAGE_CONFIG: dict[str, Any] = {
    "page_title": "Asistente SQL",
    "page_icon": "🧠",
    "layout": "wide",
    "initial_sidebar_state": "expanded",
}

USE_RAG = True

# Modelos de Groq: uno genera el SQL y otro reescribe las preguntas de seguimiento
GROQ_MODEL = "openai/gpt-oss-120b"
REFORMULATOR_MODEL = "openai/gpt-oss-120b"

MODEL_PROFILES = {
    "fast": {
        "model_name": "deepseek-coder-1.7b-instruct",
        "modelfile": "modelfiles/deepseek-coder-1.7b.Modelfile",
        "is_cloud": False,
    },
    "stable": {
        "model_name": "deepseek-coder-1.3b-instruct",
        "modelfile": "modelfiles/deepseek-coder-1.3b.Modelfile",
        "is_cloud": False,
    },
    "qwen": {
        "model_name": "qwen-1.7b",
        "modelfile": "modelfiles/qwen-1.7b.Modelfile",
        "is_cloud": False,
    },
    "groq": {
        "model_name": GROQ_MODEL,
        "modelfile": None,
        "is_cloud": True,
        "is_groq": True,
        "groq_model": GROQ_MODEL,
        "description": "Groq Cloud - GPT-OSS 120B",
    },
}

DEFAULTS: dict[str, Any] = {
    "chat_mode": "SQL",
    "messages": [],
    "sql_conversation_history": [],
    "conn": None,
    "use_rag": USE_RAG,
    "prompt_mode": "minimal",
    "groq_configured": False,
    "selected_model_key": "groq",
    "is_groq_model": False,
    "is_cloud_model": False,
    "langchain_chat": None,
    "chat_model_key": "groq",
}


def default_state() -> dict[str, Any]:
    """Estado inicial de una sesión, con sus propias listas.

    Streamlit importa este módulo una sola vez para todas las sesiones: si se
    entregan las listas de DEFAULTS, todas comparten los mismos mensajes.
    """
    return deepcopy(DEFAULTS)
