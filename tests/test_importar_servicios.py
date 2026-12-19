"""Los servicios cargan igual desde la API (app.services) y desde Streamlit (services)."""
import os
import subprocess
import sys

import pytest

from conftest import RAIZ
from crear_bd_demo import crear


@pytest.mark.parametrize("carpeta, paquete", [(RAIZ, "app.services"), (RAIZ / "app", "services")])
def test_los_servicios_cargan(tmp_path, carpeta, paquete):
    ruta = tmp_path / "demo.sqlite"
    crear(ruta, semilla=3)
    codigo = (
        f"from {paquete}.database import get_connection\n"
        f"from {paquete}.sql_validator import db_manager\n"
        "assert db_manager.execute_sql('SELECT 1 AS n')[0]\n"
        "assert not db_manager.execute_sql('DELETE FROM ventas')[0]\n"
    )
    entorno = {**os.environ, "ASISTENTE_SQL_DB": str(ruta), "PYTHONPATH": str(carpeta)}
    r = subprocess.run([sys.executable, "-c", codigo], cwd=tmp_path, env=entorno, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
