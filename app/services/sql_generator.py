import os
import sys

# Asegurar que el path raíz del proyecto esté disponible
project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

# Cargar variables de entorno desde .env
from dotenv import load_dotenv
load_dotenv(os.path.join(project_root, ".env"))

import requests
import re
import json
import time
import sqlite3
from typing import Optional, Dict, Any
from datetime import datetime

# Lazy imports para evitar carga de RAG al inicio
def _get_sql_test_module():
    from .. import sql_test
    return sql_test

from .sql_validator import db_manager


def get_rag_examples():
    """Lazy load RAG solo cuando se necesita."""
    try:
        from ..sql_test import get_rag
        rag = get_rag()
        if rag and hasattr(rag, 'examples'):
            return rag
        return None
    except Exception:
        return None


def get_all_tables():
    """Retorna lista de tablas disponibles."""
    return ["ventas", "detalle_venta", "products", "categorias", "inventories"]


class SQLGeneratorService:
    def __init__(self):
        self.ollama_url = "http://localhost:11434/api/generate"
        self.ollama_timeout = 900
        self.ollama_cloud_timeout = 120
    
    def _generate_with_ollama(self, prompt: str, model: str, max_tokens: int = 500) -> str:
        """Genera SQL usando Ollama (local o cloud)."""
        is_cloud = "cloud" in model.lower()
        timeout = self.ollama_cloud_timeout if is_cloud else self.ollama_timeout
        
        payload = {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": 0.1,
                "top_p": 0.9,
                "num_predict": max_tokens
            }
        }
        
        response = requests.post(self.ollama_url, json=payload, timeout=timeout)
        response.raise_for_status()
        
        result = response.json()
        return result.get("response", "")
    
    def _generate_with_groq(self, prompt: str, groq_model: str) -> str:
        """Genera SQL usando Groq API."""
        try:
            from groq import Groq
        except ImportError:
            raise RuntimeError("Groq no está instalado. Ejecuta: pip install groq")
        
        api_key = os.environ.get("GROQ_API_KEY")
        if not api_key:
            raise RuntimeError("GROQ_API_KEY no configurada")
        
        client = Groq(api_key=api_key)
        
        completion = client.chat.completions.create(
            model=groq_model,
            messages=[
                {
                    "role": "system",
                    "content": "Eres un experto en SQL. Genera SOLAMENTE la consulta SQL, sin explicaciones."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            temperature=0.1,
            max_tokens=500,
        )
        
        return completion.choices[0].message.content or ""
    
    def _check_cache(self, question: str) -> tuple:
        """Verifica si la pregunta está en cache. Retorna (sql, success)."""
        st = _get_sql_test_module()
        cache = st.load_sql_cache()
        key = st.normalize_question(question)
        
        if key in cache:
            return cache[key]["sql"], True
        return None, False
    
    def generate_sql(
        self,
        question: str,
        model: str = "deepseek-coder-1.7b-instruct",
        use_rag: bool = True,
        prompt_mode: str = "minimal",
        use_groq: bool = False,
        use_cloud: bool = False,
        groq_model: str = "openai/gpt-oss-120b",
        sql_context: Optional[Dict[str, Any]] = None,
        all_tables: Optional[list] = None
    ) -> Dict[str, Any]:
        """Genera SQL desde pregunta en lenguaje natural.
        
        Args:
            question: Pregunta en lenguaje natural
            model: Modelo a usar (para Ollama)
            use_rag: Usar RAG para contexto
            prompt_mode: Modo de prompt (minimal, full, schema, qwen, cloud, groq)
            use_groq: Usar Groq en lugar de Ollama
            use_cloud: Usar modelo cloud de Ollama
            groq_model: Modelo Groq a usar
            sql_context: Contexto conversacional para follow-ups
            all_tables: Lista de tablas disponibles
        
        Returns:
            Dict con SQL generado y metadatos
        """
        # Lazy load sql_test module
        st = _get_sql_test_module()
        ParameterExtractor = st.ParameterExtractor
        extract_sql = st.extract_sql
        detect_tables = st.detect_tables
        get_schema_sql = st.get_schema_sql
        generate_join_hints = st.generate_join_hints
        build_prompt = st.build_prompt
        enforce_safe_sql = st.enforce_safe_sql
        
        start_time = time.time()
        
        if all_tables is None:
            all_tables = get_all_tables()
        
        try:
            # Verificar cache primero
            cached_sql, cache_hit = self._check_cache(question)
            if cached_sql:
                return {
                    "success": True,
                    "sql": cached_sql,
                    "question": question,
                    "model_used": groq_model if use_groq else model,
                    "tables_detected": [],
                    "params_detected": {},
                    "prompt_mode": prompt_mode,
                    "execution_time": time.time() - start_time,
                    "cached": True,
                    "timestamp": datetime.now().isoformat()
                }
            
            conn = sqlite3.connect("/home/germanl/Code/sqlitequery-project/database/database.sqlite")
            cursor = conn.cursor()
            
            # Cargar catálogos para extracción de parámetros
            ParameterExtractor.load_catalogs(cursor)
            
            # Extraer parámetros
            params = ParameterExtractor.extract(question)
            print(f"📊 Parámetros extraídos: {params}")
            
            # Detectar tablas
            tables = detect_tables(question, all_tables)
            print(f"📋 Tablas identificadas: {tables}")
            
            # Obtener schema
            schema = get_schema_sql(cursor, tables)
            join_hints = generate_join_hints(tables)
            
            # Obtener ejemplos RAG
            examples_text = ""
            rag_examples = []
            if use_rag and prompt_mode != "cloud":
                print("🔍 Recuperando ejemplos con RAG...")
                rag = get_rag_examples()
                if rag:
                    try:
                        examples = rag.retrieve(question, top_k=2)
                        examples_text = rag.format_context(examples)
                        rag_examples = examples
                        print(f"✅ {len(examples)} ejemplos RAG recuperados")
                    except Exception as e:
                        print(f"⚠️ Error RAG: {e}")
                        examples_text = ""
            else:
                print("⚠️ RAG deshabilitado")
            
            # Construir prompt
            prompt = build_prompt(
                question=question,
                schema=schema,
                join_hints=join_hints,
                examples_text=examples_text,
                params=params,
                cursor=cursor,
                tables=tables,
                prompt_mode=prompt_mode,
                sql_context=sql_context
            )
            
            print(f"🔹 Generando SQL con modelo: {groq_model if use_groq else model}")
            
            # Generar SQL según el proveedor
            if use_groq:
                print(f"⏳ Enviando a Groq (modelo: {groq_model})...")
                raw = self._generate_with_groq(prompt, groq_model)
                print(f"✅ Respuesta Groq recibida ({len(raw)} chars)")
                model_used = groq_model
            else:
                # Determinar modelo efectivo
                effective_model = model
                if use_cloud or "cloud" in model.lower():
                    effective_model = model
                print(f"⏳ Enviando a Ollama (modelo: {effective_model})...")
                raw = self._generate_with_ollama(prompt, effective_model)
                print(f"✅ Respuesta Ollama recibida ({len(raw)} chars)")
                model_used = effective_model
            
            # Extraer SQL de la respuesta
            sql = extract_sql(raw)
            
            if not sql:
                sql = raw.strip()
            
            print(f"📝 SQL extraído: {sql[:100]}...")
            
            # Validar seguridad (solo SELECT)
            try:
                sql = enforce_safe_sql(sql)
                print("✅ SQL validado (solo SELECT)")
            except ValueError as e:
                conn.close()
                print(f"❌ SQL bloqueado: {e}")
                return {
                    "success": False,
                    "error": f"SQL no permitido: {str(e)}",
                    "sql": None,
                    "question": question,
                    "model_used": model_used
                }
            
            execution_time = time.time() - start_time
            print(f"⏱️ Tiempo total: {execution_time:.2f}s")
            
            conn.close()
            
            return {
                "success": True,
                "sql": sql,
                "question": question,
                "model_used": model_used,
                "tables_detected": tables,
                "params_detected": params,
                "rag_examples": rag_examples,
                "prompt_mode": prompt_mode,
                "execution_time": execution_time,
                "cached": False,
                "timestamp": datetime.now().isoformat()
            }
        
        except requests.exceptions.RequestException as e:
            return {
                "success": False,
                "error": f"Error conectando con Ollama: {str(e)}",
                "sql": None,
                "question": question
            }
        except Exception as e:
            return {
                "success": False,
                "error": f"Error generando SQL: {str(e)}",
                "sql": None,
                "question": question
            }
    
    def execute_sql(self, sql: str, validate: bool = True) -> Dict[str, Any]:
        """Ejecuta SQL en la base de datos.
        
        Args:
            sql: Query SQL a ejecutar
            validate: Validar antes de ejecutar
        
        Returns:
            Dict con resultados
        """
        if validate:
            syntax_valid, syntax_error = db_manager.validate_sql_syntax(sql)
            schema_valid, schema_errors, schema_warnings = db_manager.validate_sql_schema(sql)
            
            if not syntax_valid or not schema_valid:
                return {
                    "success": False,
                    "error": "SQL inválido",
                    "errors": [syntax_error] + schema_errors if syntax_error else schema_errors,
                    "warnings": schema_warnings
                }
        
        success, columns, rows, row_count, exec_time = db_manager.execute_sql(sql)
        
        return {
            "success": success,
            "columns": columns,
            "rows": rows,
            "row_count": row_count,
            "execution_time": exec_time,
            "error": None if success else "Error ejecutando SQL"
        }
    
    def query(
        self,
        question: str,
        model: str = "deepseek-coder-1.7b-instruct",
        use_rag: bool = True,
        prompt_mode: str = "minimal",
        use_groq: bool = False,
        use_cloud: bool = False,
        groq_model: str = "openai/gpt-oss-120b",
        sql_context: Optional[Dict[str, Any]] = None,
        validate_before_execute: bool = True
    ) -> Dict[str, Any]:
        """Genera SQL y lo ejecuta - método completo.
        
        Args:
            question: Pregunta en lenguaje natural
            model: Modelo a usar
            use_rag: Usar RAG
            prompt_mode: Modo de prompt
            use_groq: Usar Groq
            use_cloud: Usar Ollama Cloud
            groq_model: Modelo Groq
            sql_context: Contexto conversacional
            validate_before_execute: Validar SQL antes de ejecutar
        
        Returns:
            Dict completo con question, sql, results, etc.
        """
        # Generar SQL
        gen_result = self.generate_sql(
            question=question,
            model=model,
            use_rag=use_rag,
            prompt_mode=prompt_mode,
            use_groq=use_groq,
            use_cloud=use_cloud,
            groq_model=groq_model,
            sql_context=sql_context
        )
        
        if not gen_result.get("success"):
            return {
                "success": False,
                "question": question,
                "sql": None,
                "valid": False,
                "errors": [gen_result.get("error", "Error desconocido")],
                "columns": None,
                "rows": None,
                "row_count": 0,
                "tables": None,
                "params": None,
                "rag_examples": None,
                "cached": False,
                "execution_time": gen_result.get("execution_time"),
                "model_used": gen_result.get("model_used", model),
                "error": gen_result.get("error")
            }
        
        sql = gen_result["sql"]
        
        # Ejecutar SQL
        exec_result = self.execute_sql(sql, validate=validate_before_execute)
        
        return {
            "success": exec_result.get("success", False),
            "question": question,
            "sql": sql,
            "valid": exec_result.get("success", False),
            "errors": exec_result.get("errors"),
            "warnings": exec_result.get("warnings"),
            "columns": exec_result.get("columns"),
            "rows": exec_result.get("rows"),
            "row_count": exec_result.get("row_count", 0),
            "tables": gen_result.get("tables_detected"),
            "params": gen_result.get("params_detected"),
            "rag_examples": gen_result.get("rag_examples"),
            "cached": gen_result.get("cached", False),
            "execution_time": gen_result.get("execution_time", 0) + exec_result.get("execution_time", 0),
            "model_used": gen_result.get("model_used", model),
            "error": exec_result.get("error")
        }


sql_generator = SQLGeneratorService()
