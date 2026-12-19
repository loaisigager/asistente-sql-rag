"""Utilidades de extracción, validación y postproceso de SQL."""

from __future__ import annotations

import re
from typing import Any

import sqlparse

PROHIBITED = [
    "INSERT",
    "UPDATE",
    "DELETE",
    "DROP",
    "ALTER",
    "TRUNCATE",
    "CREATE",
    "REPLACE",
    "ATTACH",
    "DETACH",
    "PRAGMA",
    "VACUUM",
    "REINDEX",
]
_PROHIBITED_RE = re.compile(r"\b(" + "|".join(PROHIBITED) + r")\b", re.IGNORECASE)
_STRINGS_RE = re.compile(r"'(?:[^']|'')*'")


def extract_sql(text: str) -> str | None:
    """Extrae la primera consulta SELECT o WITH terminada en ';' desde texto libre."""
    clean_text = re.sub(r"```sql|```", "", text)
    match = re.search(
        r"((?:\bWITH\s+(?:RECURSIVE\s+)?\w+\s*(?:\([^)]*\)\s*)?AS\s*\(|SELECT).*?;)",
        clean_text,
        re.I | re.S,
    )
    return match.group(1).strip() if match else None


def enforce_safe_sql(sql: str) -> str:
    """Deja pasar solo una consulta de lectura (SELECT o WITH).

    Las palabras se buscan enteras y fuera de los textos entre comillas: así
    `updated_at` o `WHERE nombre = 'delete'` no se bloquean por error, pero
    `; DROP TABLE` o `ATTACH DATABASE` sí. La conexión de solo lectura es la
    segunda barrera.
    """
    sin_textos = _STRINGS_RE.sub("''", sql)
    cuerpo = sin_textos.strip().rstrip(";").strip()
    if not re.match(r"(SELECT|WITH)\b", cuerpo, re.IGNORECASE):
        raise ValueError("SQL no permitido: solo consultas SELECT o WITH")
    if ";" in cuerpo:
        raise ValueError("SQL no permitido: una sola sentencia")
    encontrada = _PROHIBITED_RE.search(cuerpo)
    if encontrada:
        raise ValueError(f"SQL no permitido: {encontrada.group(1).upper()}")
    return sql


def format_sql(sql: str) -> str:
    """Formatea SQL para salida legible."""
    return sqlparse.format(sql, reindent=True, keyword_case="upper")


def extract_tables_from_sql(sql: str) -> list[str]:
    """Extrae tablas encontradas en cláusulas FROM/JOIN."""
    tables: set[str] = set()
    tables.update(re.findall(r"\bFROM\s+(\w+)", sql, re.IGNORECASE))
    tables.update(re.findall(r"\bJOIN\s+(\w+)", sql, re.IGNORECASE))
    return list(tables)


def validate_sql_columns(cursor: Any, sql: str, tables: list[str]) -> list[str]:
    """Verifica que columnas referenciadas existan en las tablas usadas."""
    errors: list[str] = []
    table_cols: dict[str, set[str]] = {}
    for table in tables:
        cursor.execute(f"PRAGMA table_info({table})")
        table_cols[table] = {row[1] for row in cursor.fetchall()}

    for table in tables:
        if table == "products" and "id" in table_cols[table]:
            table_cols[table].add("producto_id")

    for table, col in re.findall(r"(\w+)\.(\w+)", sql):
        if table in table_cols and col not in table_cols[table]:
            errors.append(f"Columna '{table}.{col}' no existe")

    return errors


def fix_sql_join_products(sql: str, tables: list[str]) -> str:
    """Corrige referencias comunes erróneas sobre clave de products."""
    if "products" not in tables:
        return sql

    sql = re.sub(r"\bproducts\.id\b", "products.producto_id", sql, flags=re.IGNORECASE)
    sql = re.sub(
        r"(\w+)\.productouser_id\b", r"\1.producto_id", sql, flags=re.IGNORECASE
    )
    sql = re.sub(
        r"(\w+)\.producto_user_id\b", r"\1.producto_id", sql, flags=re.IGNORECASE
    )
    sql = re.sub(r"= (products)\.id\b", r"= \1.producto_id", sql, flags=re.IGNORECASE)
    sql = re.sub(r"= (p)\.id\b", r"= \1.producto_id", sql, flags=re.IGNORECASE)
    sql = re.sub(r"(\s+)p\.id(\s*=)", r"\1p.producto_id\2", sql)
    sql = re.sub(
        r"(\s+)p\.id(\s+GROUP|\s+ORDER|\s+LIMIT|\s*;)", r"\1p.producto_id\2", sql
    )

    return sql


def fix_sql_categories(sql: str, tables: list[str]) -> str:
    """Ajusta JOIN/agrupaciones al consultar categorías."""
    if "categorias" not in tables:
        return sql

    has_from_cat = re.search(r"FROM\s+categorias\s+\w+", sql, re.IGNORECASE)

    if re.search(r"categor", sql, re.IGNORECASE):
        sql = re.sub(
            r"GROUP\s+BY\s+(\w+\.)?categoria_id\b",
            "GROUP BY c.id",
            sql,
            flags=re.IGNORECASE,
        )
        sql = re.sub(
            r"GROUP\s+BY\s+p\.categoria_id\b", "GROUP BY c.id", sql, flags=re.IGNORECASE
        )

        if not has_from_cat and not re.search(r"JOIN\s+categorias", sql, re.IGNORECASE):
            sql = re.sub(
                r"(JOIN\s+products\s+p\s+ON[^\n]+)",
                r"\1\nJOIN categorias c ON p.categoria_id = c.id",
                sql,
                flags=re.IGNORECASE,
            )

    return sql


