"""Chequeos de disponibilidad para Ollama."""

from __future__ import annotations

import requests


def check_ollama_connection(model_name: str) -> tuple[bool, str]:
    """Verifica si Ollama responde y si el modelo esta disponible."""
    try:
        response = requests.get("http://localhost:11434/api/tags", timeout=5)
        if response.status_code == 200:
            models = response.json().get("models", [])
            model_names = [m.get("name", "") for m in models]
            is_cloud = model_name.endswith(":cloud")
            if model_name in model_names or f"{model_name}:latest" in model_names:
                if is_cloud:
                    return True, f"✅ Modelo cloud {model_name} disponible"
                return True, f"✅ Modelo {model_name} disponible"
            return (
                False,
                f"⚠️ Modelo {model_name} no encontrado. Modelos disponibles: {model_names}",
            )
        return False, f"⚠️ Ollama respondió con status {response.status_code}"
    except Exception as e:
        return False, f"❌ Ollama no responde: {e}"
