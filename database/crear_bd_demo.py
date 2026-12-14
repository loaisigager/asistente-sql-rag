"""Crea la base de datos de demostración (datos sintéticos) en database/database.sqlite.

Uso: python database/crear_bd_demo.py [--salida RUTA] [--semilla 7]

Imita el esquema de una carnicería y distribuidora (categorías, productos, clientes,
ventas, detalle de venta y compras por lote), pero todos los datos son inventados:
nombres, proveedores, precios y cantidades salen de listas y números aleatorios con
semilla fija, así que dos corridas dan la misma base.
"""
from __future__ import annotations

import argparse
import datetime as dt
import pathlib
import random
import sqlite3

ESQUEMA = """
CREATE TABLE categorias (id integer primary key autoincrement not null, nombre varchar not null,
  created_at datetime, updated_at datetime);
CREATE TABLE products (id integer PRIMARY KEY AUTOINCREMENT NOT NULL, producto_id INTEGER NOT NULL UNIQUE,
  nombre varchar NOT NULL, descripcion text, precio_por_libraventa numeric,
  tipo varchar CHECK (tipo IN ('paquete', 'libra', 'unidades')) NOT NULL, categoria_id integer NOT NULL,
  tipo_producto TEXT NOT NULL DEFAULT '0', created_at datetime, updated_at datetime,
  FOREIGN KEY (categoria_id) REFERENCES categorias (id) ON DELETE CASCADE ON UPDATE CASCADE);
CREATE TABLE customers (id integer primary key autoincrement not null, nombre varchar not null,
  direccion varchar, telefono varchar, created_at datetime, updated_at datetime);
CREATE TABLE ventas (id integer primary key autoincrement not null, fecha date not null, total numeric not null,
  created_at datetime, updated_at datetime, customer_id integer,
  payment_method varchar check (payment_method in ('efectivo', 'credito')) not null default 'efectivo',
  foreign key(customer_id) references customers(id) on delete set null);
CREATE TABLE inventories (id integer PRIMARY KEY AUTOINCREMENT NOT NULL, producto_id integer NOT NULL,
  categoria_id INTEGER REFERENCES categorias (id) ON DELETE CASCADE ON UPDATE CASCADE, proveedores varchar,
  factura_compra varchar NOT NULL, fecha_compra date NOT NULL, costo_compra numeric NOT NULL,
  cantidad_libras numeric, cantidad_paquetes NUMERIC, cantidad_unidades NUMERIC DEFAULT (0),
  peso_por_paquete numeric, precio_por_paquete numeric, precio_por_libra numeric, existencia NUMERIC,
  created_at datetime, updated_at datetime,
  FOREIGN KEY (producto_id) REFERENCES products (producto_id) ON DELETE CASCADE ON UPDATE CASCADE);
CREATE TABLE detalle_venta (id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL, venta_id INTEGER NOT NULL,
  producto_id INTEGER NOT NULL, cantidad NUMERIC NOT NULL, precio_unitario NUMERIC NOT NULL,
  pago TEXT CHECK (pago IN ('contado', 'electronico', 'credito')), created_at DATETIME, updated_at DATETIME,
  descuento NUMERIC DEFAULT ('0'), motivo_descuento VARCHAR DEFAULT ('ninguno'), inventory_id INTEGER,
  FOREIGN KEY (producto_id) REFERENCES products (producto_id) ON DELETE CASCADE ON UPDATE CASCADE,
  FOREIGN KEY (venta_id) REFERENCES ventas (id) ON DELETE CASCADE ON UPDATE CASCADE,
  FOREIGN KEY (inventory_id) REFERENCES inventories (id) ON DELETE SET NULL);
CREATE INDEX idx_dv_venta ON detalle_venta (venta_id);
CREATE INDEX idx_dv_producto ON detalle_venta (producto_id);
CREATE INDEX idx_ventas_fecha ON ventas (fecha);
CREATE INDEX idx_inv_producto ON inventories (producto_id);
"""

