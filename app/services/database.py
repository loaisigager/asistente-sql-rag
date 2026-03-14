"""Servicio de base de datos SQLite."""
from contextlib import contextmanager
import sqlite3
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(PROJECT_ROOT, "database", "database.sqlite")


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
    conn = sqlite3.connect(DB_PATH)
    try:
        yield conn
    finally:
        conn.close()


def get_all_tables(cursor):
    """Obtiene todas las tablas de la base de datos."""
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    return [row[0] for row in cursor.fetchall()]
