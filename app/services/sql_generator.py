import requests
import re
import json
import time
import sqlite3
from typing import Optional, Dict, Any
from datetime import datetime

from ..domain_map import DOMAIN_MAP
from ..sql_test import ParameterExtractor, extract_sql, detect_tables, get_schema_sql, generate_join_hints


def get_rag_examples():
    """Lazy load RAG solo cuando se necesita."""
    try:
        from ..sql_test import RAG
        if hasattr(RAG, 'examples'):
            return RAG
        return None
    except Exception:
        return None


class SQLGeneratorService:
    def __init__(self):
        self.ollama_url = "http://localhost:11434/api/generate"
        self.ollama_timeout = 900
        self.ollama_cloud_timeout = 120
    
    def generate_sql(
        self,
        question: str,
        model: str = "deepseek-coder-1.7b-instruct",
        use_rag: bool = True,
        prompt_mode: str = "minimal"
    ) -> Dict[str, Any]:
        start_time = time.time()
        
        try:
            conn = sqlite3.connect("/home/germanl/database/databaseuno.sqlite")
            cursor = conn.cursor()
            
            params = ParameterExtractor.extract(question)
            ParameterExtractor.load_catalogs(cursor)
            
            tables = detect_tables(question, ["ventas", "detalle_venta", "products", "categorias", "inventories"])
            
            schema = get_schema_sql(cursor, tables)
            join_hints = generate_join_hints(tables)
            
            examples_text = ""
            if use_rag:
                rag = get_rag_examples()
                if rag:
                    try:
                        examples = rag.retrieve(question, top_k=2)
                        examples_text = rag.format_context(examples)
                    except Exception:
                        examples_text = ""
            
            from ..sql_test import build_prompt
            
            prompt = build_prompt(
                question=question,
                schema=schema,
                join_hints=join_hints,
                examples_text=examples_text,
                params=params,
                cursor=cursor,
                tables=tables,
                prompt_mode=prompt_mode
            )
            
            is_cloud = "cloud" in model.lower()
            timeout = self.ollama_cloud_timeout if is_cloud else self.ollama_timeout
            
            payload = {
                "model": model,
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": 0.1,
                    "top_p": 0.9,
                    "num_predict": 500
                }
            }
            
            response = requests.post(self.ollama_url, json=payload, timeout=timeout)
            response.raise_for_status()
            
            result = response.json()
            raw_sql = extract_sql(result.get("response", ""))
            
            if not raw_sql:
                raw_sql = result.get("response", "").strip()
            
            execution_time = time.time() - start_time
            
            conn.close()
            
            return {
                "success": True,
                "sql": raw_sql,
                "question": question,
                "model_used": model,
                "tables_detected": tables,
                "params_detected": params,
                "prompt_mode": prompt_mode,
                "execution_time": execution_time,
                "timestamp": datetime.now().isoformat()
            }
        
        except requests.exceptions.RequestException as e:
            return {
                "success": False,
                "error": f"Error conectando con Ollama: {str(e)}",
                "sql": None
            }
        except Exception as e:
            return {
                "success": False,
                "error": f"Error generando SQL: {str(e)}",
                "sql": None
            }


sql_generator = SQLGeneratorService()
