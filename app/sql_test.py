# ============================================================
# ASISTENTE SQL v6.0
# RAG VECTORIAL EMBEDDINGS + EXTRACTOR DE PARÁMETROS + SQL PLAN CACHE
# ============================================================

import os
import re
import json
import sqlite3
import requests
import pandas as pd
import sqlparse
from datetime import datetime
from tabulate import tabulate
import time
import math
import subprocess
import sys
import argparse
import shutil
import Levenshtein
import getpass

# Groq import (optional - only needed when using Groq mode)
try:
    from groq import Groq
    GROQ_AVAILABLE = True
except ImportError:
    GROQ_AVAILABLE = False
    Groq = None

# ============================================================
# DEPENDENCIAS RAG
# ============================================================

def install_dependencies():
    """Instala dependencias de RAG si no están disponibles."""
    deps = ['sentence-transformers', 'faiss-cpu', 'numpy']
    for dep in deps:
        try:
            if dep == 'sentence-transformers':
                __import__('sentence_transformers')
            elif dep == 'faiss-cpu':
                __import__('faiss')
            else:
                __import__(dep)
        except ImportError:
            print(f"📦 Instalando '{dep}'...")
            subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", dep])
            print(f"✅ {dep} instalado")

# Intentar importar librerías RAG
try:
    from sentence_transformers import SentenceTransformer
    import faiss
    import numpy as np
    RAG_AVAILABLE = True
except ImportError:
    RAG_AVAILABLE = False
    print("⚠️ Instalando dependencias RAG...")
    install_dependencies()
    try:
        from sentence_transformers import SentenceTransformer
        import faiss
        import numpy as np
        RAG_AVAILABLE = True
    except ImportError:
        RAG_AVAILABLE = False
        SentenceTransformer = None
        faiss = None
        np = None

# ============================================================
# CONFIGURACIÓN
# ============================================================

import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = "/home/germanl/Code/sqlitequery-project/database/database.sqlite"
OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL_NAME = "deepseek-coder-1.7b-instruct"

FAST_MODE = True
STRICT_FALLBACK = True

FAST_MAX_TOKENS = 250
STRICT_MAX_TOKENS = 700

SQL_CACHE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sql_plan_cache.json")
OLLAMA_TIMEOUT = 900  # segundos, por defecto 15 minutos para modelos lentos
OLLAMA_CLOUD_TIMEOUT = 120  # segundos para modelos cloud (más rápidos)
USE_RAG = True  # Toggle para habilitar/deshabilitar RAG en tiempo de ejecución
PROMPT_MODE = "minimal"  # full=todo, schema=solo esquema, minimal=compact+reglas, qwen=ultra-minimal
USE_CLOUD = False  # Toggle para usar modelo cloud
USE_GROQ = False  # Toggle para usar Groq en lugar de Ollama
GROQ_MODEL = "llama-3.3-70b-versatile"  # Modelo Groq por defecto
GROQ_CONFIG_PATH = os.path.expanduser("~/.groq_config")  # Archivo para guardar API key
# GROQ_API_KEY se obtiene de variable de ambiente o archivo de configuración

os.environ["OMP_NUM_THREADS"] = "4"
os.environ["OLLAMA_NUM_THREAD"] = "4"

# Perfiles de modelos y Modelfiles locales
MODEL_PROFILES = {
    "fast": {
        "model_name": "deepseek-coder-1.7b-instruct",
        "modelfile": "modelfiles/deepseek-coder-1.7b.Modelfile",
        "is_cloud": False
    },
    "stable": {
        "model_name": "deepseek-coder-1.3b-instruct",
        "modelfile": "modelfiles/deepseek-coder-1.3b.Modelfile",
        "is_cloud": False
    },
    "qwen": {
        "model_name": "qwen-1.7b",
        "modelfile": "modelfiles/qwen-1.7b.Modelfile",
        "is_cloud": False
    },
    "groq": {
        "model_name": "llama-3.3-70b-versatile",
        "modelfile": None,
        "is_cloud": True,
        "is_groq": True,
        "groq_model": "llama-3.3-70b-versatile",
        "description": "Groq Cloud - Llama 3.3 70B Versatile"
    },
    "cloud-qwen": {
        "model_name": "qwen3-coder-next:cloud",
        "modelfile": None,
        "is_cloud": True,
        "description": "Qwen3 Coder Next Cloud (80B MoE, 3B activos)"
    },
    "cloud-deepseek": {
        "model_name": "deepseek-v3.1:671b-cloud",
        "modelfile": None,
        "is_cloud": True,
        "description": "DeepSeek V3.1 Cloud (671B)"
    }
}

def verify_modelfile(path: str) -> bool:
    """Verifica existencia del Modelfile seleccionado."""
    return os.path.exists(path)

def copy_modelfile_to_root(src: str) -> bool:
    """Copia el Modelfile seleccionado al archivo `Modelfile` en repo root.
    Devuelve True si la copia fue exitosa o si el archivo ya existe y es igual.
    """
    dest = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'Modelfile')
    try:
        shutil.copy2(src, dest)
        print(f"✅ Modelfile activo copiado a: {dest}")
        return True
    except Exception as e:
        print(f"⚠️ No se pudo copiar Modelfile: {e}")
        return False

# ============================================================
# RAG VECTORIAL CON EMBEDDINGS
# ============================================================

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
KNOWLEDGE_PATH = os.path.join(SCRIPT_DIR, "knowledge_base_vectorial.json")

class SQLRAGManager:
    """Gestiona la recuperación de ejemplos y reglas usando embeddings vectoriales."""
    
    def __init__(self, model_name='paraphrase-multilingual-MiniLM-L12-v2'):
        self.model = None
        self.index = None
        self.knowledge_base = []
        self.examples = []
        self.rules = []
        
        if not RAG_AVAILABLE:
            print("⚠️ Librerías RAG no disponibles. Usando modo básico.")
            return
            
        print(f"🧠 Inicializando motor RAG con modelo: {model_name}")
        try:
            self.model = SentenceTransformer(model_name)
        except Exception as e:
            print(f"⚠️ Error cargando modelo RAG: {e}. Usando modo básico.")
            self.model = None
    
    def load_knowledge(self, file_path):
        """Carga la base de conocimiento y construye el índice FAISS."""
        if not os.path.exists(file_path):
            print(f"⚠️ Base de conocimiento no encontrada en {file_path}")
            return
        
        with open(file_path, 'r', encoding='utf-8') as f:
            self.knowledge_base = json.load(f)
        
        # Separar ejemplos y reglas
        self.examples = [kb for kb in self.knowledge_base if kb.get("type") == "example"]
        self.rules = [kb for kb in self.knowledge_base if kb.get("type") == "rule"]
        
        print(f"📚 Base de conocimiento cargada:")
        print(f"   - {len(self.examples)} ejemplos")
        print(f"   - {len(self.rules)} reglas")
        
        if not RAG_AVAILABLE or self.model is None:
            print("⚠️ Usando modo básico sin embeddings")
            return
            
        # Preparar textos para embedding
        texts = []
        for item in self.examples:
            # Combinar pregunta y razonamiento para mejor búsqueda semántica
            text = f"{item.get('question', '')} {item.get('reasoning', '')}"
            texts.append(text)
                
        if not texts:
            return
        
        # Generar embeddings
        try:
            print(f"🔢 Generando embeddings para {len(texts)} ejemplos...")
            embeddings = self.model.encode(texts, show_progress_bar=False)
            embeddings = np.array(embeddings).astype('float32')
            
            # Crear índice FAISS
            if faiss is None:
                print("⚠️ FAISS no disponible")
                return
            dimension = embeddings.shape[1]
            self.index = faiss.IndexFlatL2(dimension)
            self.index.add(embeddings)
            print(f"✅ Índice RAG creado con {len(texts)} elementos (dim: {dimension})")
        except Exception as e:
            print(f"⚠️ Error creando índice RAG: {e}")
            self.index = None
        
    def _normalize_text(self, text):
        """Normaliza texto quitando acentos y convirtiendo a minúsculas."""
        import unicodedata
        text = text.lower().strip()
        # Quitar acentos
        text = ''.join(c for c in unicodedata.normalize('NFD', text)
                      if unicodedata.category(c) != 'Mn')
        return text
    
    def _find_exact_match(self, query):
        """Busca coincidencia exacta (ignorando acentos) o muy similar (fuzzy > 90%)."""
        query_norm = self._normalize_text(query)
        
        for example in self.examples:
            ex_question = example.get('question', '')
            ex_norm = self._normalize_text(ex_question)
            
            # Coincidencia exacta
            if query_norm == ex_norm:
                return example
            
            # Coincidencia casi exacta (query contenido en ejemplo o viceversa)
            if query_norm in ex_norm or ex_norm in query_norm:
                if len(query_norm) > 10:
                    return example
            
            # Fuzzy matching para typos (sucarne vs sukarne)
            if len(query_norm) > 10 and len(ex_norm) > 10:
                similarity = Levenshtein.ratio(query_norm, ex_norm)
                if similarity > 0.90:
                    return example
        
        return None
    
    def retrieve(self, query, top_k=2):
        """Recupera ejemplos relevantes. Si hay coincidencia exacta, devuelve solo ese."""
        # Primero buscar coincidencia exacta
        exact_match = self._find_exact_match(query)
        if exact_match:
            print(f"   🎯 Coincidencia exacta encontrada: {exact_match.get('question', '')[:50]}...")
            return [exact_match]
        
        # Si no hay coincidencia exacta, usar búsqueda vectorial
        if self.index is None or self.model is None:
            results = self._keyword_search(query, top_k)
        else:
            try:
                query_embedding = self.model.encode([query]).astype('float32')
                distances, indices = self.index.search(query_embedding, top_k)
                
                results = []
                for idx in indices[0]:
                    if idx < len(self.examples):
                        results.append(self.examples[idx])
            except Exception as e:
                print(f"⚠️ Error en búsqueda RAG: {e}")
                results = self._keyword_search(query, top_k)
        
        return results
    
    def _keyword_search(self, query, top_k=3):
        """Búsqueda fallback por palabras clave."""
        q_words = set(re.findall(r'\b\w+\b', query.lower()))
        
        scored = []
        for example in self.examples:
            ex_text = f"{example.get('question', '')} {example.get('reasoning', '')}".lower()
            ex_words = set(re.findall(r'\b\w+\b', ex_text))
            
            # Calcular similitud Jaccard
            intersection = len(q_words & ex_words)
            union = len(q_words | ex_words)
            score = intersection / union if union > 0 else 0
            
            scored.append((score, example))
        
        scored.sort(key=lambda x: x[0], reverse=True)
        return [ex for _, ex in scored[:top_k]]

    def format_context(self, examples):
        """Formatea ejemplos compactos para el prompt."""
        if not examples:
            return ""
        
        parts = []
        for ex in examples:
            parts.append(f"P: {ex.get('question', '')}\nSQL: {ex.get('sql', '')}")
        
        return "---\n".join(parts)
    
    def format_rules(self):
        """No retorna reglas (ya están en strict_rules del prompt)."""
        return ""

