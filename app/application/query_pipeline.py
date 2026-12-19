"""Pipeline principal para transformar NL a SQL y ejecutar resultados."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Callable

import pandas as pd
from tabulate import tabulate

try:
    from domain.prompt_builder import build_prompt
    from domain.schema_context import (
        detect_tables,
        generate_join_hints,
        get_schema_json,
        get_schema_sql,
    )
    from domain.sql_postprocessor import (
        enforce_safe_sql,
        extract_sql,
        extract_tables_from_sql,
        fix_sql_categories,
        fix_sql_join_products,
        format_sql,
        postprocess_sql,
        use_exact_category_names,
        validate_sql_columns,
        validate_sql_for_question,
    )
except ImportError:  # pragma: no cover - soporte cuando se importa como paquete app.*
    from ..domain.prompt_builder import build_prompt
    from ..domain.schema_context import (
        detect_tables,
        generate_join_hints,
        get_schema_json,
        get_schema_sql,
    )
    from ..domain.sql_postprocessor import (
        enforce_safe_sql,
        extract_sql,
        extract_tables_from_sql,
        fix_sql_categories,
        fix_sql_join_products,
        format_sql,
        postprocess_sql,
        use_exact_category_names,
        validate_sql_columns,
        validate_sql_for_question,
    )


@dataclass
class QueryRuntimeConfig:
    """Configuración de ejecución de una consulta estructurada."""

    use_rag: bool
    prompt_mode: str
    use_groq: bool
    model_name: str
    groq_model: str
    strict_max_tokens: int


class SQLQueryPipeline:
    """Orquesta generación, validación y ejecución SQL."""

    def __init__(
        self,
        cache_repository: Any,
        llm_client: Any,
        parameter_extractor: Any,
        rag_getter: Callable[[], Any],
    ):
        self.cache_repository = cache_repository
        self.llm_client = llm_client
        self.parameter_extractor = parameter_extractor
        self.rag_getter = rag_getter

    def run_structured(
        self,
        question: str,
        cursor: Any,
        all_tables: list[str],
        runtime_config: QueryRuntimeConfig,
        sql_context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Ejecuta pipeline completo y retorna resultado estructurado."""
        result: dict[str, Any] = {
            "success": False,
            "question": question,
            "sql": None,
            "df": None,
            "tables": [],
            "params": {},
            "rag_examples": [],
            "error": None,
            "row_count": 0,
            "cached": False,
        }

        print(f"\n{'=' * 70}\n🔹 PROCESANDO CONSULTA\n{'=' * 70}")
        print(f"❓ {question}")

        categories: list[str] = []
        if "categorias" in all_tables:
            cursor.execute("SELECT nombre FROM categorias")
            categories = [row[0] for row in cursor.fetchall() if row[0]]

        def exact_categories(sql: str) -> str:
            fixed = use_exact_category_names(sql, categories)
            if fixed != sql:
                print("🔧 Filtro de categoría: LIKE → nombre exacto")
            return fixed

        cache = self.cache_repository.load()
        month_names = list(getattr(self.parameter_extractor, "MESES", {}).keys())
        key = self.cache_repository.normalize_question(question, month_names)

        if key in cache:
            print("⚡ SQL PLAN CACHE HIT")
            start_time = time.time()
            result["sql"] = exact_categories(cache[key]["sql"])
            result["cached"] = True
            try:
                result["df"] = pd.read_sql_query(result["sql"], cursor.connection)
                result["success"] = True
                result["row_count"] = len(result["df"])
                elapsed = time.time() - start_time
                print(f"⏱️  DB: {elapsed:.2f}s")
                print(format_sql(result["sql"]))
                print(
                    tabulate(
                        result["df"],
                        headers="keys",
                        tablefmt="fancy_grid",
                        showindex=False,
                    )
                )
                return result
            except Exception as exc:
                result["error"] = str(exc)
                print(f"❌ Error ejecutando SQL del cache: {exc}")
                return result

        if runtime_config.prompt_mode == "cloud":
            print("☁️ Modo prompt CLOUD: esquema JSON completo")
            params: dict[str, Any] = {}
            tables = all_tables
            schema = ""
            join_hints = ""
            examples_text = ""
            examples: list[dict[str, Any]] = []
        else:
            self.parameter_extractor.load_catalogs(cursor)
            params = self.parameter_extractor.extract(question)
            tables = detect_tables(question, all_tables)
            schema = get_schema_sql(cursor, tables)
            join_hints = generate_join_hints(tables)

            print(f"📋 Tablas identificadas: {', '.join(tables)}")
            if params:
                print(f"📊 Parámetros extraídos: {params}")

            if runtime_config.use_rag:
                rag = self.rag_getter()
                if rag is not None:
                    print("🔍 Recuperando ejemplos relevantes con RAG...")
                    examples = rag.retrieve(question, top_k=2)
                    examples_text = rag.format_context(examples)
                    result["rag_examples"] = examples
                    if examples:
                        print(f"✅ {len(examples)} ejemplo(s) recuperado(s)")
                        for index, example in enumerate(examples, 1):
                            print(
                                f"   {index}. {example.get('question', 'N/A')[:50]}..."
                            )
                    else:
                        print("⚠️ No se encontraron ejemplos relevantes")
                else:
                    examples = []
                    examples_text = ""
                    print("⚠️ RAG no disponible")
            else:
                examples = []
                examples_text = ""
                print("⚠️ RAG deshabilitado — solo coincidencia exacta en build_prompt")

        result["params"] = params
        result["tables"] = tables

        print("🧠 Generando SQL con LLM...")
        prompt = build_prompt(
            question=question,
            schema=schema,
            join_hints=join_hints,
            examples_text=examples_text,
            params=params,
            cursor=cursor,
            tables=tables,
            prompt_mode=runtime_config.prompt_mode,
            sql_context=sql_context,
            date_filter_formatter=self.parameter_extractor.format_date_filter,
            schema_json_builder=get_schema_json,
        )

        if runtime_config.prompt_mode == "cloud":
            print(f"📝 Prompt: ~{len(prompt)} caracteres (esquema JSON completo)")
        else:
            print(
                f"📝 Prompt: ~{len(prompt)} caracteres, {len(examples)} ejemplo{'s' if len(examples) != 1 else ''} incluido{'s' if len(examples) != 1 else ''}"
            )

        start_time = time.time()
        raw = self.llm_client.generate(
            prompt=prompt,
            max_tokens=runtime_config.strict_max_tokens,
            use_groq=runtime_config.use_groq,
            model_name=runtime_config.model_name,
            groq_model=runtime_config.groq_model,
        )
        elapsed = time.time() - start_time
        print(f"⏱️  LLM: {elapsed:.2f}s")

        if not raw:
            result["error"] = "El modelo no generó respuesta"
            print("❌ El modelo no generó respuesta")
            return result

        sql = extract_sql(raw)
        if not sql:
            result["error"] = "No se pudo extraer SQL de la respuesta"
            print("❌ No se pudo extraer SQL de la respuesta")
            print(f"Respuesta cruda:\n{raw[:500]}...")
            return result

        validation_result, validation_msg = validate_sql_for_question(question, sql)
        if validation_result is False:
            print(validation_msg)
            print("🔄 Corrigiendo SQL...")
            correction_prompt = (
                prompt
                + f"\n\n⚠️ {validation_msg}\nLa pregunta pide LIBRAS (cantidad), NO dinero. Usa SOLO SUM(cantidad) sin multiplicar por precio.\nCorrige el SQL:\n"
            )
            raw = self.llm_client.generate(
                prompt=correction_prompt,
                max_tokens=runtime_config.strict_max_tokens,
                use_groq=runtime_config.use_groq,
                model_name=runtime_config.model_name,
                groq_model=runtime_config.groq_model,
            )
            sql = extract_sql(raw)
            if not sql:
                result["error"] = "No se pudo corregir el SQL"
                print("❌ No se pudo corregir el SQL")
                return result

        try:
            sql = enforce_safe_sql(sql)
            sql = fix_sql_join_products(sql, tables)
            sql = fix_sql_categories(sql, tables)
            sql = postprocess_sql(
                sql,
                tables,
                params,
                date_filter_formatter=self.parameter_extractor.format_date_filter,
            )

            errors = validate_sql_columns(cursor, sql, tables)
            if errors:
                print(f"⚠️ Errores de validación: {errors}")
                print("🔄 Intentando regenerar SQL con instrucciones adicionales...")
                correction_prompt = (
                    prompt
                    + f"\n\n⚠️ ERROR EN SQL ANTERIOR: {', '.join(errors)}\nCorrige estos errores y genera el SQL correcto:\n"
                )
                raw = self.llm_client.generate(
                    prompt=correction_prompt,
                    max_tokens=runtime_config.strict_max_tokens,
                    use_groq=runtime_config.use_groq,
                    model_name=runtime_config.model_name,
                    groq_model=runtime_config.groq_model,
                )
                sql = extract_sql(raw)
                if not sql:
                    result["error"] = "No se pudo corregir el SQL"
                    print("❌ No se pudo corregir el SQL")
                    return result
                sql = enforce_safe_sql(sql)
                sql = fix_sql_join_products(sql, tables)
                sql = fix_sql_categories(sql, tables)

            sql = exact_categories(sql)

            start_time = time.time()
            df = pd.read_sql_query(sql, cursor.connection)
            elapsed = time.time() - start_time
            print(f"⏱️  DB: {elapsed:.2f}s")

            cached_tables = (
                extract_tables_from_sql(sql)
                if runtime_config.prompt_mode == "cloud"
                else tables
            )
            cache[key] = {"tables": cached_tables, "sql": sql}
            self.cache_repository.save(cache)

            result["sql"] = sql
            result["df"] = df
            result["success"] = True
            result["row_count"] = len(df)

            print("\n" + "=" * 70)
            print("📊 SQL GENERADO:")
            print("=" * 70)
            print(format_sql(sql))
            print("\n" + "=" * 70)
            print("📋 RESULTADOS:")
            print("=" * 70)
            print(tabulate(df, headers="keys", tablefmt="fancy_grid", showindex=False))
            print(f"\n✅ {len(df)} fila(s) devuelta(s)")

        except Exception as exc:
            result["error"] = str(exc)
            result["sql"] = sql if "sql" in locals() else None
            print(f"❌ Error: {exc}")
            if result["sql"]:
                print(f"\nSQL problemático:\n{result['sql']}")

        return result
