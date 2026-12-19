"""Cada sesión de la interfaz empieza con su propio historial."""
from config import default_state


def test_las_sesiones_no_comparten_historial():
    una, otra = default_state(), default_state()
    una["messages"].append("hola")
    una["sql_conversation_history"].append("hola")

    assert otra["messages"] == []
    assert otra["sql_conversation_history"] == []
    assert default_state()["messages"] == []
