"""Servicio de reformulación de preguntas con contexto."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from chat_langchain import LangChainChat
from langchain_core.messages import HumanMessage, SystemMessage


def reformulate_with_context(
    question: str, 
    history: list, 
    model: str
) -> str:
    """Reformula una pregunta usando el historial de conversación.
    
    Args:
        question: Pregunta actual del usuario
        history: Historial de conversación (lista de dicts con 'role' y 'content')
        model: Nombre del modelo a usar
    
    Returns:
        Pregunta reformulada o original si no hay contexto
    """
    if not history:
        return question

    try:
        history_text = "\n".join(
            f"{'Usuario' if m['role'] == 'user' else 'Asistente'}: {m['content']}"
            for m in history[-6:]
        )

        prompt = f"""Historial:
{history_text}

Pregunta actual: {question}

Reformula la pregunta para que sea autocontenida. Solo devuelve la pregunta reformulada."""

        temp_chat = LangChainChat(model=model, memory_k=2)
        response = temp_chat.llm.invoke([
            SystemMessage(content="Reformula preguntas SQL con contexto."),
            HumanMessage(content=prompt),
        ])

        result = response.content if hasattr(response, 'content') else str(response)

        if result.strip() and result.strip() != question:
            print(f"🔹 Reformulada: {question} → {result.strip()}")
            return result.strip()

    except Exception as e:
        print(f"⚠️ No se pudo reformular: {e}")

    return question
