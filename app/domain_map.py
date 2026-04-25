# -*- coding: utf-8 -*-

"""
Este archivo contiene el mapeo de conocimiento del dominio de la base de datos.
Conecta conceptos en lenguaje natural (español) con los nombres de las tablas
reales de la base de datos.
"""

DOMAIN_MAP = {
    # --- Conceptos Principales ---
    "producto": {
        "table": "products",
        "tables": ["products", "detalle_venta"],
        "description": "Catálogo de productos (ej. nombre, descripción, precio).",
    },
    "inventario": {
        "table": "inventories",
        "tables": ["inventories", "products"],
        "description": "Registro de compras, costos y existencias de productos.",
    },
    "venta": {
        "table": "ventas",
        "tables": ["ventas", "detalle_venta", "products"],
        "description": "Cabecera de las transacciones de venta (ej. fecha, total).",
    },
    "categoria": {
        "table": "categorias",
        "tables": ["categorias", "products"],
        "description": "Clasificación de los productos (ej. carnes, lácteos).",
    },
    # --- Sinónimos y Palabras Clave Derivadas ---
    # Para 'products'
    "productos": {"table": "products", "tables": ["products", "detalle_venta"]},
    "articulo": {"table": "products", "tables": ["products", "detalle_venta"]},
    "artículos": {"table": "products", "tables": ["products", "detalle_venta"]},
    # Para 'inventories' (compras/proveedores)
    "inventarios": {"table": "inventories"},
    "existencia": {"table": "inventories"},
    "existencias": {"table": "inventories"},
    "stock": {"table": "inventories"},
    "compra": {"table": "inventories"},
    "compras": {"table": "inventories"},
    "proveedores": {"table": "inventories"},
    "proveedor": {"table": "inventories"},
    "abastecen": {"table": "inventories"},
    "comprado": {"table": "inventories"},
    "comprada": {"table": "inventories"},
    "historial": {"table": "inventories"},
    "factura": {"table": "inventories"},
    "costo": {"table": "inventories"},
    "costos": {"table": "inventories"},
    # Para 'ventas' y 'detalle_venta'
    "ventas": {"table": "ventas", "tables": ["ventas", "detalle_venta"]},
    "vendido": {"table": "ventas", "tables": ["ventas", "detalle_venta", "products"]},
    "vendidos": {"table": "ventas", "tables": ["ventas", "detalle_venta", "products"]},
    "vendi": {"table": "ventas", "tables": ["ventas", "detalle_venta", "products"]},
    "facturado": {"table": "ventas"},
    "facturación": {"table": "ventas"},
    "transaccion": {"table": "ventas"},
    "ingresos": {"table": "ventas"},
    "ganancia": {"table": "ventas"},
    "ganancias": {"table": "ventas"},
    "total": {"table": "ventas"},
    # Productos más/menos vendidos
    "mas vendido": {"table": "detalle_venta", "tables": ["detalle_venta", "products"]},
    "mas vendidos": {"table": "detalle_venta", "tables": ["detalle_venta", "products"]},
    "mas vendio": {"table": "detalle_venta", "tables": ["detalle_venta", "products"]},
    "mejor vendido": {
        "table": "detalle_venta",
        "tables": ["detalle_venta", "products"],
    },
    "mejores vendidos": {
        "table": "detalle_venta",
        "tables": ["detalle_venta", "products"],
    },
    "top ventas": {"table": "detalle_venta", "tables": ["detalle_venta", "products"]},
    "top productos": {
        "table": "detalle_venta",
        "tables": ["detalle_venta", "products"],
    },
    "ranking": {"table": "detalle_venta", "tables": ["detalle_venta", "products"]},
    # Para 'categorias'
    "categorías": {"table": "categorias"},
    "categorias": {"table": "categorias"},
    "tipo de producto": {"table": "categorias"},
    "clasificacion": {"table": "categorias"},
    # Conceptos de agrupación temporal
    "mensual": {"table": "ventas"},
    "mensuales": {"table": "ventas"},
    "por mes": {"table": "ventas"},
    "diario": {"table": "ventas"},
    "diarias": {"table": "ventas"},
    "semanal": {"table": "ventas"},
    "semanales": {"table": "ventas"},
    "anual": {"table": "ventas"},
    "anuales": {"table": "ventas"},
}