def use_exact_category_names(sql: str, categories: list[str]) -> str:
    """Cambia LIKE por igualdad cuando el texto es el nombre completo de una categoría.

    LIKE '%res%' también coincide con 'refrescos' y suma ventas que no son de res.
    Las búsquedas parciales y los filtros sobre otras tablas quedan como estaban.
    """
    names = {name.lower(): name for name in categories}
    aliases = {"categorias"}
    for alias in re.findall(
        r"\b(?:FROM|JOIN)\s+categorias\s+(?:AS\s+)?(\w+)", sql, re.IGNORECASE
    ):
        if alias.lower() not in {"on", "join", "where", "group", "order", "limit"}:
            aliases.add(alias)

    def _exact(match: re.Match[str]) -> str:
        name = names.get(match.group("text").strip().lower())
        if name is None:
            return match.group(0)
        return f"{match.group('column')} = '{name}' COLLATE NOCASE"

    return re.sub(
        rf"(?P<column>\b(?:{'|'.join(map(re.escape, sorted(aliases)))})\.nombre)"
        r"\s+LIKE\s+'%?(?P<text>[^'%]+)%?'(?:\s+COLLATE\s+NOCASE)?",
        _exact,
        sql,
        flags=re.IGNORECASE,
    )


def postprocess_sql(
    sql: str, tables: list[str], params: dict[str, Any], date_filter_formatter: Any
) -> str:
    """Aplica correcciones de SQL para joins y filtros de fecha."""
    _ = tables

    try:
        uses_c = re.search(r"\bc\.", sql, re.IGNORECASE)
        has_join_cat = re.search(r"JOIN\s+categorias", sql, re.IGNORECASE)
        has_from_cat = re.search(r"FROM\s+categorias\s+\w+", sql, re.IGNORECASE)

        if uses_c and not has_from_cat and not has_join_cat:
            join_stmt = "JOIN categorias c ON p.categoria_id = c.id"
            if re.search(r"\bWHERE\b", sql, re.IGNORECASE):
                sql = re.sub(
                    r"(\bWHERE\b)", join_stmt + "\n\\1", sql, flags=re.IGNORECASE
                )
            elif re.search(r"\bGROUP BY\b", sql, re.IGNORECASE):
                sql = re.sub(
                    r"(\bGROUP BY\b)", join_stmt + "\n\\1", sql, flags=re.IGNORECASE
                )
            elif re.search(r"\bORDER BY\b", sql, re.IGNORECASE):
                sql = re.sub(
                    r"(\bORDER BY\b)", join_stmt + "\n\\1", sql, flags=re.IGNORECASE
                )
            else:
                sql = sql.rstrip()
                if sql.endswith(";"):
                    sql = sql[:-1] + "\n" + join_stmt + ";"
                else:
                    sql = sql + "\n" + join_stmt
    except Exception:
        pass

    try:

        def _fix_strftime(rhs_match: re.Match[str]) -> str:
            full = rhs_match.group(0)
            col = rhs_match.group(1)
            date_rhs = rhs_match.group(2).strip("'\"")
            if re.match(r"\d{4}-\d{2}-\d{2}$", date_rhs):
                yyyy_mm = date_rhs[:7]
                return f"strftime('%Y-%m', {col}) = '{yyyy_mm}'"
            return full

        sql = re.sub(
            r"strftime\('%Y-%m',\s*([^\)]+)\)\s*=\s*(['\"](\d{4}-\d{2}-\d{2})['\"])",
            _fix_strftime,
            sql,
            flags=re.IGNORECASE,
        )
    except Exception:
        pass

    try:
        date_ctx = date_filter_formatter(params)
        if date_ctx.get("detected"):
            start = date_ctx["start"]
            end = date_ctx["end"]
            sql = re.sub(
                r"strftime\('%Y-%m',\s*([^\)]+)\)\s*=\s*['\"](\d{4}-\d{2})['\"]",
                lambda m: f"{m.group(1)} BETWEEN '{start}' AND '{end}'",
                sql,
                flags=re.IGNORECASE,
            )
    except Exception:
        pass

    return sql


def validate_sql_for_question(question: str, sql: str) -> tuple[bool | None, str]:
    """Valida coherencia básica entre intención de pregunta y SQL."""
    question_lower = question.lower()
    sql_lower = sql.lower()

    pide_dinero = any(
        p in question_lower
        for p in [
            "dinero",
            "pesos",
            "dolares",
            "costo",
            "ganancia",
            "facturado",
            "ingreso",
            "facturación",
        ]
    )
    pide_precio = (
        any(p in question_lower for p in ["precio", "total"])
        and "cantidad" not in question_lower
    )
    pide_libras = (
        any(p in question_lower for p in ["libra", "libras"]) and not pide_dinero
    )

    tiene_cantidad = "cantidad" in sql_lower and "sum(" in sql_lower
    tiene_precio = any(
        p in sql_lower for p in ["precio_unitario", "precio", "*", "costo_compra"]
    )

    if pide_libras:
        if (
            "cantidad *" in sql_lower
            or "precio_unitario" in sql_lower
            or "costo_compra" in sql_lower
        ):
            return (
                False,
                "⚠️ La pregunta pide LIBRAS pero el SQL usa dinero (precio_unitario)",
            )
        if tiene_cantidad and not tiene_precio:
            return True, "✅ SQL correcto: suma cantidad (libras)"

    if pide_dinero or pide_precio:
        if not tiene_precio:
            return False, "⚠️ La pregunta pide DINERO pero el SQL no incluye precio"
        if tiene_precio:
            return True, "✅ SQL correcto: incluye precio"

    return None, ""
