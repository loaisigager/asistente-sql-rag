"""Repositorio de cache de planes SQL."""

from __future__ import annotations

import json
import os
import re
from typing import Any


class SQLCacheRepository:
    """Gestiona persistencia y normalización del cache SQL."""

    def __init__(self, cache_path: str):
        self.cache_path = cache_path

    def load(self) -> dict[str, Any]:
        """Carga cache desde disco."""
        if os.path.exists(self.cache_path):
            try:
                with open(self.cache_path, "r") as file:
                    return json.load(file)
            except (json.JSONDecodeError, OSError):
                pass
        return {}

    def save(self, cache: dict[str, Any]) -> None:
        """Guarda cache en disco."""
        with open(self.cache_path, "w") as file:
            json.dump(cache, file, indent=2)

    def normalize_question(self, question: str, month_names: list[str]) -> str:
        """Normaliza una pregunta para clave de cache."""
        normalized = question.lower()
        normalized = re.sub(r"\d{4}-\d{2}-\d{2}", "DATE", normalized)
        if month_names:
            month_pattern = r"\b(" + "|".join(month_names) + r")\b"
            normalized = re.sub(month_pattern, "MES", normalized)
        normalized = re.sub(r"\d+", "N", normalized)
        return normalized.strip()
