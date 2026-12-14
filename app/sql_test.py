# ============================================================
# ASISTENTE SQL v6.0
# Orquestador principal (CLI + facade para Streamlit/FastAPI)
# ============================================================

from __future__ import annotations

import argparse
import getpass
import os
import shutil
import sqlite3
from typing import Any, cast

try:
    from application.query_pipeline import QueryRuntimeConfig, SQLQueryPipeline
    from domain.parameter_extractor import ParameterExtractor
    from domain.prompt_builder import build_prompt as _build_prompt_impl
    from domain.schema_context import (
        detect_tables as _detect_tables_impl,
        generate_join_hints as _generate_join_hints_impl,
        get_schema_json as _get_schema_json_impl,
        get_schema_sql as _get_schema_sql_impl,
    )
    from domain.sql_postprocessor import (
        enforce_safe_sql as _enforce_safe_sql_impl,
        extract_sql as _extract_sql_impl,
        extract_tables_from_sql as _extract_tables_from_sql_impl,
        fix_sql_categories as _fix_sql_categories_impl,
        fix_sql_join_products as _fix_sql_join_products_impl,
        format_sql as _format_sql_impl,
        postprocess_sql as _postprocess_sql_impl,
        validate_sql_columns as _validate_sql_columns_impl,
        validate_sql_for_question as _validate_sql_for_question_impl,
    )
    from infra.cache_repository import SQLCacheRepository
    from infra.llm_client import SQLLLMClient
    from infra.ollama_health import check_ollama_connection as check_ollama_health
    from infra.rag_manager import RAG_AVAILABLE, SQLRAGManager
except ImportError:
    from .application.query_pipeline import QueryRuntimeConfig, SQLQueryPipeline
    from .domain.parameter_extractor import ParameterExtractor
    from .domain.prompt_builder import build_prompt as _build_prompt_impl
    from .domain.schema_context import (
        detect_tables as _detect_tables_impl,
        generate_join_hints as _generate_join_hints_impl,
        get_schema_json as _get_schema_json_impl,
        get_schema_sql as _get_schema_sql_impl,
    )
    from .domain.sql_postprocessor import (
        enforce_safe_sql as _enforce_safe_sql_impl,
        extract_sql as _extract_sql_impl,
        extract_tables_from_sql as _extract_tables_from_sql_impl,
        fix_sql_categories as _fix_sql_categories_impl,
        fix_sql_join_products as _fix_sql_join_products_impl,
        format_sql as _format_sql_impl,
        postprocess_sql as _postprocess_sql_impl,
        validate_sql_columns as _validate_sql_columns_impl,
        validate_sql_for_question as _validate_sql_for_question_impl,
    )
    from .infra.cache_repository import SQLCacheRepository
    from .infra.llm_client import SQLLLMClient
    from .infra.ollama_health import check_ollama_connection as check_ollama_health
    from .infra.rag_manager import RAG_AVAILABLE, SQLRAGManager

try:
    from groq import Groq

    GROQ_AVAILABLE = True
except ImportError:
    GROQ_AVAILABLE = False
    Groq = None

# ============================================================
# CONFIGURACION
# ============================================================

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.environ.get("ASISTENTE_SQL_DB") or os.path.join(PROJECT_ROOT, "database", "database.sqlite")
OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL_NAME = "deepseek-coder-1.7b-instruct"

FAST_MODE = True
STRICT_FALLBACK = True
FAST_MAX_TOKENS = 250
STRICT_MAX_TOKENS = 700

SQL_CACHE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "sql_plan_cache.json"
)
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
KNOWLEDGE_PATH = os.path.join(SCRIPT_DIR, "knowledge_base_vectorial.json")

OLLAMA_TIMEOUT = 900
OLLAMA_CLOUD_TIMEOUT = 120
USE_RAG = True
PROMPT_MODE = "minimal"
USE_CLOUD = False
USE_GROQ = False
GROQ_MODEL = "llama-3.3-70b-versatile"
GROQ_CONFIG_PATH = os.path.expanduser("~/.groq_config")

