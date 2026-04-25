"""Servicios de contexto de esquema y detección de tablas."""

from __future__ import annotations

import json
from typing import Any

JOIN_GRAPH = {
    "ventas": {"detalle_venta": "ventas.id = detalle_venta.venta_id"},
    "detalle_venta": {
        "ventas": "detalle_venta.venta_id = ventas.id",
        "products": "detalle_venta.producto_id = products.producto_id",
    },
    "products": {
        "categorias": "products.categoria_id = categorias.id",
        "inventories": "products.producto_id = inventories.producto_id",
        "detalle_venta": "products.producto_id = detalle_venta.producto_id",
    },
    "categorias": {
        "products": "categorias.id = products.categoria_id",
        "inventories": "categorias.id = inventories.categoria_id",
    },
    "inventories": {
        "products": "inventories.producto_id = products.producto_id",
        "categorias": "inventories.categoria_id = categorias.id",
    },
}


def detect_tables(question: str, all_tables: list[str]) -> list[str]:
    """Detecta tablas según palabras clave de dominio."""
    from domain_map import DOMAIN_MAP

    q = question.lower()
    tables: set[str] = set()

    for keyword, info in DOMAIN_MAP.items():
        if keyword in q:
            tables.add(info["table"])
            if "tables" in info:
                tables.update(info["tables"])

    detected = list(tables)
    return detected if detected else all_tables[:2]


def generate_join_hints(tables: list[str]) -> str:
    """Genera hints de JOIN para las tablas detectadas."""
    hints: list[str] = []
    visited: set[frozenset[str]] = set()
    for table in tables:
        if table in JOIN_GRAPH:
            for target, rule in JOIN_GRAPH[table].items():
                if target in tables:
                    key = frozenset([table, target])
                    if key not in visited:
                        hints.append(rule)
                        visited.add(key)
    return "\n".join(hints)


def get_schema_sql(cursor: Any, tables: list[str]) -> str:
    """Retorna CREATE TABLE compactos para las tablas relevantes."""
    schema = ""
    for table in tables:
        cursor.execute(f"PRAGMA table_info({table})")
        cols = cursor.fetchall()
        cols_fmt = ", ".join([f"{col[1]} {col[2]}" for col in cols])
        schema += f"CREATE TABLE {table} ({cols_fmt});\n"
        cursor.execute(f"PRAGMA foreign_key_list({table})")
        fks = cursor.fetchall()
        for fk in fks:
            schema += f"  FOREIGN KEY ({fk[3]}) REFERENCES {fk[2]}({fk[4]})\n"
        if fks:
            schema += ";\n"
    return schema


def get_schema_json(cursor: Any) -> str:
    """Genera esquema JSON de tablas relevantes de negocio."""
    relevant_tables = [
        "products",
        "inventories",
        "categorias",
        "detalle_venta",
        "ventas",
    ]

    schema: dict[str, dict[str, str]] = {}
    for table in relevant_tables:
        cursor.execute(f"PRAGMA table_info({table})")
        columns = cursor.fetchall()

        cursor.execute(f"PRAGMA foreign_key_list({table})")
        fks = {fk[3]: f"{fk[2]}({fk[4]})" for fk in cursor.fetchall()}

        schema[table] = {}
        for col in columns:
            col_name, col_type = col[1], col[2]
            if col_name in fks:
                col_type += f" REFERENCES {fks[col_name]}"
            schema[table][col_name] = col_type

    return json.dumps(schema, indent=2, ensure_ascii=False)
