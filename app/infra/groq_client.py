"""Acceso a Groq: clave y llamada de chat compartidas por la app."""

import os
from typing import Any

GROQ_CONFIG_PATH = os.path.expanduser("~/.groq_config")


def load_groq_api_key() -> str | None:
    """Lee la clave de GROQ_API_KEY o, si no está, de ~/.groq_config."""
    api_key = os.environ.get("GROQ_API_KEY")
    if api_key:
        return api_key
    try:
        with open(GROQ_CONFIG_PATH, "r") as f:
            return f.read().strip() or None
    except OSError:
        return None


def save_groq_api_key(api_key: str) -> bool:
    try:
        with open(GROQ_CONFIG_PATH, "w") as f:
            f.write(api_key.strip())
        os.chmod(GROQ_CONFIG_PATH, 0o600)
        print(f"✅ API key guardada en {GROQ_CONFIG_PATH}")
        return True
    except OSError as e:
        print(f"❌ Error guardando API key: {e}")
        return False


def groq_chat(
    messages: list[dict[str, str]],
    model: str,
    max_tokens: int = 800,
    client: Any = None,
) -> str:
    """Envía los mensajes a Groq y devuelve el texto de la respuesta."""
    if client is None:
        api_key = load_groq_api_key()
        if not api_key:
            raise RuntimeError("GROQ_API_KEY no configurada")
        from groq import Groq

        client = Groq(api_key=api_key)
    completion = client.chat.completions.create(
        model=model, messages=messages, temperature=0.1, max_tokens=max_tokens
    )
    return (completion.choices[0].message.content or "").strip()
