"""Constructor de prompts para generación de SQL."""

from __future__ import annotations

import json
from typing import Any, Callable


def build_prompt(
    question: str,
    schema: str,
    join_hints: str,
    examples_text: str,
    params: dict[str, Any],
    cursor: Any = None,
    tables: list[str] | None = None,
    prompt_mode: str = "full",
    sql_context: dict[str, Any] | None = None,
    date_filter_formatter: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    schema_json_builder: Callable[[Any], str] | None = None,
) -> str:
    """Construye el prompt SQL según el modo elegido."""
    date_ctx = (
        date_filter_formatter(params)
        if date_filter_formatter is not None
        else {"detected": False, "start": None, "end": None}
    )

    if (
        prompt_mode == "cloud"
        and cursor is not None
        and schema_json_builder is not None
    ):
        schema_json = schema_json_builder(cursor)
        return f"""Eres un generador de SQL SQLite. Genera SOLO la consulta SQL, nada más.

REGLAS OBLIGATORIAS:
1. NOMBRES DE TABLAS: Copia EXACTAMENTE los nombres del esquema JSON. Ejemplo: inventories (NO inventarios, NO inventario)
2. NOMBRES DE COLUMNAS: Copia EXACTAMENTE los nombres del esquema JSON. Ejemplo: cantidad_libras, proveedores
3. VALORES DE TEXTO: Usa EXACTAMENTE los valores de la pregunta. Ejemplo: 'CARNES DEL NORTE' si dice CARNES DEL NORTE
4. ALIAS: Usa alias descriptivos para columnas calculadas

Esquema de la base de datos:
{schema_json}

Pregunta: {question}
SQL:"""

    strict_rules = """REGLAS:
  1. JOINs: ventas->detalle_venta(venta_id), detalle_venta->products(producto_id)
  2. products.producto_id (NO products.id)
  3. Fecha: ventas.fecha (NO detalle_venta)
  4. Costo: costo_compra/COALESCE(cantidad_libras,cantidad_paquetes,cantidad_unidades)
  5. Top N: ORDER BY col DESC LIMIT N
  6. Años: strftime('%Y',col), texto: COLLATE NOCASE
  7. Stock: inventories.existencia (JOIN products)
  8. Categoría: categorias.nombre = '{valor}' COLLATE NOCASE"""

    date_instruction = ""
    if date_ctx.get("detected"):
        date_instruction = f"\nFiltro fecha: WHERE fecha BETWEEN '{date_ctx['start']}' AND '{date_ctx['end']}'"

    follow_up_prompt_addon = ""
    if sql_context and sql_context.get("is_follow_up"):
        follow_up_prompt_addon = f"""
CONTEXTO DE CONVERSACIÓN:
Pregunta anterior: {sql_context.get('previous_question', '')}
Respuesta anterior (SQL): {sql_context.get('previous_answer', '')}

INSTRUCCIÓN ESPECIAL PARA SEGUIMIENTO:
La pregunta actual es un seguimiento de la pregunta anterior. Usa el SQL de la respuesta anterior como referencia para entender qué tipo de información se está buscando.
Si la pregunta actual parece ser una variación o filtros adicionales de la pregunta anterior, adapta el SQL anterior en consecuencia.
Por ejemplo, si la pregunta anterior era sobre ventas de X y la actual es sobre ventas de Y, cambia los filtros apropiadamente.
Mantén la misma estructura de JOINs y columnas cuando sea lógico hacerlo.
"""

    if (
        prompt_mode in {"minimal", "qwen", "groq"}
        and cursor is not None
        and tables is not None
    ):
        schema_minimal = ""
        for table in tables:
            cursor.execute(f"PRAGMA table_info({table})")
            cols = cursor.fetchall()
            col_names = ", ".join([c[1] for c in cols])
            schema_minimal += f"{table}: {col_names}\n"

        base_rules = [
            "- products.producto_id (NO products.id)",
            "- categorias JOIN products ON products.categoria_id = categorias.id",
            "- strftime('%Y-%m', fecha) para filtrar por mes",
            "- GROUP BY y ORDER BY col DESC LIMIT N para Top N",
        ]
        if prompt_mode in {"qwen", "groq"}:
            base_rules = [
                "- products.producto_id (NO products.id)",
                "- categorias.nombre (nombre de categoría)",
                "- ventas: id, fecha, total",
                "- detalle_venta: venta_id, producto_id, cantidad, precio_unitario",
                "- categorias JOIN products ON products.categoria_id = categorias.id",
                "- JOIN ventas->detalle_venta(venta_id), detalle_venta->products(producto_id)",
                "- strftime('%Y-%m', fecha) para filtrar por mes",
            ]

        return f"""Genera SOLAMENTE la consulta SQL SQLite.

TABLAS: {", ".join(tables)}
{schema_minimal}
REGLAS:
{'\n'.join(base_rules)}

{date_instruction}

{follow_up_prompt_addon if follow_up_prompt_addon else ''}

EXEMPLOS RELEVANTES:
{examples_text if not follow_up_prompt_addon else '(Usando contexto conversacional como prioridad)'}

PARÁMETROS DETECTADOS:
{json.dumps(params, indent=2, ensure_ascii=False) if params else "Ninguno"}

INSTRUCCIONES:
- Genera SOLAMENTE la consulta SQL SQLite válida
- No incluyas explicaciones, solo el SQL
- Usa los nombres exactos de tablas y columnas del esquema
- Aplica los filtros de fecha cuando corresponda
- Sigue el patrón de los ejemplos cuando sea apropiado
- Si no estás seguro, retorna una consulta simple que seleccione de las tablas mencionadas

Pregunta: {question}
SQL:"""

    if prompt_mode == "schema":
        return f"""Genera SOLAMENTE la consulta SQL para responder esta pregunta.

ESQUEMA:
{schema}

JOINS:
{join_hints}

{strict_rules}
{date_instruction}

Pregunta: {question}
SQL:"""

    return f"""Eres un experto en bases de datos SQLite y debes generar una consulta SQL precisa basada en la pregunta proporcionada.

ESQUEMA DE LA BASE DE DATOS:
{schema}

UNIDAS DE TIEMPO:
- Usa strftime('%Y-%m-%d', fecha) para fechas completas
- Usa strftime('%Y-%m', fecha) para agrupar por mes
- Usa strftime('%Y', fecha) para agrupar por año

{date_instruction}

{strict_rules}

{follow_up_prompt_addon if follow_up_prompt_addon else ''}

EXEMPLOS RELEVANTES:
{examples_text if not follow_up_prompt_addon else '(Usando contexto conversacional como prioridad)'}

PARÁMETROS DETECTADOS:
{json.dumps(params, indent=2, ensure_ascii=False) if params else "Ninguno"}

INSTRUCCIONES:
- Genera SOLAMENTE la consulta SQL SQLite válida
- No incluyas explicaciones, solo el SQL
- Usa los nombres exactos de tablas y columnas del esquema
- Aplica los filtros de fecha cuando corresponda
- Sigue el patrón de los ejemplos cuando sea apropiado
- Si no estás seguro, retorna una consulta simple que seleccione de las tablas mencionadas

Pregunta: {question}
SQL:"""