# RAG se carga lazy (solo cuando se necesita)
RAG = None
_rag_initialized = False

def get_rag():
    """Obtiene el gestor RAG, inicializándolo si es necesario."""
    global RAG, _rag_initialized
    if not _rag_initialized:
        print("🔄 Inicializando RAG (lazy load)...")
        RAG = SQLRAGManager()
        if os.path.exists(KNOWLEDGE_PATH):
            RAG.load_knowledge(KNOWLEDGE_PATH)
        else:
            print(f"⚠️ Base de conocimiento no encontrada en {KNOWLEDGE_PATH}")
        _rag_initialized = True
    return RAG

# ============================================================
# EXTRACTOR DE PARÁMETROS
# ============================================================

class ParameterExtractor:
    """Extrae parámetros dinámicos de preguntas en lenguaje natural."""

    PATTERNS = {
        'proveedor': [
            r'^([A-Za-zÁÉÍÓÚáéíóúñ]+(?:\s+[A-Za-zÁÉÍÓÚáéíóúñ]+)?)',
            r'(?:proveedor|proveedoría)\s+(?:de\s+)?([A-Za-zÁÉÍÓÚáéíóúñ]+(?:\s+[A-Za-zÁÉÍÓÚáéíóúñ]+)?)',
            r'(?:comprado a|comprado en)\s+([A-Za-zÁÉÍÓÚáéíóúñ]+(?:\s+[A-Za-zÁÉÍÓÚáéíóúñ]+)?)',
            r'(?:le |a )\s*([A-Za-zÁÉÍÓÚáéíóúñ]+(?:\s+[A-Za-zÁÉÍÓÚáéíóúñ]+)?)\s*(?:en|el|qué|como)',
        ],
        'categoria': [
            r'(?:categoría|categoria)\s+(?:de\s+)?([A-Za-zÁÉÍÓÚáéíóúñ]+(?:\s+[A-Za-zÁÉÍÓÚáéíóúñ]+)?)',
            r'de\s+(categoría|categoria)\s+([A-Za-zÁÉÍÓÚáéíóúñ]+)',
        ],
        'producto': [
            r'(?:producto|productos?)\s+(?:llamado|llamada|nombrado|con nombre|de la marca)\s+([A-Za-zÁÉÍÓÚáéíóúñ0-9\s]+)',
            r'([A-Za-zÁÉÍÓÚáéíóúñ0-9\s]+)\s+(?:de la|de las)',
        ],
        'mes': [
            r'(?:en|del|durante|para|por)\s+(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)',
        ],
        'año': [
            r'(?:del?|en|para)\s+(20[0-9]{2})',
        ],
        'tipo_pago': [
            r'(?:pagado|pago|forma de pago)\s+(?:con|en|a través de)?\s*(contado|efectivo|transferencia|electrónico|electronico|tarjeta)',
        ],
        'tipo_producto': [
            r'(?:tipo de producto|formatos?)\s+(?:de|in)?\s*(libra|libras|paquete|paquetes|unidades)',
        ],
    }

    MESES = {
        'enero': 1, 'febrero': 2, 'marzo': 3, 'abril': 4,
        'mayo': 5, 'junio': 6, 'julio': 7, 'agosto': 8,
        'septiembre': 9, 'octubre': 10, 'noviembre': 11, 'diciembre': 12
    }

    TIPO_PAGO_VALIDOS = ['contado', 'electronico']
    TIPO_PRODUCTO_VALIDOS = ['libra', 'paquete', 'unidades']

    _proveedores = []
    _categorias = []
    _productos = []
    _loaded = False

    @classmethod
    def load_catalogs(cls, cursor):
        """Carga catálogos desde la base de datos."""
        if cls._loaded:
            return

        cls._proveedores = []
        cls._categorias = []
        cls._productos = []

        try:
            cursor.execute("SELECT DISTINCT proveedores FROM inventories WHERE proveedores IS NOT NULL AND proveedores != ''")
            cls._proveedores = [row[0] for row in cursor.fetchall()]
            print(f"   📦 {len(cls._proveedores)} proveedores cargados")
        except Exception as e:
            print(f"   ⚠️ Error cargando proveedores: {e}")

        try:
            cursor.execute("SELECT nombre FROM categorias")
            cls._categorias = [row[0] for row in cursor.fetchall()]
            print(f"   📦 {len(cls._categorias)} categorías cargadas")
        except Exception as e:
            print(f"   ⚠️ Error cargando categorías: {e}")

        try:
            cursor.execute("SELECT nombre FROM products")
            cls._productos = [row[0] for row in cursor.fetchall()]
            print(f"   📦 {len(cls._productos)} productos cargados")
        except Exception as e:
            print(f"   ⚠️ Error cargando productos: {e}")

        cls._loaded = True

    @classmethod
    def _normalize(cls, text):
        """Normaliza texto para comparación."""
        if not text:
            return ""
        import unicodedata
        text = text.lower().strip()
        text = ''.join(c for c in unicodedata.normalize('NFD', text)
                      if unicodedata.category(c) != 'Mn')
        return text

    @classmethod
    def _validate_candidate(cls, candidate, catalog, threshold=80, require_exact=False):
        """Valida un candidato contra un catálogo usando fuzzy matching.
        
        Args:
            candidate: Valor extraído de la pregunta
            catalog: Lista de valores válidos de la DB
            threshold: Umbral de similitud (0-100)
            require_exact: Si True, solo acepta match exacto
            
        Returns:
            Tupla (valor_validado, fue_validado)
        """
        if not candidate or not catalog:
            return candidate, False

        candidate_norm = cls._normalize(candidate)

        if require_exact:
            for item in catalog:
                if cls._normalize(item) == candidate_norm:
                    return item, True
            return candidate, False

        best_match = None
        best_score = 0

        for item in catalog:
            item_norm = cls._normalize(item)
            score = Levenshtein.ratio(candidate_norm, item_norm) * 100
            if score > best_score:
                best_score = score
                best_match = item

        if best_score >= threshold:
            return best_match, True

        return candidate, False

    @classmethod
    def _validate_param(cls, field, value):
        """Valida un parámetro contra su catálogo correspondiente."""
        if not value:
            return value

        if field == 'proveedor':
            if cls._proveedores:
                validated, _ = cls._validate_candidate(value, cls._proveedores, threshold=80)
                return validated
            return value

        elif field == 'categoria':
            if cls._categorias:
                validated, _ = cls._validate_candidate(value, cls._categorias, threshold=85)
                return validated
            return value

        elif field == 'producto':
            if cls._productos:
                validated, _ = cls._validate_candidate(value, cls._productos, threshold=80)
                return validated
            return value

        elif field == 'tipo_pago':
            val_norm = cls._normalize(value)
            for valid in cls.TIPO_PAGO_VALIDOS:
                if val_norm == cls._normalize(valid):
                    return valid
            if val_norm in ['efectivo', 'transferencia', 'tarjeta']:
                return 'contado'
            return value

        elif field == 'tipo_producto':
            val_norm = cls._normalize(value)
            for valid in cls.TIPO_PRODUCTO_VALIDOS:
                if val_norm == cls._normalize(valid):
                    return valid
            if val_norm in ['libras']:
                return 'libra'
            if val_norm in ['paquetes']:
                return 'paquete'
            return value

        return value

    @classmethod
    def extract(cls, question):
        """Extrae parámetros de preguntas en lenguaje natural."""
        params = {}
        q = question.lower().strip()
        words = q.split()

        # Productos conocidos que no son proveedores
        productos_known = [
            'posta de corona', 'pechuga', 'res', 'cerdo', 'pollo',
            'embutidos', 'carne', 'filete', 'costilla', 'chuleta',
            'costillar', 'pierna', 'paleta', 'posta', 'filete', 'bandeja'
        ]
        
        # Proveedores conocidos
        proveedores_known = ['sukarne', 'cacique', 'pollo', 'rico', 'carnes', 'brasas', 'fuego', 'maxi', 'pali', 'pricesmart', 'lacolonia', 'mercado', 'disanicsa', 'alavisa', 'walmart']
        
        # Categorías conocidas
        categorias_known = ['pollo', 'res', 'cerdo', 'embutidos', 'botanas', 'congelados', 'condimentos', 'refrescos']
        
        # Palabras que indican producto (no proveedor)
        palabras_producto = [
            'libras', 'cantidad', 'producto', 'productos',
            'venta', 'vendido', 'vendidos', 'top', 'ranking',
            'mas vendido', 'mejor vendido', 'cuanto', 'cuantas',
            'total', 'sumar', 'agrupar'
        ]
        
        # Detectar productos en preguntas largas
        if len(words) > 2:
            # Patrones comunes para productos
            patrones_producto = [
                r'(?:cuantas|cuantos|cuanto|cuantos?|cuantos?) libras?',
                r'(?:cuantas|cuantos|cuanto|cuantos?|cuantos?) (?:producto|productos)',
                r'(?:cuantas|cuantos|cuanto|cuantos?|cuantos?) (?:venta|ventas|vendido|vendidos)',
                r'(?:cuantas|cuantos|cuanto|cuantos?|cuantos?) (?:top|ranking)',
                r'(?:cuantas|cuantos|cuanto|cuantos?|cuantos?) (?:mas|mejor) vendido',
                r'(?:cuantas|cuantos|cuanto|cuantos?|cuantos?) (?:total|sumar|agrupar)',
                r'(?:cuantas|cuantos|cuanto|cuantos?|cuantos?) (?:cantidad|cantidad)',
                r'(?:cuantas|cuantos|cuanto|cuantos?|cuantos?) (?:libra|libras)',
            ]
            
            # Detectar si la pregunta es sobre productos (libras vendidas)
            is_producto = any(p in q for p in palabras_producto)
            
            for pattern in patrones_producto:
                if re.search(pattern, q):
                    # Si la pregunta es sobre productos, buscar productos conocidos en la pregunta
                    for producto in productos_known:
                        if producto in q:
                            params['producto'] = producto
                            break
                    break
                    
            # Si no se encontró producto, intentar con proveedores (solo si no hay indicadores de producto)
            if 'producto' not in params:
                if is_producto:
                    # Si hay palabras de producto pero no se encontró producto específico, buscar en productos DB
                    pass
                else:
                    for proveedor in proveedores_known:
                        if proveedor in q:
                            params['proveedor'] = proveedor
                            break

        # Caso 1: Pregunta corta (1-2 palabras)
        if len(words) <= 2:
            first = words[0] if words else ''
            
            if first in productos_known and is_producto:
                params['producto'] = first
            elif first in proveedores_known and not is_producto:
                params['proveedor'] = first
            elif first in categorias_known:
                params['categoria'] = first
            elif len(words) == 2:
                second = words[1]
                if first in ['proveedor', 'proveedora']:
                    params['proveedor'] = second
                elif first in ['categoria', 'categoría']:
                    params['categoria'] = second
                elif second in proveedores_known:
                    params['proveedor'] = second
                elif second in categorias_known:
                    params['categoria'] = second
                else:
                    params['proveedor'] = second
            else:
                params['proveedor'] = first

        # Caso 2: Preguntas más largas
        else:
            # Proveedor - múltiples patrones
            proveedor_patterns = [
                r'(?:proveedor|proveedora)\s+(?:de\s+)?([a-záéíóúñ\s]+?)(?:\s+cuánto|\s+cuanto|\s+cantidad|\s+productos|\s+historial|$)',
                r'(?:comprado a|en)\s+([a-záéíóúñ\s]+?)(?:\s+cuánto|\s+cuanto|\s+cantidad|$)',
                r'(?:le\s+compré?\s+a|compré?\s+a|vendí?\s+a)\s+([a-záéíóúñ\s]+)',
                r'(?:le |a)\s+([a-záéíóúñ\s]+?)\s+(?:en|que|qué|cuánto|cuanto)',
            ]
            for pattern in proveedor_patterns:
                match = re.search(pattern, q)
                if match:
                    params['proveedor'] = match.group(1).strip()
                    break
            
            if 'proveedor' not in params:
                known_proveedores = ['sukarne', 'cacique', 'rico', 'carnes', 'brasas', 'fuego']
                for word in words:
                    if word.lower() in known_proveedores:
                        params['proveedor'] = word
                        break

            # Categoría - múltiples patrones (primero para evitar conflicto con proveedor)
            categoria_patterns = [
                r'(?:categoría|categoria)\s+(?:de\s+)?([a-záéíóúñ]+(?:\s+de\s+[a-záéíóúñ]+)?)',
                r'de\s+(categoría|categoria)\s+([a-záéíóúñ]+)',
                r'de\s+(pollo|res|cerdo|embutidos|botanas|congelados|condimentos|refrescos)\b',
                r'de\s+([a-záéíóúñ]+)\s+(?:en|para|del|durante)\s+\w+',
            ]
            for pattern in categoria_patterns:
                match = re.search(pattern, q)
                if match:
                    candidate = match.group(1).strip()
                    if cls._categorias:
                        validated, matched = cls._validate_candidate(candidate, cls._categorias, threshold=85)
                        if matched:
                            params['categoria'] = validated
                            break
                    if candidate not in ['categoría', 'categoria', 'el', 'la', 'los', 'las']:
                        params['categoria'] = candidate
                        break

            # Producto
            match = re.search(r'(?:producto|productos?)\s+(?:de\s+)?([a-záéíóúñ0-9\s]+?)(?:\s+cuánto|\s+cuanto|\s+vendidas|\s+historial|$)', q)
            if match:
                params['producto'] = match.group(1).strip()

        # Mes - convertir a número de 2 dígitos (antes que N)
        for mes, num in cls.MESES.items():
            if mes in q and 'mes' not in params:
                params['mes'] = f"{num:02d}"
                break

        # Año
        match = re.search(r'20[12][0-9]', q)
        if match:
            params['año'] = match.group(0)

        # Número (N en Top N, Últimas N, etc.) - solo si hay palabras clave
        if any(kw in q for kw in ['top', 'últimas', 'ultimas', 'primeros', 'primeras', 'mejores', 'mayores', 'menos']):
            num_match = re.search(r'\b([0-9]+)\b', q)
            if num_match:
                params['N'] = num_match.group(1)
                params['n'] = num_match.group(1)

        # Stock > 0 o stock distinta de 0
        if re.search(r'stock\s+(?:mayor|mayores|superior|>)\s*0', q) or re.search(r'stock\s+(?:distinta|distinto|diferente)\s+de\s+0', q):
            params['stock_gt_0'] = True

        # Validar parámetros contra catálogos de la DB
        for field in ['proveedor', 'categoria', 'producto', 'tipo_pago', 'tipo_producto']:
            if field in params:
                params[field] = cls._validate_param(field, params[field])

        return params

    @classmethod
    def format_date_filter(cls, params):
        """Genera filtro de fecha basado en parámetros extraídos."""
        if 'año' in params and 'mes' not in params:
            year = params['año']
            return {
                'detected': True,
                'start': f"{year}-01-01",
                'end': f"{year}-12-31",
                'desc': f"Año {year}"
            }
        elif 'mes' in params:
            month_val = params['mes']
            
            # Convertir mes a número si es string
            if isinstance(month_val, str):
                if month_val.isdigit():
                    month = int(month_val)
                elif month_val.lower() in cls.MESES:
                    month = cls.MESES[month_val.lower()]
                else:
                    return {'detected': False, 'start': None, 'end': None, 'desc': None}
            else:
                month = int(month_val)
            
            year = int(params.get('año', datetime.now().year))
            import calendar
            last_day = calendar.monthrange(year, month)[1]
            month_name = list(cls.MESES.keys())[month - 1]
            return {
                'detected': True,
                'start': f"{year}-{month:02d}-01",
                'end': f"{year}-{month:02d}-{last_day}",
                'desc': f"{month_name.capitalize()} {year}"
            }
        return {'detected': False, 'start': None, 'end': None, 'desc': None}



