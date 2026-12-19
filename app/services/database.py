"""Servicio de base de datos SQLite."""

from contextlib import contextmanager
import sqlite3

try:
    from ..config import DB_PATH
except ImportError:  # Streamlit importa services como paquete principal
    from config import DB_PATH


@contextmanager
def get_connection():
    """Context manager para conexión SQLite.

    Garantiza que la conexión se cierre siempre,
    evitando corrupción de datos entre reruns de Streamlit.

    Uso:
        with get_connection() as conn:
            cursor = conn.cursor()
            # ... operaciones
        # Conexión se cierra automáticamente
    """
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        yield conn
    finally:
        conn.close()


def get_all_tables(cursor):
    """Obtiene todas las tablas de la base de datos."""
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    return [row[0] for row in cursor.fetchall()]
