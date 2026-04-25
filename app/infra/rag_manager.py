"""RAG manager con carga perezosa de dependencias y conocimiento."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from typing import Any, cast

import Levenshtein

try:
    from sentence_transformers import SentenceTransformer
    import faiss
    import numpy as np

    RAG_AVAILABLE = True
except ImportError:
    RAG_AVAILABLE = False
    SentenceTransformer = None
    faiss = None
    np = cast(Any, None)


def install_dependencies() -> None:
    """Instala dependencias RAG si no estan disponibles."""
    deps = ["sentence-transformers", "faiss-cpu", "numpy"]
    for dep in deps:
        try:
            if dep == "sentence-transformers":
                __import__("sentence_transformers")
            elif dep == "faiss-cpu":
                __import__("faiss")
            else:
                __import__(dep)
        except ImportError:
            print(f"📦 Instalando '{dep}'...")
            subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", dep])
            print(f"✅ {dep} instalado")


class SQLRAGManager:
    """Gestiona la recuperacion de ejemplos y reglas con embeddings vectoriales."""

    def __init__(self, model_name: str = "paraphrase-multilingual-MiniLM-L12-v2"):
        self.model = None
        self.index = None
        self.knowledge_base: list[dict[str, Any]] = []
        self.examples: list[dict[str, Any]] = []
        self.rules: list[dict[str, Any]] = []

        if not RAG_AVAILABLE:
            print("⚠️ Librerías RAG no disponibles. Usando modo básico.")
            return

        print(f"🧠 Inicializando motor RAG con modelo: {model_name}")
        try:
            self.model = SentenceTransformer(model_name)
        except Exception as e:
            print(f"⚠️ Error cargando modelo RAG: {e}. Usando modo básico.")
            self.model = None

    def load_knowledge(self, file_path: str) -> None:
        """Carga base de conocimiento y construye indice FAISS."""
        if not os.path.exists(file_path):
            print(f"⚠️ Base de conocimiento no encontrada en {file_path}")
            return

        with open(file_path, "r", encoding="utf-8") as f:
            self.knowledge_base = json.load(f)

        self.examples = [
            kb for kb in self.knowledge_base if kb.get("type") == "example"
        ]
        self.rules = [kb for kb in self.knowledge_base if kb.get("type") == "rule"]

        print("📚 Base de conocimiento cargada:")
        print(f"   - {len(self.examples)} ejemplos")
        print(f"   - {len(self.rules)} reglas")

        if not RAG_AVAILABLE or self.model is None:
            print("⚠️ Usando modo básico sin embeddings")
            return

        texts = [
            f"{item.get('question', '')} {item.get('reasoning', '')}"
            for item in self.examples
        ]
        if not texts:
            return

        try:
            print(f"🔢 Generando embeddings para {len(texts)} ejemplos...")
            embeddings = self.model.encode(texts, show_progress_bar=False)
            embeddings = np.array(embeddings).astype("float32")
            if faiss is None:
                print("⚠️ FAISS no disponible")
                return
            dimension = embeddings.shape[1]
            self.index = faiss.IndexFlatL2(dimension)
            index = cast(Any, self.index)
            index.add(embeddings)
            print(f"✅ Índice RAG creado con {len(texts)} elementos (dim: {dimension})")
        except Exception as e:
            print(f"⚠️ Error creando índice RAG: {e}")
            self.index = None

    def _normalize_text(self, text: str) -> str:
        """Normaliza texto quitando acentos."""
        import unicodedata

        text = text.lower().strip()
        text = "".join(
            c
            for c in unicodedata.normalize("NFD", text)
            if unicodedata.category(c) != "Mn"
        )
        return text

    def _find_exact_match(self, query: str) -> dict[str, Any] | None:
        """Busca coincidencia exacta o fuzzy alta."""
        query_norm = self._normalize_text(query)
        for example in self.examples:
            ex_question = example.get("question", "")
            ex_norm = self._normalize_text(ex_question)
            if query_norm == ex_norm:
                return example
            if query_norm in ex_norm or ex_norm in query_norm:
                if len(query_norm) > 10:
                    return example
            if len(query_norm) > 10 and len(ex_norm) > 10:
                similarity = Levenshtein.ratio(query_norm, ex_norm)
                if similarity > 0.90:
                    return example
        return None

    def retrieve(self, query: str, top_k: int = 2) -> list[dict[str, Any]]:
        """Recupera ejemplos relevantes usando exact + vector search."""
        exact_match = self._find_exact_match(query)
        if exact_match:
            print(
                f"   🎯 Coincidencia exacta encontrada: {exact_match.get('question', '')[:50]}..."
            )
            return [exact_match]

        if self.index is None or self.model is None:
            return self._keyword_search(query, top_k)

        try:
            query_embedding = self.model.encode([query]).astype("float32")
            _, indices = self.index.search(query_embedding, top_k)
            results = []
            for idx in indices[0]:
                if idx < len(self.examples):
                    results.append(self.examples[idx])
            return results
        except Exception as e:
            print(f"⚠️ Error en búsqueda RAG: {e}")
            return self._keyword_search(query, top_k)

    def _keyword_search(self, query: str, top_k: int = 3) -> list[dict[str, Any]]:
        """Fallback por keywords usando similitud Jaccard."""
        q_words = set(re.findall(r"\b\w+\b", query.lower()))
        scored: list[tuple[float, dict[str, Any]]] = []
        for example in self.examples:
            ex_text = (
                f"{example.get('question', '')} {example.get('reasoning', '')}".lower()
            )
            ex_words = set(re.findall(r"\b\w+\b", ex_text))
            intersection = len(q_words & ex_words)
            union = len(q_words | ex_words)
            score = intersection / union if union > 0 else 0
            scored.append((score, example))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [ex for _, ex in scored[:top_k]]

    def format_context(self, examples: list[dict[str, Any]]) -> str:
        """Formatea ejemplos para incluir en prompt."""
        if not examples:
            return ""
        parts = [
            f"P: {ex.get('question', '')}\nSQL: {ex.get('sql', '')}" for ex in examples
        ]
        return "---\n".join(parts)

    def format_rules(self) -> str:
        """No retorna reglas; se mantienen en reglas de prompt."""
        return ""
