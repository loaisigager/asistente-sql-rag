"""Servicio de reformulación de preguntas con contexto."""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from chat_langchain import LangChainChat
from langchain_core.messages import HumanMessage, SystemMessage


def reformulate_with_context(question: str, history: list, model: str) -> str:
    """Reformula una pregunta usando el historial de conversación.

    Args:
        question: Pregunta actual del usuario
        history: Historial de conversación (lista de dicts con 'role' y 'content')
        model: Nombre del modelo a usar

    Returns:
        Pregunta reformulada o original si no hay contexto
    """
    if not history:
        print("🔹 Reformulación: Sin historial, retornando pregunta original")
        return question

    try:
        # Construir historial en formato legible
        history_text = "\n".join(
            f"{'Usuario' if m['role'] == 'user' else 'Asistente'}: {m['content']}"
            for m in history[-6:]
        )

        print(f"🔹 Reformulación: Historial ({len(history)} mensajes):")
        for m in history[-3:]:
            print(f"   - {m['role']}: {m['content'][:80]}...")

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

        temp_chat = LangChainChat(model=model, memory_k=2)
        response = temp_chat.llm.invoke(
            [
                SystemMessage(
                    content="Eres un asistente que reformula preguntas SQL con contexto. Devuelve SOLO la pregunta reformulada."
                ),
                HumanMessage(content=prompt),
            ]
        )

        result = response.content if hasattr(response, "content") else response
        result_str = str(result).strip()

        if result_str and result_str != question.strip():
            print(f"🔹 Reformulación: '{question}' → '{result_str}'")
            return result_str
        else:
            print("🔹 Reformulación: Sin cambios, retornando original")
            return question

    except Exception as e:
        print(f"⚠️ No se pudo reformular: {e}")

    return question