os.environ["OMP_NUM_THREADS"] = "4"
os.environ["OLLAMA_NUM_THREAD"] = "4"

MODEL_PROFILES = {
    "fast": {
        "model_name": "deepseek-coder-1.7b-instruct",
        "modelfile": "modelfiles/deepseek-coder-1.7b.Modelfile",
        "is_cloud": False,
    },
    "stable": {
        "model_name": "deepseek-coder-1.3b-instruct",
        "modelfile": "modelfiles/deepseek-coder-1.3b.Modelfile",
        "is_cloud": False,
    },
    "qwen": {
        "model_name": "qwen-1.7b",
        "modelfile": "modelfiles/qwen-1.7b.Modelfile",
        "is_cloud": False,
    },
    "groq": {
        "model_name": "llama-3.3-70b-versatile",
        "modelfile": None,
        "is_cloud": True,
        "is_groq": True,
        "groq_model": "llama-3.3-70b-versatile",
        "description": "Groq Cloud - Llama 3.3 70B Versatile",
    },
    "cloud-qwen": {
        "model_name": "qwen3-coder-next:cloud",
        "modelfile": None,
        "is_cloud": True,
        "description": "Qwen3 Coder Next Cloud (80B MoE, 3B activos)",
    },
    "cloud-deepseek": {
        "model_name": "deepseek-v3.1:671b-cloud",
        "modelfile": None,
        "is_cloud": True,
        "description": "DeepSeek V3.1 Cloud (671B)",
    },
}

_CACHE_REPOSITORY = SQLCacheRepository(SQL_CACHE_PATH)
_QUERY_PIPELINE: SQLQueryPipeline | None = None
RAG = None
_rag_initialized = False


# ============================================================
# UTILIDADES DE ORQUESTACION
# ============================================================


def print_header(title: str) -> None:
    print(f"\n{'=' * 70}\n🔹 {title}\n{'=' * 70}")


def verify_modelfile(path: str) -> bool:
    return os.path.exists(path)


def copy_modelfile_to_root(src: str) -> bool:
    dest = os.path.join(os.path.dirname(os.path.dirname(__file__)), "Modelfile")
    try:
        shutil.copy2(src, dest)
        print(f"✅ Modelfile activo copiado a: {dest}")
        return True
    except Exception as e:
        print(f"⚠️ No se pudo copiar Modelfile: {e}")
        return False


def load_sql_cache() -> dict[str, Any]:
    return _CACHE_REPOSITORY.load()


def save_sql_cache(cache: dict[str, Any]) -> None:
    _CACHE_REPOSITORY.save(cache)


def normalize_question(question: str) -> str:
    return _CACHE_REPOSITORY.normalize_question(
        question, list(ParameterExtractor.MESES.keys())
    )


def check_ollama_connection() -> tuple[bool, str]:
    return check_ollama_health(MODEL_NAME)


# Facade exports para servicios que aún importan desde sql_test.py.
def extract_sql(text: str) -> str | None:
    return _extract_sql_impl(text)


def enforce_safe_sql(sql: str) -> str:
    return _enforce_safe_sql_impl(sql)


def format_sql(sql: str) -> str:
    return _format_sql_impl(sql)


def extract_tables_from_sql(sql: str) -> list[str]:
    return _extract_tables_from_sql_impl(sql)


def validate_sql_columns(cursor: Any, sql: str, tables: list[str]) -> list[str]:
    return _validate_sql_columns_impl(cursor, sql, tables)


def fix_sql_join_products(sql: str, tables: list[str], cursor: Any = None) -> str:
    _ = cursor
    return _fix_sql_join_products_impl(sql, tables)


def fix_sql_categories(sql: str, tables: list[str]) -> str:
    return _fix_sql_categories_impl(sql, tables)


def postprocess_sql(sql: str, tables: list[str], params: dict[str, Any]) -> str:
    return _postprocess_sql_impl(
        sql, tables, params, date_filter_formatter=ParameterExtractor.format_date_filter
    )


