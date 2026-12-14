"""La base de demostración: sintética, consistente y reproducible."""
import sqlite3

import pytest

from crear_bd_demo import crear


@pytest.fixture(scope="module")
def bd(tmp_path_factory):
    ruta = tmp_path_factory.mktemp("bd") / "demo.sqlite"
    cuenta = crear(ruta, semilla=7)
    return ruta, cuenta


def test_tiene_datos_en_todas_las_tablas(bd):
    _, cuenta = bd
    assert all(n > 0 for n in cuenta.values()), cuenta


def test_total_de_cada_venta_es_la_suma_de_sus_lineas(bd):
    ruta, _ = bd
    con = sqlite3.connect(ruta)
    dif = con.execute("""
        SELECT COUNT(*) FROM ventas v
        JOIN (SELECT venta_id, SUM(cantidad * precio_unitario) AS s FROM detalle_venta GROUP BY venta_id) d
          ON d.venta_id = v.id
        WHERE ABS(v.total - d.s) > 0.05""").fetchone()[0]
    assert dif == 0


def test_ningun_lote_queda_negativo_y_ninguna_venta_es_anterior_a_su_lote(bd):
    ruta, _ = bd
    con = sqlite3.connect(ruta)
    assert con.execute("SELECT COUNT(*) FROM inventories WHERE existencia < 0").fetchone()[0] == 0
    assert con.execute("""
        SELECT COUNT(*) FROM detalle_venta d JOIN ventas v ON v.id = d.venta_id
        JOIN inventories i ON i.id = d.inventory_id WHERE v.fecha < i.fecha_compra""").fetchone()[0] == 0


def test_misma_semilla_misma_base(tmp_path):
    a, b = tmp_path / "a.sqlite", tmp_path / "b.sqlite"
    crear(a, 3); crear(b, 3)
    q = "SELECT COUNT(*), ROUND(SUM(total), 2) FROM ventas"
    assert sqlite3.connect(a).execute(q).fetchone() == sqlite3.connect(b).execute(q).fetchone()


def test_la_conexion_de_solo_lectura_rechaza_escrituras(bd):
    ruta, _ = bd
    con = sqlite3.connect(f"file:{ruta}?mode=ro", uri=True)
    with pytest.raises(sqlite3.OperationalError):
        con.execute("DELETE FROM ventas")
