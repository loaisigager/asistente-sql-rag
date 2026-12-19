"""Contexto de conversación para las preguntas de seguimiento."""

from typing import Any


def last_completed_turn(history: list[dict[str, Any]]) -> tuple[str, str] | None:
    """Devuelve (pregunta, respuesta) del último turno que tuvo respuesta.

    Una pregunta solo se empareja con la respuesta que la sigue. Si un turno
    falló, quedó sin respuesta en el historial y se salta.
    """
    for i in range(len(history) - 1, 0, -1):
        question, answer = history[i - 1], history[i]
        if question["role"] == "user" and answer["role"] == "assistant":
            return question["content"], answer.get("content", "")
    return None


def build_follow_up_context(
    history: list[dict[str, Any]], current_question: str
) -> dict[str, Any] | None:
    """Arma el contexto que recibe el modelo que genera el SQL."""
    turn = last_completed_turn(history)
    if turn is None:
        return None
    previous_question, previous_answer = turn
    return {
        "previous_question": previous_question,
        "previous_answer": previous_answer,
        "current_question": current_question,
        "is_follow_up": True,
    }
