"""Configuración centralizada de la aplicación."""

import os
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
        "model_name": "openai/gpt-oss-120b",
        "modelfile": None,
        "is_cloud": True,
        "is_groq": True,
        "description": "Groq Cloud - GPT-OSS 120B",
    },
    "cloud-qwen": {
        "model_name": "qwen3-coder-next:cloud",
        "modelfile": None,
        "is_cloud": True,
        "description": "Qwen3 Coder Next Cloud (80B MoE, 3B activos)",
    },
    "cloud-deepseek": {
        "model_name": "deepseek-v3.1:671b-cloud",
        "modelfile": None,
        "is_cloud": True,
        "description": "DeepSeek V3.1 Cloud (671B)",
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
    "selected_model_key": "fast",
    "is_groq_model": False,
    "is_cloud_model": False,
    "langchain_chat": None,
    "chat_model_key": "qwen-cloud",
}

CHAT_MODELS = {
    "qwen-cloud": {
        "name": "Ollama Cloud (qwen3-coder-next:cloud)",
        "model": "qwen3-coder-next:cloud",
        "requires_api_key": False,
    },
    "deepseek-local": {
        "name": "Ollama Local (deepseek-coder-1.7b-instruct)",
        "model": "deepseek-coder-1.7b-instruct",
        "requires_api_key": False,
    },
}