# categoría -> [(producto, tipo, precio de venta por libra/unidad)]
CATALOGO = {
    "res": [("lomo de res", "libra", 230), ("posta de res", "libra", 150), ("costilla de res", "libra", 95),
            ("carne molida de res", "libra", 120), ("bistec de res", "libra", 165), ("filete de res", "libra", 310),
            ("lengua de res", "libra", 140)],
    "cerdo": [("chuleta de cerdo", "libra", 110), ("costilla de cerdo", "libra", 105), ("lomo de cerdo", "libra", 150),
              ("pierna de cerdo", "libra", 98), ("posta de cerdo", "libra", 115), ("tocino", "libra", 160)],
    "pollo": [("pechuga de pollo", "libra", 78), ("pierna de pollo", "libra", 52), ("alas de pollo", "libra", 70),
              ("pollo entero", "libra", 48), ("muslo de pollo", "libra", 55), ("filete de pollo", "libra", 95)],
    "embutidos": [("salchicha de res", "paquete", 85), ("chorizo parrillero", "paquete", 120),
                  ("jamón de pavo", "paquete", 95), ("mortadela", "paquete", 60), ("salami", "paquete", 110)],
    "botanas": [("chicharrón", "paquete", 45), ("tajaditas de plátano", "paquete", 15), ("maní salado", "paquete", 20)],
    "refrescos": [("gaseosa 12 oz", "unidades", 20), ("gaseosa 2 litros", "unidades", 55), ("agua 600 ml", "unidades", 15),
                  ("jugo de naranja", "unidades", 30)],
    "condimentos": [("sal de ajo", "unidades", 25), ("adobo para carne", "unidades", 40), ("salsa inglesa", "unidades", 45)],
    "congelados": [("hamburguesa de res", "paquete", 130), ("nuggets de pollo", "paquete", 115)],
}
PROVEEDORES = {
    "res": ["carnes del norte", "mercado mayorista"],
    "cerdo": ["carnes del norte", "distribuidora pacifico"],
    "pollo": ["avicola la granja", "mercado mayorista"],
    "embutidos": ["embutidos central", "distribuidora pacifico"],
    "botanas": ["distribuidora pacifico"],
    "refrescos": ["distribuidora pacifico", "mercado mayorista"],
    "condimentos": ["distribuidora pacifico"],
    "congelados": ["embutidos central", "avicola la granja"],
}
NOMBRES = ["Ana", "Luis", "María", "Carlos", "Rosa", "Jorge", "Elena", "Pedro", "Lucía", "Mario", "Sofía", "Raúl",
           "Carmen", "Diego", "Julia", "Andrés", "Teresa", "Óscar", "Paula", "Héctor"]
APELLIDOS = ["López", "Martínez", "García", "Pérez", "Rodríguez", "Sánchez", "Ramírez", "Torres", "Flores", "Rivera",
             "Gómez", "Díaz", "Cruz", "Morales", "Reyes", "Ortiz"]
NEGOCIOS = ["Restaurante El Fogón", "Comedor La Esquina", "Pulpería San José", "Hotel Las Palmas", "Cafetería Central",
            "Asados Don Pepe", "Fritanga La Económica", "Supermercado El Ahorro"]
BARRIOS = ["Altamira", "Bolonia", "Las Colinas", "Linda Vista", "Monseñor Lezcano", "Villa Fontana", "Centro"]

INICIO = dt.date(2024, 1, 1)
FIN = dt.date(2026, 11, 30)


