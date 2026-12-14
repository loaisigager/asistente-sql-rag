"""El endpoint /sql/execute usa DatabaseManager: aunque se salte la validación, no puede escribir."""
import importlib
import os
import sqlite3
import sys

import pytest

from conftest import RAIZ
from crear_bd_demo import crear


@pytest.fixture(scope="module")
def gestor(tmp_path_factory):
    ruta = tmp_path_factory.mktemp("api") / "demo.sqlite"
    crear(ruta, semilla=5)
    os.environ["ASISTENTE_SQL_DB"] = str(ruta)
    if str(RAIZ) not in sys.path:
        sys.path.insert(0, str(RAIZ))
    modulo = importlib.import_module("app.services.sql_validator")
    return modulo.DatabaseManager(str(ruta)), ruta


def test_lee(gestor):
    db, _ = gestor
    ok, columnas, filas, n, _ = db.execute_sql("SELECT COUNT(*) AS n FROM ventas")
    assert ok and columnas == ["n"] and filas[0]["n"] > 0


@pytest.mark.parametrize("sql", ["DELETE FROM ventas", "DROP TABLE ventas", "UPDATE ventas SET total = 0"])
def test_no_escribe(gestor, sql):
    db, ruta = gestor
    antes = sqlite3.connect(ruta).execute("SELECT COUNT(*), SUM(total) FROM ventas").fetchone()
    ok, *_ = db.execute_sql(sql)
    assert ok is False
    assert sqlite3.connect(ruta).execute("SELECT COUNT(*), SUM(total) FROM ventas").fetchone() == antes
