"""Servicio de base de datos SQLite."""
from contextlib import contextmanager
import sqlite3

DB_PATH = "/home/germanl/Code/sqlitequery-project/database/database.sqlite"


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
