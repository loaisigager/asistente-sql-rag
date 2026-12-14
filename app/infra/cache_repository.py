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

    def normalize_question(self, question: str, month_names: list[str] | None = None) -> str:
        """Normaliza una pregunta para usarla como clave de cache.

        Solo quita diferencias de forma (mayúsculas, signos, espacios). Los
        números y los meses se conservan: el SQL guardado trae la fecha y los
        límites escritos, así que "ventas de 2024" y "ventas de 2025" no pueden
        compartir la misma entrada. (`month_names` queda por compatibilidad.)
        """
        normalized = question.lower().strip()
        normalized = re.sub(r"[¿?¡!.,;:]", " ", normalized)
        return re.sub(r"\s+", " ", normalized).strip()