def validate_sql_for_question(question: str, sql: str) -> tuple[bool | None, str]:
    return _validate_sql_for_question_impl(question, sql)


def detect_tables(question: str, all_tables: list[str]) -> list[str]:
    return _detect_tables_impl(question, all_tables)


def generate_join_hints(tables: list[str]) -> str:
    return _generate_join_hints_impl(tables)


def get_schema_sql(cursor: Any, tables: list[str]) -> str:
    return _get_schema_sql_impl(cursor, tables)


def get_schema_json(cursor: Any) -> str:
    return _get_schema_json_impl(cursor)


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
) -> str:
    return _build_prompt_impl(
        question=question,
        schema=schema,
        join_hints=join_hints,
        examples_text=examples_text,
        params=params,
        cursor=cursor,
        tables=tables,
        prompt_mode=prompt_mode,
        sql_context=sql_context,
        date_filter_formatter=ParameterExtractor.format_date_filter,
        schema_json_builder=_get_schema_json_impl,
    )


def get_rag() -> SQLRAGManager:
    global RAG, _rag_initialized
    if not _rag_initialized:
        print("🔄 Inicializando RAG (lazy load)...")
        RAG = SQLRAGManager()
        if os.path.exists(KNOWLEDGE_PATH):
            RAG.load_knowledge(KNOWLEDGE_PATH)
        else:
            print(f"⚠️ Base de conocimiento no encontrada en {KNOWLEDGE_PATH}")
        _rag_initialized = True
    return cast(SQLRAGManager, RAG)


def get_query_pipeline() -> SQLQueryPipeline:
    global _QUERY_PIPELINE
    if _QUERY_PIPELINE is None:
        llm_client = SQLLLMClient(
            ollama_url=OLLAMA_URL,
            ollama_timeout=OLLAMA_TIMEOUT,
            ollama_cloud_timeout=OLLAMA_CLOUD_TIMEOUT,
            model_selector=lambda: MODEL_NAME,
            groq_model_selector=lambda: GROQ_MODEL,
            groq_available=GROQ_AVAILABLE,
            groq_class=Groq,
        )
        _QUERY_PIPELINE = SQLQueryPipeline(
            cache_repository=_CACHE_REPOSITORY,
            llm_client=llm_client,
            parameter_extractor=ParameterExtractor,
            rag_getter=get_rag,
        )
    return _QUERY_PIPELINE


# ============================================================
# API PUBLICA (compatibilidad)
# ============================================================


def process_question(question: str, cursor: Any, all_tables: list[str]) -> None:
    process_question_structured(question, cursor, all_tables)


def process_question_structured(
    question: str, cursor: Any, all_tables: list, config: dict | None = None
) -> dict:
    runtime_config = QueryRuntimeConfig(
        use_rag=cast(bool, config.get("use_rag", USE_RAG)) if config else USE_RAG,
        prompt_mode=(
            cast(str, config.get("prompt_mode", PROMPT_MODE)) if config else PROMPT_MODE
        ),
        use_groq=cast(bool, config.get("use_groq", USE_GROQ)) if config else USE_GROQ,
        model_name=(
            cast(str, config.get("model_name", MODEL_NAME)) if config else MODEL_NAME
        ),
        groq_model=(
            cast(str, config.get("groq_model", GROQ_MODEL)) if config else GROQ_MODEL
        ),
        strict_max_tokens=STRICT_MAX_TOKENS,
    )

    sql_context = config.get("sql_context") if config else None
    if sql_context:
        print(
            f"🔹 Usando contexto conversacional: {sql_context.get('is_follow_up', False)}"
        )

    pipeline = get_query_pipeline()
    return pipeline.run_structured(
        question=question,
        cursor=cursor,
        all_tables=all_tables,
        runtime_config=runtime_config,
        sql_context=sql_context,
    )


def load_groq_api_key() -> str | None:
    api_key = os.environ.get("GROQ_API_KEY")
    if api_key:
        return api_key

    if os.path.exists(GROQ_CONFIG_PATH):
        try:
            with open(GROQ_CONFIG_PATH, "r") as f:
                api_key = f.read().strip()
                if api_key:
                    return api_key
        except Exception:
            pass
    return None