# ============================================================
# JOIN GRAPH
# ============================================================

JOIN_GRAPH = {
    "ventas": {"detalle_venta": "ventas.id = detalle_venta.venta_id"},
    "detalle_venta": {
        "ventas": "detalle_venta.venta_id = ventas.id",
        "products": "detalle_venta.producto_id = products.producto_id"
    },
    "products": {
        "categorias": "products.categoria_id = categorias.id",
        "inventories": "products.producto_id = inventories.producto_id",
        "detalle_venta": "products.producto_id = detalle_venta.producto_id"
    },
    "categorias": {
        "products": "categorias.id = products.categoria_id",
        "inventories": "categorias.id = inventories.categoria_id"
    },
    "inventories": {
        "products": "inventories.producto_id = products.producto_id",
        "categorias": "inventories.categoria_id = categorias.id"
    }
}

PROHIBITED = ["INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "TRUNCATE"]

# ============================================================
# UTILIDADES
# ============================================================

def print_header(title):
    print(f"\n{'='*70}\n🔹 {title}\n{'='*70}")

def extract_sql(text):
    text = re.sub(r"```sql|```", "", text)
    m = re.search(r"(SELECT.*?;)", text, re.I | re.S)
    return m.group(1).strip() if m else None

def enforce_safe_sql(sql):
    if any(word.lower() in sql.lower() for word in PROHIBITED):
        raise ValueError("SQL no permitido")
    return sql

def format_sql(sql):
    return sqlparse.format(sql, reindent=True, keyword_case="upper")

def extract_tables_from_sql(sql):
    """Extrae las tablas usadas en un SQL generado."""
    # Buscar tablas después de FROM, JOIN
    tables = set()
    
    # FROM tabla o FROM tabla alias
    from_matches = re.findall(r'\bFROM\s+(\w+)', sql, re.IGNORECASE)
    tables.update(from_matches)
    
    # JOIN tabla o JOIN tabla alias
    join_matches = re.findall(r'\bJOIN\s+(\w+)', sql, re.IGNORECASE)
    tables.update(join_matches)
    
    return list(tables)

def validate_sql_columns(cursor, sql, tables):
    errors = []
    table_cols = {}
    for t in tables:
        cursor.execute(f"PRAGMA table_info({t})")
        table_cols[t] = {row[1] for row in cursor.fetchall()}

    for t in tables:
        if t == "products" and "id" in table_cols[t]:
            table_cols[t].add("producto_id")

    col_pattern = re.findall(r'(\w+)\.(\w+)', sql)
    for table, col in col_pattern:
        if table in table_cols and col not in table_cols[table]:
            errors.append(f"Columna '{table}.{col}' no existe")

    return errors

def fix_sql_join_products(sql, tables, cursor=None):
    if "products" not in tables:
        return sql

    # Corregir errores comunes del modelo
    sql = re.sub(r'\bproducts\.id\b', 'products.producto_id', sql, flags=re.IGNORECASE)
    sql = re.sub(r'(\w+)\.productouser_id\b', r'\1.producto_id', sql, flags=re.IGNORECASE)
    sql = re.sub(r'(\w+)\.producto_user_id\b', r'\1.producto_id', sql, flags=re.IGNORECASE)
    # Solo corregir products.id o p.id, NO c.id (categorias) ni otros alias
    sql = re.sub(r'= (products)\.id\b', r'= \1.producto_id', sql, flags=re.IGNORECASE)
    sql = re.sub(r'= (p)\.id\b', r'= \1.producto_id', sql, flags=re.IGNORECASE)
    sql = re.sub(r'(\s+)p\.id(\s*=)', r'\1p.producto_id\2', sql)
    sql = re.sub(r'(\s+)p\.id(\s+GROUP|\s+ORDER|\s+LIMIT|\s*;)', r'\1p.producto_id\2', sql)

    return sql

def fix_sql_categories(sql, tables):
    if "categorias" not in tables:
        return sql

    has_from_cat = re.search(r'FROM\s+categorias\s+\w+', sql, re.IGNORECASE)

    if re.search(r'categor', sql, re.IGNORECASE):
        sql = re.sub(r'GROUP\s+BY\s+(\w+\.)?categoria_id\b', 'GROUP BY c.id', sql, flags=re.IGNORECASE)
        sql = re.sub(r'GROUP\s+BY\s+p\.categoria_id\b', 'GROUP BY c.id', sql, flags=re.IGNORECASE)

        if not has_from_cat and not re.search(r'JOIN\s+categorias', sql, re.IGNORECASE):
            sql = re.sub(r'(JOIN\s+products\s+p\s+ON[^\n]+)', r'\1\nJOIN categorias c ON p.categoria_id = c.id', sql, flags=re.IGNORECASE)

    return sql

    if re.search(r'categor', sql, re.IGNORECASE):
        sql = re.sub(r'GROUP\s+BY\s+(\w+\.)?categoria_id\b', 'GROUP BY c.id', sql, flags=re.IGNORECASE)
        sql = re.sub(r'GROUP\s+BY\s+p\.categoria_id\b', 'GROUP BY c.id', sql, flags=re.IGNORECASE)

        if not re.search(r'categorias\s+c\b|JOIN\s+categorias', sql, re.IGNORECASE):
            sql = re.sub(r'(JOIN\s+products\s+p\s+ON[^\n]+)', r'\1\nJOIN categorias c ON p.categoria_id = c.id', sql, flags=re.IGNORECASE)

        # Desactivado: el modelo ya genera SQL correcto, no agregar alias automáticamente
        # if re.search(r'SELECT\s+.*categoria', sql, re.IGNORECASE) and not re.search(r'c\.nombre', sql, re.IGNORECASE):
        #     sql = re.sub(r'(SELECT\s+)(.*?)(\s+GROUP\s+BY)', r'\1c.nombre AS categoria, \2\3', sql, flags=re.IGNORECASE)

    return sql


def postprocess_sql(sql, tables, params):
    """Correcciones finales al SQL generado por el LLM:
    - Inserta JOIN categorias c ON p.categoria_id = c.id si se usa `c.` y no existe el JOIN.
    - Normaliza comparaciones con `strftime('%Y-%m', ...)` cuando el RHS tiene formato YYYY-MM-DD o aplica BETWEEN si hay contexto de fecha.
    """
    # Asegurarse de que si aparece c.<col> exista el JOIN a categorias
    try:
        uses_c = re.search(r"\bc\.", sql, re.IGNORECASE)
        has_join_cat = re.search(r'JOIN\s+categorias', sql, re.IGNORECASE)
        has_from_cat = re.search(r'FROM\s+categorias\s+\w+', sql, re.IGNORECASE)
        
        # Solo agregar JOIN si usa c. Y NO hay FROM categorias Y NO hay JOIN categorias
        if uses_c and not has_from_cat and not has_join_cat:
            join_stmt = "JOIN categorias c ON p.categoria_id = c.id"
            # Insertar antes de WHERE / GROUP BY / ORDER BY si existe, sino antes del ; final
            if re.search(r"\bWHERE\b", sql, re.IGNORECASE):
                sql = re.sub(r"(\bWHERE\b)", join_stmt + "\n\1", sql, flags=re.IGNORECASE)
            elif re.search(r"\bGROUP BY\b", sql, re.IGNORECASE):
                sql = re.sub(r"(\bGROUP BY\b)", join_stmt + "\n\1", sql, flags=re.IGNORECASE)
            elif re.search(r"\bORDER BY\b", sql, re.IGNORECASE):
                sql = re.sub(r"(\bORDER BY\b)", join_stmt + "\n\1", sql, flags=re.IGNORECASE)
            else:
                sql = sql.rstrip()
                if sql.endswith(';'):
                    sql = sql[:-1] + "\n" + join_stmt + ";"
                else:
                    sql = sql + "\n" + join_stmt
    except Exception:
        pass

    # Corregir comparaciones strftime que tengan una fecha completa RHS 'YYYY-MM-DD'
    try:
        def _fix_strftime(rhs_match):
            full = rhs_match.group(0)
            col = rhs_match.group(1)
            date_rhs = rhs_match.group(2).strip("'\"")
            if re.match(r"\d{4}-\d{2}-\d{2}$", date_rhs):
                yyyy_mm = date_rhs[:7]
                return f"strftime('%Y-%m', {col}) = '{yyyy_mm}'"
            return full

        sql = re.sub(r"strftime\('%Y-%m',\s*([^\)]+)\)\s*=\s*(['\"](\d{4}-\d{2}-\d{2})['\"])",
                     _fix_strftime, sql, flags=re.IGNORECASE)
    except Exception:
        pass

    # Si tenemos contexto de fecha detectado, reemplazar comparaciones strftime por BETWEEN start/end
    try:
        date_ctx = ParameterExtractor.format_date_filter(params)
        if date_ctx.get('detected'):
            start = date_ctx['start']
            end = date_ctx['end']
            # Reemplazar expresiones del tipo: strftime('%Y-%m', X) = 'YYYY-MM' -> X BETWEEN start AND end
            sql = re.sub(r"strftime\('%Y-%m',\s*([^\)]+)\)\s*=\s*['\"](\d{4}-\d{2})['\"]",
                         lambda m: f"{m.group(1)} BETWEEN '{start}' AND '{end}'",
                         sql, flags=re.IGNORECASE)
    except Exception:
        pass

    return sql

def improve_sql_aliases(sql, question):
    return sql

# ============================================================
# SQL CACHE
# ============================================================

def load_sql_cache():
    if os.path.exists(SQL_CACHE_PATH):
        try:
            with open(SQL_CACHE_PATH, "r") as f:
                return json.load(f)
        except:
            pass
    return {}

def save_sql_cache(cache):
    with open(SQL_CACHE_PATH, "w") as f:
        json.dump(cache, f, indent=2)

def normalize_question(question):
    q = question.lower()
    q = re.sub(r"\d{4}-\d{2}-\d{2}", "DATE", q)
    q = re.sub(r"\b(" + "|".join(ParameterExtractor.MESES.keys()) + r")\b", "MES", q)
    q = re.sub(r"\d+", "N", q)
    return q.strip()

# ============================================================
# JOIN HINT GENERATOR
# ============================================================

def generate_join_hints(tables):
    hints = []
    visited = set()
    for t in tables:
        if t in JOIN_GRAPH:
            for target, rule in JOIN_GRAPH[t].items():
                if target in tables:
                    key = frozenset([t, target])
                    if key not in visited:
                        hints.append(rule)
                        visited.add(key)
    return "\n".join(hints)

# ============================================================
# CONTEXTO
# ============================================================

def detect_tables(question, all_tables):
    """Detecta tablas basándose en keywords de la pregunta usando domain_map."""
    from domain_map import DOMAIN_MAP
    
    q = question.lower()
    tables = set()
    
    for keyword, info in DOMAIN_MAP.items():
        if keyword in q:
            tables.add(info['table'])
            if 'tables' in info:
                tables.update(info['tables'])
    
    tables = list(tables)
    return tables if tables else all_tables[:2]

def get_schema_sql(cursor, tables):
    schema = ""
    for t in tables:
        cursor.execute(f"PRAGMA table_info({t})")
        cols = cursor.fetchall()
        cols_fmt = ", ".join([f"{c[1]} {c[2]}" for c in cols])
        schema += f"CREATE TABLE {t} ({cols_fmt});\n"
        cursor.execute(f"PRAGMA foreign_key_list({t})")
        fks = cursor.fetchall()
        for fk in fks:
            schema += f"  FOREIGN KEY ({fk[3]}) REFERENCES {fk[2]}({fk[4]})\n"
        if fks:
            schema += ";\n"
    return schema

def get_schema_json(cursor):
    """Genera esquema de las tablas principales en formato JSON con columnas, tipos y foreign keys."""
    # Solo tablas relevantes para consultas de negocio
    relevant_tables = ['products', 'inventories', 'categorias', 'detalle_venta', 'ventas']
    
    schema = {}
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

# ============================================================
# PROMPTS
# ============================================================

def build_prompt(question, schema, join_hints, examples_text, params, cursor=None, tables=None, prompt_mode="full", sql_context=None):
    """Construye el prompt según el modo configurado."""
    global PROMPT_MODE
    
    date_ctx = ParameterExtractor.format_date_filter(params)
    
    # Mode: cloud - esquema completo JSON + pregunta (sin RAG, sin ejemplos, sin detección de tablas)
    if prompt_mode == "cloud" and cursor is not None:
        schema_json = get_schema_json(cursor)
        
        prompt = f"""Eres un generador de SQL SQLite. Genera SOLO la consulta SQL, nada más.

REGLAS OBLIGATORIAS:
1. NOMBRES DE TABLAS: Copia EXACTAMENTE los nombres del esquema JSON. Ejemplo: inventories (NO inventarios, NO inventario)
2. NOMBRES DE COLUMNAS: Copia EXACTAMENTE los nombres del esquema JSON. Ejemplo: cantidad_libras, proveedores
3. VALORES DE TEXTO: Usa EXACTAMENTE los valores de la pregunta. Ejemplo: 'SUKARNE' si dice SUKARNE
4. ALIAS: Usa alias descriptivos para columnas calculadas

Esquema de la base de datos:
{schema_json}

Pregunta: {question}
SQL:"""
        return prompt
    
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
    if date_ctx['detected']:
        date_instruction = f"\nFiltro fecha: WHERE fecha BETWEEN '{date_ctx['start']}' AND '{date_ctx['end']}'"
    
    # Si tenemos contexto conversacional y es un follow-up, priorizarlo sobre ejemplos RAG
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
    
    # Mode: minimal - esquema compacto + reglas
    if prompt_mode == "minimal" and cursor is not None and tables is not None:
        schema_minimal = ""
        for t in tables:
            cursor.execute(f"PRAGMA table_info({t})")
            cols = cursor.fetchall()
            col_names = ", ".join([c[1] for c in cols])
            schema_minimal += f"{t}: {col_names}\n"
        
        prompt = f"""Genera SOLAMENTE la consulta SQL SQLite.
        
TABLAS: {", ".join(tables)}
{schema_minimal}
REGLAS:
- products.producto_id (NO products.id)
- categorias JOIN products ON products.categoria_id = categorias.id
- strftime('%Y-%m', fecha) para filtrar por mes
- GROUP BY y ORDER BY col DESC LIMIT N para Top N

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
        
        return prompt
    
    # Mode: qwen - esquema mínimo + reglas para sql-qwen
    if prompt_mode == "qwen" and cursor is not None and tables is not None:
        schema_minimal = ""
        for t in tables:
            cursor.execute(f"PRAGMA table_info({t})")
            cols = cursor.fetchall()
            col_names = ", ".join([c[1] for c in cols])
            schema_minimal += f"{t}: {col_names}\n"
        
        prompt = f"""Genera SOLAMENTE la consulta SQL SQLite.
        
TABLAS: {", ".join(tables)}
{schema_minimal}
REGLAS:
- products.producto_id (NO products.id)
- categorias.nombre (nombre de categoría)
- ventas: id, fecha, total
- detalle_venta: venta_id, producto_id, cantidad, precio_unitario
- categorias JOIN products ON products.categoria_id = categorias.id
- JOIN ventas->detalle_venta(venta_id), detalle_venta->products(producto_id)
- strftime('%Y-%m', fecha) para filtrar por mes
 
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
        
        return prompt
    
    # Mode: full - todo incluido (default)
    prompt = f"""Eres un experto en bases de datos SQLite y debes generar una consulta SQL precisa basada en la pregunta proporcionada.
    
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
    return prompt
    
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
    if date_ctx['detected']:
        date_instruction = f"\nFiltro fecha: WHERE fecha BETWEEN '{date_ctx['start']}' AND '{date_ctx['end']}'"

    # Mode: minimal - esquema compacto + reglas
    if prompt_mode == "minimal" and cursor is not None and tables is not None:
        schema_minimal = ""
        for t in tables:
            cursor.execute(f"PRAGMA table_info({t})")
            cols = cursor.fetchall()
            col_names = ", ".join([c[1] for c in cols])
            schema_minimal += f"{t}: {col_names}\n"
        
        prompt = f"""Genera SOLAMENTE la consulta SQL SQLite.

TABLAS: {", ".join(tables)}
{schema_minimal}
REGLAS:
- products.producto_id (NO products.id)
- categorias JOIN products ON products.categoria_id = categorias.id
- strftime('%Y-%m', fecha) para filtrar por mes
- GROUP BY y ORDER BY col DESC LIMIT N para Top N

Pregunta: {question}
SQL:"""
        
        # Si hay coincidencia exacta, agregar 1 ejemplo relevante
        if RAG_AVAILABLE and RAG.examples:
            exact_match = RAG._find_exact_match(question)
            if exact_match:
                prompt += f"\n\nSIGUE ESTE PATRÓN:\n{exact_match.get('sql', '')}"
        
        return prompt

    # Mode: qwen - esquema mínimo + reglas para sql-qwen
    if prompt_mode == "qwen" and cursor is not None and tables is not None:
        schema_minimal = ""
        for t in tables:
            cursor.execute(f"PRAGMA table_info({t})")
            cols = cursor.fetchall()
            col_names = ", ".join([c[1] for c in cols])
            schema_minimal += f"{t}: {col_names}\n"
        
        prompt = f"""Genera SOLAMENTE la consulta SQL SQLite.

TABLAS: {", ".join(tables)}
{schema_minimal}
REGLAS:
- products.producto_id (NO products.id)
- categorias.nombre (nombre de categoría)
- ventas: id, fecha, total
- detalle_venta: venta_id, producto_id, cantidad, precio_unitario
- categorias JOIN products ON products.categoria_id = categorias.id
- JOIN ventas->detalle_venta(venta_id), detalle_venta->products(producto_id)
- strftime('%Y-%m', fecha) para filtrar por mes

Pregunta: {question}
SQL:"""
        
        # Si hay coincidencia exacta, agregar 1 ejemplo relevante
        if RAG.examples:
            exact_match = RAG._find_exact_match(question)
            if exact_match:
                prompt += f"\n\nSIGUE ESTE PATRÓN:\n{exact_match.get('sql', '')}"
        
        return prompt

    # Mode: groq - mismo esquema que qwen para Groq API
    if prompt_mode == "groq" and cursor is not None and tables is not None:
        schema_minimal = ""
        for t in tables:
            cursor.execute(f"PRAGMA table_info({t})")
            cols = cursor.fetchall()
            col_names = ", ".join([c[1] for c in cols])
            schema_minimal += f"{t}: {col_names}\n"

        prompt = f"""Genera SOLAMENTE la consulta SQL SQLite.

TABLAS: {", ".join(tables)}
{schema_minimal}
REGLAS:
- products.producto_id (NO products.id)
- categorias.nombre (nombre de categoría)
- ventas: id, fecha, total
- detalle_venta: venta_id, producto_id, cantidad, precio_unitario
- categorias JOIN products ON products.categoria_id = categorias.id
- JOIN ventas->detalle_venta(venta_id), detalle_venta->products(producto_id)
- strftime('%Y-%m', fecha) para filtrar por mes

Pregunta: {question}
SQL:"""

        # Si hay coincidencia exacta, agregar 1 ejemplo relevante
        if RAG.examples:
            exact_match = RAG._find_exact_match(question)
            if exact_match:
                prompt += f"\n\nSIGUE ESTE PATRÓN:\n{exact_match.get('sql', '')}"

        return prompt

    # Mode: schema - esquema completo + reglas (sin ejemplos RAG)
    if prompt_mode == "schema":
        prompt = f"""Genera SOLAMENTE la consulta SQL para responder esta pregunta.

ESQUEMA:
{schema}

JOINS:
{join_hints}

{strict_rules}
{date_instruction}

Pregunta: {question}
SQL:"""
        return prompt

    # Mode: full - todo incluyendo ejemplos RAG
    prompt = f"""Genera SOLAMENTE la consulta SQL para responder esta pregunta.

ESQUEMA:
{schema}

JOINS:
{join_hints}

{strict_rules}
{date_instruction}

EJEMPLOS:
{examples_text}

Pregunta: {question}
SQL:"""
    return prompt

# ============================================================
# OLLAMA CLIENT
# ============================================================

def check_ollama_connection():
    """Verifica si Ollama está respondiendo."""
    try:
        r = requests.get("http://localhost:11434/api/tags", timeout=5)
        if r.status_code == 200:
            models = r.json().get("models", [])
            model_names = [m.get("name", "") for m in models]
            is_cloud = MODEL_NAME.endswith(":cloud")
            
            if MODEL_NAME in model_names or f"{MODEL_NAME}:latest" in model_names:
                if is_cloud:
                    return True, f"✅ Modelo cloud {MODEL_NAME} disponible"
                return True, f"✅ Modelo {MODEL_NAME} disponible"
            else:
                return False, f"⚠️ Modelo {MODEL_NAME} no encontrado. Modelos disponibles: {model_names}"
        return False, f"⚠️ Ollama respondió con status {r.status_code}"
    except Exception as e:
        return False, f"❌ Ollama no responde: {e}"

def ollama_generate(prompt, max_tokens):
    """Genera SQL usando Ollama sin límite de tiempo."""
    is_cloud = MODEL_NAME.endswith(":cloud") if MODEL_NAME else False
    timeout = OLLAMA_CLOUD_TIMEOUT if is_cloud else OLLAMA_TIMEOUT
    
    payload = {
        "model": MODEL_NAME,
        "prompt": prompt,
        "temperature": 0.1,
        "num_predict": max_tokens,
        "stream": True
    }

    start_time = time.time()

    try:
        model_type = "☁️ CLOUD" if is_cloud else "🏠 LOCAL"
        print(f"⏳ Enviando a Ollama ({model_type})... timeout={timeout}s")
        r = requests.post(OLLAMA_URL, json=payload, timeout=timeout, stream=True)
        r.raise_for_status()

        text = ""
        for line in r.iter_lines(decode_unicode=True):
            if not line:
                continue
            chunk = ""
            try:
                j = json.loads(line)
                chunk = j.get("response", "") or j.get("text", "") or j.get("output", "")
            except Exception:
                chunk = line if isinstance(line, str) else (line.decode("utf-8") if isinstance(line, bytes) else str(line))

            if chunk:
                text += chunk
                print(chunk, end="", flush=True)

            try:
                if re.search(r';\s*$', text):
                    try:
                        r.close()
                    except Exception:
                        pass
                    print()
                    break
            except Exception:
                pass

        elapsed = time.time() - start_time
        minutes = int(elapsed // 60)
        seconds = int(elapsed % 60)
        print()
        print(f"⏱️  🕐 Tiempo LLM (stream): {minutes}m {seconds}s")

        if not text.strip():
            print("⚠️ No se recibió contenido por streaming, intento no-stream fallback...")
            payload["stream"] = False
            rr = requests.post(OLLAMA_URL, json=payload, timeout=timeout, stream=False)
            try:
                j = rr.json()
                if isinstance(j, dict):
                    text = j.get("response", "") or rr.text
                else:
                    text = rr.text
            except Exception:
                text = rr.text

        try:
            print(f"📡 Ollama status: {r.status_code}  response_len: {len(text)}")
        except Exception:
            pass
        print(text)
        return text.strip()
    except Exception as e:
        elapsed = time.time() - start_time
        minutes = int(elapsed // 60)
        seconds = int(elapsed % 60)
        print(f"⏱️  🕐 Tiempo antes del error: {minutes}m {seconds}s")
        print(f"❌ Error: {e}")
        return ""

def groq_generate(prompt, max_tokens):
    """Genera SQL usando Groq API."""
    if not GROQ_AVAILABLE:
        print("❌ Groq no está instalado. Ejecuta: pip install groq")
        return ""
    
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        print("❌ GROQ_API_KEY no configurada. Usa --groq-api-key o exporta GROQ_API_KEY")
        return ""
    
    start_time = time.time()
    
    try:
        client = Groq(api_key=api_key)
        print(f"⏳ Enviando a Groq (modelo: {GROQ_MODEL})...")
        
        completion = client.chat.completions.create(
            model=GROQ_MODEL,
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
            max_tokens=max_tokens,
        )
        
        text = completion.choices[0].message.content or ""
        
        elapsed = time.time() - start_time
        minutes = int(elapsed // 60)
        seconds = int(elapsed % 60)
        print()
        print(f"⏱️  🕐 Tiempo Groq: {minutes}m {seconds}s")
        print(f"📡 Groq response_len: {len(text)}")
        print(text)
        
        return text.strip()
    
    except Exception as e:
        elapsed = time.time() - start_time
        minutes = int(elapsed // 60)
        seconds = int(elapsed % 60)
        print(f"⏱️  🕐 Tiempo antes del error: {minutes}m {seconds}s")
        print(f"❌ Error Groq: {e}")
        return ""

def validate_sql_for_question(question, sql):
    """Valida que el SQL responda correctamente a la pregunta.
    
    Returns:
        (is_valid, message)
    """
    q = question.lower()
    sql = sql.lower()
    
    # Detectar tipo de pregunta - orden importante
    pide_dinero = any(p in q for p in ['dinero', 'pesos', 'dolares', 'costo', 'ganancia', 'facturado', 'ingreso', 'facturación'])
    pide_precio = any(p in q for p in ['precio', 'total']) and not 'cantidad' in q
    pide_libras = any(p in q for p in ['libra', 'libras']) and not pide_dinero
    
    # Verificar SQL
    tiene_cantidad = 'cantidad' in sql and 'sum(' in sql
    tiene_precio = any(p in sql for p in ['precio_unitario', 'precio', '*', 'costo_compra'])
    
    # Si pide libras explícitamente
    if pide_libras:
        if 'cantidad *' in sql or 'precio_unitario' in sql or 'costo_compra' in sql:
            return False, "⚠️ La pregunta pide LIBRAS pero el SQL usa dinero (precio_unitario)"
        if tiene_cantidad and not tiene_precio:
            return True, "✅ SQL correcto: suma cantidad (libras)"
    
    # Si pide dinero/precio
    if pide_dinero or pide_precio:
        if not tiene_precio:
            return False, "⚠️ La pregunta pide DINERO pero el SQL no incluye precio"
        if tiene_precio:
            return True, "✅ SQL correcto: incluye precio"
    
    return None, ""

# ============================================================
# CORE
# ============================================================

def process_question(question, cursor, all_tables):
    print_header("PROCESANDO CONSULTA")
    print(f"❓ {question}")

    cache = load_sql_cache()
    key = normalize_question(question)

    if key in cache:
        print("⚡ SQL PLAN CACHE HIT")
        start_time = time.time()
        sql = cache[key]["sql"]
        df = pd.read_sql_query(sql, cursor.connection)
        elapsed = time.time() - start_time
        print(f"⏱️  DB: {elapsed:.2f}s")
        print(format_sql(sql))
        print(tabulate(df, headers="keys", tablefmt="fancy_grid", showindex=False))
        return

    # MODO CLOUD: esquema JSON completo, sin RAG, sin detección de tablas
    if PROMPT_MODE == "cloud":
        print("☁️ Modo prompt CLOUD: esquema JSON completo")
        params = {}
        tables = all_tables
        schema = ""
        join_hints = ""
        examples_text = ""
        examples = []
    else:
        params = ParameterExtractor.extract(question)
        tables = detect_tables(question, all_tables)
        schema = get_schema_sql(cursor, tables)
        join_hints = generate_join_hints(tables)
        
        print(f"📋 Tablas identificadas: {', '.join(tables)}")
        if params:
            print(f"📊 Parámetros extraídos: {params}")

        # RECUPERAR EJEMPLOS RAG
        if USE_RAG:
            print("🔍 Recuperando ejemplos relevantes con RAG...")
            examples = RAG.retrieve(question, top_k=2)
            examples_text = RAG.format_context(examples)
            if examples:
                print(f"✅ {len(examples)} ejemplo(s) recuperado(s)")
                for i, ex in enumerate(examples, 1):
                    print(f"   {i}. {ex.get('question', 'N/A')[:50]}...")
            else:
                print("⚠️ No se encontraron ejemplos relevantes")
        else:
            examples = []
            examples_text = ""
            print("⚠️ RAG deshabilitado — solo coincidencia exacta en build_prompt")

    print("🧠 Generando SQL con LLM...")
    prompt = build_prompt(question, schema, join_hints, examples_text, params, cursor, tables, PROMPT_MODE)

    if PROMPT_MODE == "cloud":
        print(f"📝 Prompt: ~{len(prompt)} caracteres (esquema JSON completo)")
    else:
        example_count = len(examples)
        print(f"📝 Prompt: ~{len(prompt)} caracteres, {example_count} ejemplo{'s' if example_count != 1 else ''} incluido{'s' if example_count != 1 else ''}")

    start_time = time.time()
    
    # Usar Groq o Ollama según corresponda
    if USE_GROQ:
        raw = groq_generate(prompt, STRICT_MAX_TOKENS)
    else:
        raw = ollama_generate(prompt, STRICT_MAX_TOKENS)
    
    elapsed = time.time() - start_time
    print(f"⏱️  LLM: {elapsed:.2f}s")

    if not raw:
        print("❌ El modelo no generó respuesta")
        return

    sql = extract_sql(raw)

    if not sql:
        print("❌ No se pudo extraer SQL de la respuesta")
        print(f"Respuesta cruda:\n{raw[:500]}...")
        return

    # Validar que el SQL sea correcto para la pregunta (libras vs dinero)
    validation_result, validation_msg = validate_sql_for_question(question, sql)
    if validation_result is False:
        print(validation_msg)
        print("🔄 Corrigiendo SQL...")
        correction_prompt = prompt + f"\n\n⚠️ {validation_msg}\nLa pregunta pide LIBRAS (cantidad), NO dinero. Usa SOLO SUM(cantidad) sin multiplicar por precio.\nCorrige el SQL:\n"
        
        if USE_GROQ:
            raw = groq_generate(correction_prompt, STRICT_MAX_TOKENS)
        else:
            raw = ollama_generate(correction_prompt, STRICT_MAX_TOKENS)
        
        sql = extract_sql(raw)
        if not sql:
            print("❌ No se pudo corregir el SQL")
            return
    
    # Procesar y validar SQL
    try:
        sql = enforce_safe_sql(sql)
        sql = fix_sql_join_products(sql, tables, cursor)
        sql = fix_sql_categories(sql, tables)
        sql = postprocess_sql(sql, tables, params)

        errors = validate_sql_columns(cursor, sql, tables)
        if errors:
            print(f"⚠️ Errores de validación: {errors}")
            print("🔄 Intentando regenerar SQL con instrucciones adicionales...")
            correction_prompt = prompt + f"\n\n⚠️ ERROR EN SQL ANTERIOR: {', '.join(errors)}\nCorrige estos errores y genera el SQL correcto:\n"
            
            if USE_GROQ:
                raw = groq_generate(correction_prompt, STRICT_MAX_TOKENS)
            else:
                raw = ollama_generate(correction_prompt, STRICT_MAX_TOKENS)
            
            sql = extract_sql(raw)
            if not sql:
                print("❌ No se pudo corregir el SQL")
                return
            sql = enforce_safe_sql(sql)
            sql = fix_sql_join_products(sql, tables, cursor)
            sql = fix_sql_categories(sql, tables)

        start_time = time.time()
        df = pd.read_sql_query(sql, cursor.connection)
        elapsed = time.time() - start_time
        print(f"⏱️  DB: {elapsed:.2f}s")

        # Guardar en cache con tablas extraídas del SQL
        cached_tables = extract_tables_from_sql(sql) if PROMPT_MODE == "cloud" else tables
        cache[key] = {"tables": cached_tables, "sql": sql}
        save_sql_cache(cache)

        print("\n" + "="*70)
        print("📊 SQL GENERADO:")
        print("="*70)
        print(format_sql(sql))
        print("\n" + "="*70)
        print("📋 RESULTADOS:")
        print("="*70)
        print(tabulate(df, headers="keys", tablefmt="fancy_grid", showindex=False))
        print(f"\n✅ {len(df)} fila(s) devuelta(s)")
        
    except Exception as e:
        print(f"❌ Error: {e}")
        if sql:
            print(f"\nSQL problemático:\n{sql}")

# ============================================================
# STRUCTURED OUTPUT (para Streamlit)
# ============================================================

def process_question_structured(question: str, cursor, all_tables: list, config: dict | None = None) -> dict:
    """Procesa pregunta y retorna estructura de datos (para Streamlit UI).
    
    Args:
        question: Pregunta en lenguaje natural
        cursor: Cursor de SQLite
        all_tables: Lista de tablas disponibles
        config: Configuración opcional con keys: use_rag, prompt_mode, model_name, use_groq, use_cloud, groq_model, sql_context, was_reformed
    
    Returns:
        dict con:
        - 'success': bool
        - 'question': str (pregunta original)
        - 'sql': str (SQL generado, None si falló)
        - 'df': DataFrame o None
        - 'tables': list (tablas usadas)
        - 'params': dict (parámetros extraídos)
        - 'rag_examples': list (ejemplos RAG recuperados)
        - 'error': str o None (mensaje de error si falló)
        - 'row_count': int (número de filas)
        - 'cached': bool (si vino del cache)
    """
    global USE_RAG, PROMPT_MODE, MODEL_NAME, USE_GROQ, USE_CLOUD, GROQ_MODEL
    
    _saved_globals = {}
    if config is not None:
        _saved_globals = {
            "USE_RAG": USE_RAG,
            "PROMPT_MODE": PROMPT_MODE,
            "MODEL_NAME": MODEL_NAME,
            "USE_GROQ": USE_GROQ,
            "USE_CLOUD": USE_CLOUD,
            "GROQ_MODEL": GROQ_MODEL,
        }
        USE_RAG = config.get("use_rag", USE_RAG)
        PROMPT_MODE = config.get("prompt_mode", PROMPT_MODE)
        MODEL_NAME = config.get("model_name", MODEL_NAME)
        USE_GROQ = config.get("use_groq", False)
        USE_CLOUD = config.get("use_cloud", False)
        GROQ_MODEL = config.get("groq_model", GROQ_MODEL)
    
    result = {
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
    
    print_header("PROCESANDO CONSULTA")
    print(f"❓ {question}")
    
    # Handle conversational context for follow-up questions
    sql_context = None
    if config and config.get("sql_context"):
        sql_context = config["sql_context"]
        print(f"🔹 Usando contexto conversacional: {sql_context.get('is_follow_up', False)}")

    cache = load_sql_cache()
    key = normalize_question(question)

    if key in cache:
        print("⚡ SQL PLAN CACHE HIT")
        start_time = time.time()
        result["sql"] = cache[key]["sql"]
        result["cached"] = True
        try:
            result["df"] = pd.read_sql_query(result["sql"], cursor.connection)
            result["success"] = True
            result["row_count"] = len(result["df"])
            elapsed = time.time() - start_time
            print(f"⏱️  DB: {elapsed:.2f}s")
            print(format_sql(result["sql"]))
            print(tabulate(result["df"], headers="keys", tablefmt="fancy_grid", showindex=False))
            return result
        except Exception as e:
            result["error"] = str(e)
            print(f"❌ Error ejecutando SQL del cache: {e}")
            return result

    if PROMPT_MODE == "cloud":
        print("☁️ Modo prompt CLOUD: esquema JSON completo")
        params = {}
        tables = all_tables
        schema = ""
        join_hints = ""
        examples_text = ""
        examples = []
    else:
        params = ParameterExtractor.extract(question)
        tables = detect_tables(question, all_tables)
        schema = get_schema_sql(cursor, tables)
        join_hints = generate_join_hints(tables)
        
        print(f"📋 Tablas identificadas: {', '.join(tables)}")
        if params:
            print(f"📊 Parámetros extraídos: {params}")

        if USE_RAG:
            print("🔍 Recuperando ejemplos relevantes con RAG...")
            examples = RAG.retrieve(question, top_k=2)
            examples_text = RAG.format_context(examples)
            result["rag_examples"] = examples
            if examples:
                print(f"✅ {len(examples)} ejemplo(s) recuperado(s)")
                for i, ex in enumerate(examples, 1):
                    print(f"   {i}. {ex.get('question', 'N/A')[:50]}...")
            else:
                print("⚠️ No se encontraron ejemplos relevantes")
        else:
            examples = []
            examples_text = ""
            print("⚠️ RAG deshabilitado — solo coincidencia exacta en build_prompt")

    result["params"] = params
    result["tables"] = tables

    print("🧠 Generando SQL con LLM...")
    prompt = build_prompt(question, schema, join_hints, examples_text, params, cursor, tables, PROMPT_MODE, sql_context=sql_context)

    if PROMPT_MODE == "cloud":
        print(f"📝 Prompt: ~{len(prompt)} caracteres (esquema JSON completo)")
    else:
        example_count = len(examples)
        print(f"📝 Prompt: ~{len(prompt)} caracteres, {example_count} ejemplo{'s' if example_count != 1 else ''} incluido{'s' if example_count != 1 else ''}")

    start_time = time.time()
    
    if USE_GROQ:
        raw = groq_generate(prompt, STRICT_MAX_TOKENS)
    else:
        raw = ollama_generate(prompt, STRICT_MAX_TOKENS)
    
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
        correction_prompt = prompt + f"\n\n⚠️ {validation_msg}\nLa pregunta pide LIBRAS (cantidad), NO dinero. Usa SOLO SUM(cantidad) sin multiplicar por precio.\nCorrige el SQL:\n"
        
        if USE_GROQ:
            raw = groq_generate(correction_prompt, STRICT_MAX_TOKENS)
        else:
            raw = ollama_generate(correction_prompt, STRICT_MAX_TOKENS)
        
        sql = extract_sql(raw)
        if not sql:
            result["error"] = "No se pudo corregir el SQL"
            print("❌ No se pudo corregir el SQL")
            return result
    
    try:
        sql = enforce_safe_sql(sql)
        sql = fix_sql_join_products(sql, tables, cursor)
        sql = fix_sql_categories(sql, tables)
        sql = postprocess_sql(sql, tables, params)

        errors = validate_sql_columns(cursor, sql, tables)
        if errors:
            print(f"⚠️ Errores de validación: {errors}")
            print("🔄 Intentando regenerar SQL con instrucciones adicionales...")
            correction_prompt = prompt + f"\n\n⚠️ ERROR EN SQL ANTERIOR: {', '.join(errors)}\nCorrige estos errores y genera el SQL correcto:\n"
            
            if USE_GROQ:
                raw = groq_generate(correction_prompt, STRICT_MAX_TOKENS)
            else:
                raw = ollama_generate(correction_prompt, STRICT_MAX_TOKENS)
            
            sql = extract_sql(raw)
            if not sql:
                result["error"] = "No se pudo corregir el SQL"
                print("❌ No se pudo corregir el SQL")
                return result
            sql = enforce_safe_sql(sql)
            sql = fix_sql_join_products(sql, tables, cursor)
            sql = fix_sql_categories(sql, tables)

        start_time = time.time()
        df = pd.read_sql_query(sql, cursor.connection)
        elapsed = time.time() - start_time
        print(f"⏱️  DB: {elapsed:.2f}s")

        cached_tables = extract_tables_from_sql(sql) if PROMPT_MODE == "cloud" else tables
        cache[key] = {"tables": cached_tables, "sql": sql}
        save_sql_cache(cache)

        result["sql"] = sql
        result["df"] = df
        result["success"] = True
        result["row_count"] = len(df)

        print("\n" + "="*70)
        print("📊 SQL GENERADO:")
        print("="*70)
        print(format_sql(sql))
        print("\n" + "="*70)
        print("📋 RESULTADOS:")
        print("="*70)
        print(tabulate(df, headers="keys", tablefmt="fancy_grid", showindex=False))
        print(f"\n✅ {len(df)} fila(s) devuelta(s)")
        
    except Exception as e:
        result["error"] = str(e)
        result["sql"] = sql if 'sql' in locals() else None
        print(f"❌ Error: {e}")
        if result["sql"]:
            print(f"\nSQL problemático:\n{result['sql']}")

    if _saved_globals:
        USE_RAG = _saved_globals.get("USE_RAG", USE_RAG)
        PROMPT_MODE = _saved_globals.get("PROMPT_MODE", PROMPT_MODE)
        MODEL_NAME = _saved_globals.get("MODEL_NAME", MODEL_NAME)
        USE_GROQ = _saved_globals.get("USE_GROQ", USE_GROQ)
        USE_CLOUD = _saved_globals.get("USE_CLOUD", USE_CLOUD)
        GROQ_MODEL = _saved_globals.get("GROQ_MODEL", GROQ_MODEL)

    return result


# ============================================================
# MAIN
# ============================================================

def load_groq_api_key():
    """Carga la API key de Groq desde archivo de configuración o variable de ambiente."""
    # Primero intentar con variable de ambiente
    api_key = os.environ.get("GROQ_API_KEY")
    if api_key:
        return api_key
    
    # Luego intentar cargar desde archivo de configuración
    if os.path.exists(GROQ_CONFIG_PATH):
        try:
            with open(GROQ_CONFIG_PATH, 'r') as f:
                api_key = f.read().strip()
                if api_key:
                    return api_key
        except Exception:
            pass
    
    return None

def save_groq_api_key(api_key):
    """Guarda la API key de Groq en archivo de configuración local."""
    try:
        with open(GROQ_CONFIG_PATH, 'w') as f:
            f.write(api_key.strip())
        os.chmod(GROQ_CONFIG_PATH, 0o600)  # Solo lectura/escritura para el dueño
        print(f"✅ API key guardada en {GROQ_CONFIG_PATH}")
        return True
    except Exception as e:
        print(f"⚠️ No se pudo guardar la API key: {e}")
        return False

def main():
    parser = argparse.ArgumentParser(description="Asistente SQL (RAG opcional)")
    parser.add_argument("--no-rag", dest="no_rag", action="store_true", help="Deshabilitar RAG")
    parser.add_argument("--model", dest="model", help="Modelo Ollama a usar")
    parser.add_argument("--prompt-mode", dest="prompt_mode", choices=["full", "schema", "minimal", "qwen", "cloud", "groq"],
                        default="minimal", help="Modo del prompt: full=todo, schema=sin RAG, minimal=compacto, qwen=ultra-minimal, cloud=esquema JSON completo, groq=Groq API")
    parser.add_argument("--cloud", action="store_true", help="Usar modelo cloud (qwen3-coder-next:cloud)")
    parser.add_argument("--cloud-model", dest="cloud_model",
                        choices=["qwen3-coder-next:cloud", "deepseek-v3.1:671b-cloud"],
                        help="Modelo cloud específico")
    parser.add_argument("--groq", action="store_true", help="Usar Groq API en lugar de Ollama")
    parser.add_argument("--groq-model", dest="groq_model", default="openai/gpt-oss-120b",
                        help="Modelo Groq a usar (default: openai/gpt-oss-120b)")
    args = parser.parse_args()

    global USE_RAG, MODEL_NAME, PROMPT_MODE, USE_CLOUD, USE_GROQ, GROQ_MODEL
    if args.no_rag:
        USE_RAG = False
    PROMPT_MODE = args.prompt_mode

    # Configurar Groq
    if args.groq or args.prompt_mode == "groq":
        USE_GROQ = True
        GROQ_MODEL = args.groq_model
        print(f"🚀 Modo GROQ activado: {GROQ_MODEL}")
        
        if not GROQ_AVAILABLE:
            print("❌ Groq no está instalado. Ejecuta: pip install groq")
            return
        
        # Intentar cargar API key
        api_key = load_groq_api_key()
        
        if not api_key:
            # Solicitar API key interactivamente
            print("\n📝 Configuración de Groq API")
            print("=" * 50)
            print("Ingresa tu API key de Groq:")
            print("(Se guardará en ~/.groq_config para uso futuro)")
            print("=" * 50)
            
            try:
                api_key = getpass.getpass("🔑 GROQ_API_KEY: ").strip()
                
                if api_key:
                    # Guardar en archivo de configuración
                    if save_groq_api_key(api_key):
                        os.environ["GROQ_API_KEY"] = api_key
                        print("✅ API key configurada correctamente\n")
                    else:
                        # Si no se pudo guardar, usar temporalmente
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

    # Si --cloud o --cloud-model, usar modelo cloud
    if args.cloud or args.cloud_model:
        USE_CLOUD = True
        if args.cloud_model:
            MODEL_NAME = args.cloud_model
            selected_profile = "cloud-qwen" if "qwen" in args.cloud_model else "cloud-deepseek"
        else:
            MODEL_NAME = "qwen3-coder-next:cloud"
            selected_profile = "cloud-qwen"
        print(f"☁️ Modo CLOUD activado: {MODEL_NAME}")
    else:
        # Selección de perfil de modelo
        selected_profile = None
        user_provided_model = args.model is not None

        if args.model:
            for k, v in MODEL_PROFILES.items():
                if args.model == k or args.model == v.get('model_name'):
                    selected_profile = k
                    MODEL_NAME = v.get('model_name')
                    break
            if selected_profile is None:
                MODEL_NAME = args.model

        if selected_profile is None and not user_provided_model:
            prompt_mode_map = {"minimal": "fast", "full": "stable", "schema": "stable", "qwen": "qwen", "groq": "groq"}
            selected_profile = prompt_mode_map.get(PROMPT_MODE, "fast")
            MODEL_NAME = MODEL_PROFILES.get(selected_profile, {}).get('model_name', MODEL_NAME)

    # Intentar aplicar Modelfile asociado (si existe)
    modelfile_rel = MODEL_PROFILES.get(selected_profile, {}).get('modelfile')
    if modelfile_rel:
        repo_root = os.path.dirname(os.path.dirname(__file__))
        modelfile_path = modelfile_rel if os.path.isabs(modelfile_rel) else os.path.join(repo_root, modelfile_rel)
        if verify_modelfile(modelfile_path):
            copy_modelfile_to_root(modelfile_path)
        else:
            print(f"⚠️ Modelfile no encontrado para perfil '{selected_profile}': {modelfile_path}")

    print_header("ASISTENTE SQL v6.0")

    # Verificar conexión según el modo seleccionado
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
        RAG.load_knowledge(KNOWLEDGE_PATH)
        if not RAG_AVAILABLE:
            print("⚠️ RAG no disponible - buscando coincidencias exactas...")
        elif RAG.index is None:
            print("⚠️ Índice FAISS no creado - solo coincidencias exactas")
        else:
            print(f"✅ Motor RAG listo con embeddings")
    else:
        print("\n⚠️ RAG deshabilitado")
    
    print(f"\n📊 Base de datos: {DB_PATH}")
    print(f"📐 Modo prompt: {PROMPT_MODE}")

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    )
    all_tables = [r[0] for r in cursor.fetchall()]
    print(f"📋 Tablas disponibles: {len(all_tables)}")

    print("\n📦 Cargando catálogos de validación...")
    ParameterExtractor.load_catalogs(cursor)
    
    print("\n" + "="*70)
    print("💡 EJEMPLOS DE PREGUNTAS:")
    print("-" * 70)
    examples = [
        "Top 5 productos más vendidos",
        "Ventas totales de enero 2025",
        "Stock de productos de pollo",
        "Cuánto le he comprado a sukarne",
        "Ganancia neta por categoria",
    ]
    for ex in examples:
        print(f"   • {ex}")
    print("="*70)
    print("\n📝 Escribe tu pregunta (o 'salir' para terminar)")

    while True:
        try:
            q = input("\n👤 Tú: ").strip()
            
            if not q:
                continue
            
            if q.lower() in ("salir", "exit", "quit", "q"):
                print("\n👋 ¡Hasta luego!")
                break
                
            if q.lower() == 'clear':
                os.system('cls' if os.name == 'nt' else 'clear')
                continue
            
            if q:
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
