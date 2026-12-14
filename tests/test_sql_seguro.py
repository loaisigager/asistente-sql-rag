"""La primera barrera: solo pasa una consulta de lectura."""
import pytest

from domain.sql_postprocessor import enforce_safe_sql, extract_sql, extract_tables_from_sql


@pytest.mark.parametrize("sql", [
    "SELECT nombre FROM products;",
    "select updated_at, created_at from ventas",            # contiene 'update' y 'create' dentro de otra palabra
    "SELECT * FROM customers WHERE nombre = 'Delete Pérez';",  # la palabra está dentro de un texto
    "WITH t AS (SELECT 1 AS x) SELECT x FROM t;",
])
def test_deja_pasar_lecturas(sql):
    assert enforce_safe_sql(sql) == sql


@pytest.mark.parametrize("sql", [
    "DELETE FROM ventas;",
    "SELECT 1; DROP TABLE ventas;",
    "SELECT 1; ATTACH DATABASE 'x.db' AS x;",
    "PRAGMA table_info(ventas);",
    "UPDATE products SET precio_por_libraventa = 0;",
    "WITH x AS (DELETE FROM ventas RETURNING *) SELECT * FROM x;",
    "INSERT INTO ventas (fecha, total) VALUES ('2025-01-01', 1);",
])
def test_bloquea_escrituras_y_varias_sentencias(sql):
    with pytest.raises(ValueError):
        enforce_safe_sql(sql)


def test_extrae_el_sql_de_una_respuesta_con_markdown():
    texto = "Claro, aquí está:\n```sql\nSELECT nombre FROM products LIMIT 5;\n```\nEspero que sirva."
    assert extract_sql(texto) == "SELECT nombre FROM products LIMIT 5;"


def test_sin_select_no_hay_sql():
    assert extract_sql("No puedo responder eso.") is None


def test_tablas_de_from_y_join():
    sql = "SELECT p.nombre FROM products p JOIN detalle_venta dv ON p.producto_id = dv.producto_id"
    assert sorted(extract_tables_from_sql(sql)) == ["detalle_venta", "products"]
