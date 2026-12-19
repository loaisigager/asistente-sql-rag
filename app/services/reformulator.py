"""Servicio de reformulación de preguntas con contexto."""

from typing import Any

try:
    from ..config import REFORMULATOR_MODEL
    from ..infra.groq_client import groq_chat
except ImportError:  # Streamlit importa services como paquete principal
    from config import REFORMULATOR_MODEL
    from infra.groq_client import groq_chat


class ReformulationError(RuntimeError):
    """El modelo que reescribe las preguntas de seguimiento no respondió."""


def reformulate_with_context(
    question: str,
    history: list,
    model: str = REFORMULATOR_MODEL,
    client: Any = None,
) -> str:
    """Reformula una pregunta usando el historial de conversación.

    Args:
        question: Pregunta actual del usuario
        history: Historial de conversación (lista de dicts con 'role' y 'content')
        model: Modelo de Groq a usar
        client: Cliente de Groq ya creado (para pruebas)

    Returns:
        Pregunta reformulada, o la original si no hay historial

    Raises:
        ReformulationError: si el modelo falla o no devuelve texto
    """
    if not history:
        return question

    history_text = "\n".join(
        f"{'Usuario' if m['role'] == 'user' else 'Asistente'}: {m['content']}"
        for m in history[-6:]
    )

    prompt = f"""Historial de conversación:
{history_text}

Pregunta actual del usuario: {question}

Tu tarea: Reformula la pregunta actual para que sea autocontenida usando el contexto del historial.
Si la pregunta hace referencia a algo anterior (como "ahora", "ese", "el anterior", "esa categoría"), incluye explícitamente a qué se refiere.

Ejemplos:
- Historial: "Ventas de pollo" → Pregunta: "ahora de res" → Reformulada: "Ventas de res"
- Historial: "Productos más vendidos" → Pregunta: "¿y en febrero?" → Reformulada: "Productos más vendidos en febrero"
- Historial: "Proveedor carnes del norte" → Pregunta: "y a avicola la granja" → Reformulada: "Compras al proveedor avicola la granja"

Solo devuelve la pregunta reformulada, sin explicaciones."""

    print(f"🔹 Reformulación: Usando modelo {model}")
    try:
        result = groq_chat(
            [
                {
                    "role": "system",
                    "content": "Eres un asistente que reformula preguntas SQL con contexto. Devuelve SOLO la pregunta reformulada.",
                },
                {"role": "user", "content": prompt},
            ],
            model=model,
            client=client,
        )
    except Exception as e:
        raise ReformulationError(str(e)) from e

    if not result:
        raise ReformulationError("el modelo devolvió una respuesta vacía")
    return result