def save_groq_api_key(api_key: str) -> bool:
    try:
        with open(GROQ_CONFIG_PATH, "w") as f:
            f.write(api_key.strip())
        os.chmod(GROQ_CONFIG_PATH, 0o600)
        print(f"✅ API key guardada en {GROQ_CONFIG_PATH}")
        return True
    except Exception as e:
        print(f"❌ Error guardando API key: {e}")
        return False


# ============================================================
# CLI
# ============================================================


def main() -> None:
    parser = argparse.ArgumentParser(description="Asistente SQL (RAG opcional)")
    parser.add_argument("--no-rag", dest="no_rag", action="store_true")
    parser.add_argument("--model", dest="model")
    parser.add_argument(
        "--prompt-mode",
        dest="prompt_mode",
        choices=["full", "schema", "minimal", "qwen", "cloud", "groq"],
        default="minimal",
    )
    parser.add_argument("--cloud", action="store_true")
    parser.add_argument(
        "--cloud-model",
        dest="cloud_model",
        choices=["qwen3-coder-next:cloud", "deepseek-v3.1:671b-cloud"],
    )
    parser.add_argument("--groq", action="store_true")
    parser.add_argument(
        "--groq-model",
        dest="groq_model",
        default="openai/gpt-oss-120b",
    )
    args = parser.parse_args()

    global USE_RAG, MODEL_NAME, PROMPT_MODE, USE_CLOUD, USE_GROQ, GROQ_MODEL

    if args.no_rag:
        USE_RAG = False
    PROMPT_MODE = args.prompt_mode

    if args.groq or args.prompt_mode == "groq":
        USE_GROQ = True
        GROQ_MODEL = args.groq_model
        print(f"🚀 Modo GROQ activado: {GROQ_MODEL}")
        if not GROQ_AVAILABLE:
            print("❌ Groq no está instalado. Ejecuta: pip install groq")
            return
        api_key = load_groq_api_key()
        if not api_key:
            print("\n📝 Configuración de Groq API")
            print("=" * 50)
            print("Ingresa tu API key de Groq:")
            print("(Se guardará en ~/.groq_config para uso futuro)")
            print("=" * 50)
            try:
                api_key = getpass.getpass("🔑 GROQ_API_KEY: ").strip()
                if api_key:
                    if save_groq_api_key(api_key):
                        os.environ["GROQ_API_KEY"] = api_key
                        print("✅ API key configurada correctamente\n")
                    else:
                        os.environ["GROQ_API_KEY"] = api_key
                        print("⚠️ API key usada solo para esta sesión\n")
                else:
                    print("❌ No se proporcionó API key. Saliendo...")
                    return
            except KeyboardInterrupt:
                print("\n\n👋 Configuración cancelada por el usuario.")
                return
            except Exception as e:
                print(f"❌ Error al leer la API key: {e}")
                return
        else:
            print("✅ API key cargada desde configuración")
            os.environ["GROQ_API_KEY"] = api_key

    if args.cloud or args.cloud_model:
        USE_CLOUD = True
        if args.cloud_model:
            MODEL_NAME = args.cloud_model
            selected_profile = (
                "cloud-qwen" if "qwen" in args.cloud_model else "cloud-deepseek"
            )
        else:
            MODEL_NAME = "qwen3-coder-next:cloud"
            selected_profile = "cloud-qwen"
        print(f"☁️ Modo CLOUD activado: {MODEL_NAME}")
    else:
        selected_profile = None
        user_provided_model = args.model is not None
        if args.model:
            for key, value in MODEL_PROFILES.items():
                profile = cast(dict[str, Any], value)
                if args.model == key or args.model == profile.get("model_name"):
                    selected_profile = key
                    MODEL_NAME = cast(str, profile.get("model_name"))
                    break
            if selected_profile is None:
                MODEL_NAME = args.model
        if selected_profile is None and not user_provided_model:
            prompt_mode_map = {
                "minimal": "fast",
                "full": "stable",
                "schema": "stable",
                "qwen": "qwen",
                "groq": "groq",
            }
            selected_profile = prompt_mode_map.get(PROMPT_MODE, "fast")
            selected_profile_key = cast(str, selected_profile)
            selected_profile_data = cast(
                dict[str, Any], MODEL_PROFILES.get(selected_profile_key, {})
            )
            MODEL_NAME = cast(
                str,
                selected_profile_data.get("model_name", MODEL_NAME),
            )

    selected_profile_key = selected_profile if isinstance(selected_profile, str) else ""
    selected_profile_data = cast(
        dict[str, Any], MODEL_PROFILES.get(selected_profile_key, {})
    )
    modelfile_rel = selected_profile_data.get("modelfile")
    if modelfile_rel:
        repo_root = os.path.dirname(os.path.dirname(__file__))
        modelfile_path = (
            modelfile_rel
            if os.path.isabs(cast(str, modelfile_rel))
            else os.path.join(repo_root, cast(str, modelfile_rel))
        )
        if verify_modelfile(modelfile_path):
            copy_modelfile_to_root(modelfile_path)
        else:
            print(
                f"⚠️ Modelfile no encontrado para perfil '{selected_profile}': {modelfile_path}"
            )

    print_header("ASISTENTE SQL v6.0")
    if USE_GROQ:
        print("\n🚀 Usando Groq API (no requiere Ollama)")
        if GROQ_AVAILABLE:
            print("✅ Cliente Groq instalado correctamente")
        else:
            print("❌ Groq no está instalado. Ejecuta: pip install groq")
            return
    else:
        print("\n🔌 Verificando conexión con Ollama...")
        connected, message = check_ollama_connection()
        print(message)
        if not connected:
            print("\n❌ No se puede continuar sin Ollama")
            return

    if USE_RAG:
        print("\n📚 Cargando sistema RAG...")
        rag = get_rag()
        rag.load_knowledge(KNOWLEDGE_PATH)
        if not RAG_AVAILABLE:
            print("⚠️ RAG no disponible - buscando coincidencias exactas...")
        elif rag.index is None:
            print("⚠️ Índice FAISS no creado - solo coincidencias exactas")
        else:
            print("✅ Motor RAG listo con embeddings")
    else:
        print("\n⚠️ RAG deshabilitado")

    print(f"\n📊 Base de datos: {DB_PATH}")
    print(f"📐 Modo prompt: {PROMPT_MODE}")

    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    )
    all_tables = [r[0] for r in cursor.fetchall()]
    print(f"📋 Tablas disponibles: {len(all_tables)}")

    print("\n📦 Cargando catálogos de validación...")
    ParameterExtractor.load_catalogs(cursor)

    print("\n" + "=" * 70)
    print("💡 EJEMPLOS DE PREGUNTAS:")
    print("-" * 70)
    for ex in [
        "Top 5 productos más vendidos",
        "Ventas totales de enero 2025",
        "Stock de productos de pollo",
        "Cuánto le he comprado a carnes del norte",
        "Ganancia neta por categoria",
    ]:
        print(f"   • {ex}")
    print("=" * 70)
    print("\n📝 Escribe tu pregunta (o 'salir' para terminar)")

    while True:
        try:
            q = input("\n👤 Tú: ").strip()
            if not q:
                continue
            if q.lower() in ("salir", "exit", "quit", "q"):
                print("\n👋 ¡Hasta luego!")
                break
            if q.lower() == "clear":
                os.system("cls" if os.name == "nt" else "clear")
                continue
            process_question(q, cursor, all_tables)
        except KeyboardInterrupt:
            print("\n\n👋 Interrumpido por el usuario. ¡Adiós!")
            break
        except Exception as e:
            print(f"\n❌ Error inesperado: {e}")
            import traceback

            traceback.print_exc()

    conn.close()
    print("\n🔒 Conexión a BD cerrada.")


if __name__ == "__main__":
    main()
