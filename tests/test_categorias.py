"""El filtro por categoría no debe arrastrar otras que contengan el mismo texto."""
import sqlite3

import pytest

from domain.sql_postprocessor import use_exact_category_names

CATEGORIAS = ["res", "cerdo", "refrescos"]


def test_res_no_incluye_refrescos():
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE categorias (nombre TEXT)")
    con.executemany("INSERT INTO categorias VALUES (?)", [(c,) for c in CATEGORIAS])
    sql = "SELECT c.nombre FROM categorias c WHERE c.nombre LIKE '%res%' COLLATE NOCASE"

    assert len(con.execute(sql).fetchall()) == 2  # el error: res y refrescos
    assert con.execute(use_exact_category_names(sql, CATEGORIAS)).fetchall() == [("res",)]


@pytest.mark.parametrize("sql, esperado", [
    ("SELECT 1 FROM products p JOIN categorias c ON p.categoria_id = c.id WHERE c.nombre LIKE '%Res%';",
     "SELECT 1 FROM products p JOIN categorias c ON p.categoria_id = c.id WHERE c.nombre = 'res' COLLATE NOCASE;"),
    ("SELECT 1 FROM categorias AS cat WHERE cat.nombre LIKE '%cerdo%' COLLATE NOCASE",
     "SELECT 1 FROM categorias AS cat WHERE cat.nombre = 'cerdo' COLLATE NOCASE"),
    ("SELECT 1 FROM categorias WHERE categorias.nombre LIKE 'res'",
     "SELECT 1 FROM categorias WHERE categorias.nombre = 'res' COLLATE NOCASE"),
])
def test_cambia_like_por_igualdad(sql, esperado):
    assert use_exact_category_names(sql, CATEGORIAS) == esperado


@pytest.mark.parametrize("sql", [
    # búsqueda en el nombre del producto: aquí el LIKE sí es intencional
    "SELECT 1 FROM products p JOIN categorias c ON p.categoria_id = c.id WHERE p.nombre LIKE '%res%'",
    # texto parcial que no es una categoría
    "SELECT 1 FROM categorias c WHERE c.nombre LIKE '%embut%'",
    "SELECT 1 FROM categorias c WHERE c.nombre = 'res'",
])
def test_no_toca_lo_demas(sql):
    assert use_exact_category_names(sql, CATEGORIAS) == sql