def crear(salida: pathlib.Path, semilla: int) -> dict[str, int]:
    rnd = random.Random(semilla)
    if salida.exists():
        salida.unlink()
    salida.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(salida)
    con.executescript(ESQUEMA)
    ahora = "2026-12-01 00:00:00"

    # categorías y productos
    productos = []  # (producto_id, nombre, tipo, precio, categoria_id, categoria)
    pid = 100100
    for cid, (cat, items) in enumerate(CATALOGO.items(), start=1):
        con.execute("INSERT INTO categorias (id, nombre, created_at, updated_at) VALUES (?, ?, ?, ?)", (cid, cat, ahora, ahora))
        for nombre, tipo, precio in items:
            pid += 1
            con.execute(
                "INSERT INTO products (producto_id, nombre, descripcion, precio_por_libraventa, tipo, categoria_id, "
                "tipo_producto, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, '0', ?, ?)",
                (pid, nombre, f"{nombre} ({cat})", precio, tipo, cid, ahora, ahora))
            productos.append((pid, nombre, tipo, precio, cid, cat))

    # clientes: personas y negocios inventados
    clientes = set()
    while len(clientes) < 34:
        clientes.add(f"{rnd.choice(NOMBRES)} {rnd.choice(APELLIDOS)}")
    clientes = sorted(clientes) + NEGOCIOS
    for nombre in clientes:
        tel = f"+505 0{rnd.randint(100, 999)}-{rnd.randint(1000, 9999)}"  # prefijo 0: no es un número real
        con.execute("INSERT INTO customers (nombre, direccion, telefono, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                    (nombre, f"Barrio {rnd.choice(BARRIOS)}", tel, ahora, ahora))

    # compras por lote: cada producto se compra cada 2 a 5 semanas
    lotes: dict[int, list[list]] = {}  # producto_id -> [[inventory_id, fecha, existencia], ...]
    factura = 1000
    for p_id, nombre, tipo, precio, cid, cat in productos:
        fecha = INICIO + dt.timedelta(days=rnd.randint(0, 10))
        while fecha <= FIN:
            factura += 1
            prov = rnd.choice(PROVEEDORES[cat])
            costo_u = round(precio * rnd.uniform(0.58, 0.72), 2)
            if tipo == "libra":
                cant = float(rnd.choice([50, 60, 80, 100, 120]))
                fila = dict(cantidad_libras=cant, cantidad_paquetes=None, cantidad_unidades=0,
                            precio_por_libra=costo_u, precio_por_paquete=None, peso_por_paquete=None)
            elif tipo == "paquete":
                cant = float(rnd.choice([20, 30, 40]))
                fila = dict(cantidad_libras=None, cantidad_paquetes=cant, cantidad_unidades=0,
                            precio_por_libra=None, precio_por_paquete=costo_u, peso_por_paquete=1.0)
            else:
                cant = float(rnd.choice([24, 48, 72]))
                fila = dict(cantidad_libras=None, cantidad_paquetes=None, cantidad_unidades=cant,
                            precio_por_libra=None, precio_por_paquete=None, peso_por_paquete=None)
            cur = con.execute(
                "INSERT INTO inventories (producto_id, categoria_id, proveedores, factura_compra, fecha_compra, costo_compra, "
                "cantidad_libras, cantidad_paquetes, cantidad_unidades, peso_por_paquete, precio_por_paquete, "
                "precio_por_libra, existencia, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (p_id, cid, prov, f"F-{factura}", fecha.isoformat(), round(cant * costo_u, 2), fila["cantidad_libras"],
                 fila["cantidad_paquetes"], fila["cantidad_unidades"], fila["peso_por_paquete"],
                 fila["precio_por_paquete"], fila["precio_por_libra"], cant, f"{fecha} 08:00:00", f"{fecha} 08:00:00"))
            lotes.setdefault(p_id, []).append([cur.lastrowid, fecha, cant])
            fecha += dt.timedelta(days=rnd.randint(14, 35))

    # ventas: de 3 a 9 por día, con 1 a 4 productos; se descuentan del lote más antiguo con existencia (FIFO)
    n_ventas = 0
    dia = INICIO
    por_id = {p[0]: p for p in productos}
    ids = list(por_id)
    pesos = [3 if por_id[i][5] in ("res", "pollo", "cerdo") else 1 for i in ids]
    while dia <= FIN:
        for _ in range(rnd.randint(3, 9)):
            lineas = []
            for p_id in set(rnd.choices(ids, weights=pesos, k=rnd.randint(1, 4))):
                _, _, tipo, precio, _, _ = por_id[p_id]
                cant = round(rnd.uniform(0.5, 8), 1) if tipo == "libra" else float(rnd.randint(1, 6))
                disponibles = [lt for lt in lotes[p_id] if lt[1] <= dia and lt[2] >= cant]
                if not disponibles:
                    continue
                lote = disponibles[0]
                lote[2] = round(lote[2] - cant, 2)
                lineas.append((p_id, cant, round(precio * rnd.uniform(0.95, 1.05), 2), lote[0]))
            if not lineas:
                continue
            metodo = "credito" if rnd.random() < 0.18 else "efectivo"
            pago = "credito" if metodo == "credito" else ("electronico" if rnd.random() < 0.3 else "contado")
            total = round(sum(c * p for _, c, p, _ in lineas), 2)
            cliente = rnd.randint(1, len(clientes)) if rnd.random() < 0.7 else None
            hora = f"{dia} {rnd.randint(7, 18):02d}:{rnd.randint(0, 59):02d}:{rnd.randint(0, 59):02d}"
            cur = con.execute("INSERT INTO ventas (fecha, total, created_at, updated_at, customer_id, payment_method) "
                              "VALUES (?, ?, ?, ?, ?, ?)", (dia.isoformat(), total, hora, hora, cliente, metodo))
            for p_id, cant, precio, inv in lineas:
                con.execute("INSERT INTO detalle_venta (venta_id, producto_id, cantidad, precio_unitario, pago, created_at, "
                            "updated_at, inventory_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                            (cur.lastrowid, p_id, cant, precio, pago, hora, hora, inv))
            n_ventas += 1
        dia += dt.timedelta(days=1)

    for p_lotes in lotes.values():
        for inv, _, exist in p_lotes:
            con.execute("UPDATE inventories SET existencia = ? WHERE id = ?", (exist, inv))
    con.commit()
    cuenta = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
              for t in ("categorias", "products", "customers", "ventas", "detalle_venta", "inventories")}
    con.close()
    return cuenta


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--salida", default=str(pathlib.Path(__file__).resolve().parent / "database.sqlite"))
    ap.add_argument("--semilla", type=int, default=7)
    a = ap.parse_args()
    cuenta = crear(pathlib.Path(a.salida), a.semilla)
    print(a.salida, cuenta)


if __name__ == "__main__":
    main()
