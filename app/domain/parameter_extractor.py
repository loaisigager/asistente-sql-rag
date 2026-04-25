"""Extractor de parametros para preguntas en lenguaje natural."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

import Levenshtein


class ParameterExtractor:
    """Extrae parametros dinamicos de preguntas en lenguaje natural."""

    PATTERNS = {
        "proveedor": [
            r"^([A-Za-zÁÉÍÓÚáéíóúñ]+(?:\s+[A-Za-zÁÉÍÓÚáéíóúñ]+)?)",
            r"(?:proveedor|proveedoría)\s+(?:de\s+)?([A-Za-zÁÉÍÓÚáéíóúñ]+(?:\s+[A-Za-zÁÉÍÓÚáéíóúñ]+)?)",
            r"(?:comprado a|comprado en)\s+([A-Za-zÁÉÍÓÚáéíóúñ]+(?:\s+[A-Za-zÁÉÍÓÚáéíóúñ]+)?)",
            r"(?:le |a )\s*([A-Za-zÁÉÍÓÚáéíóúñ]+(?:\s+[A-Za-zÁÉÍÓÚáéíóúñ]+)?)\s*(?:en|el|qué|como)",
        ],
        "categoria": [
            r"(?:categoría|categoria)\s+(?:de\s+)?([A-Za-zÁÉÍÓÚáéíóúñ]+(?:\s+[A-Za-zÁÉÍÓÚáéíóúñ]+)?)",
            r"de\s+(categoría|categoria)\s+([A-Za-zÁÉÍÓÚáéíóúñ]+)",
        ],
        "producto": [
            r"(?:producto|productos?)\s+(?:llamado|llamada|nombrado|con nombre|de la marca)\s+([A-Za-zÁÉÍÓÚáéíóúñ0-9\s]+)",
            r"([A-Za-zÁÉÍÓÚáéíóúñ0-9\s]+)\s+(?:de la|de las)",
        ],
        "mes": [
            r"(?:en|del|durante|para|por)\s+(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)",
        ],
        "año": [r"(?:del?|en|para)\s+(20[0-9]{2})"],
        "tipo_pago": [
            r"(?:pagado|pago|forma de pago)\s+(?:con|en|a través de)?\s*(contado|efectivo|transferencia|electrónico|electronico|tarjeta)",
        ],
        "tipo_producto": [
            r"(?:tipo de producto|formatos?)\s+(?:de|in)?\s*(libra|libras|paquete|paquetes|unidades)",
        ],
    }

    MESES = {
        "enero": 1,
        "febrero": 2,
        "marzo": 3,
        "abril": 4,
        "mayo": 5,
        "junio": 6,
        "julio": 7,
        "agosto": 8,
        "septiembre": 9,
        "octubre": 10,
        "noviembre": 11,
        "diciembre": 12,
    }

    TIPO_PAGO_VALIDOS = ["contado", "electronico"]
    TIPO_PRODUCTO_VALIDOS = ["libra", "paquete", "unidades"]

    _proveedores: list[str] = []
    _categorias: list[str] = []
    _productos: list[str] = []
    _loaded = False

    @classmethod
    def load_catalogs(cls, cursor: Any) -> None:
        """Carga catalogos desde la base de datos."""
        if cls._loaded:
            return

        cls._proveedores = []
        cls._categorias = []
        cls._productos = []

        try:
            cursor.execute(
                "SELECT DISTINCT proveedores FROM inventories WHERE proveedores IS NOT NULL AND proveedores != ''"
            )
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
    def _normalize(cls, text: str) -> str:
        """Normaliza texto para comparacion."""
        if not text:
            return ""
        import unicodedata

        text = text.lower().strip()
        text = "".join(
            c
            for c in unicodedata.normalize("NFD", text)
            if unicodedata.category(c) != "Mn"
        )
        return text

    @classmethod
    def _validate_candidate(
        cls,
        candidate: str,
        catalog: list[str],
        threshold: int = 80,
        require_exact: bool = False,
    ) -> tuple[str, bool]:
        """Valida un candidato contra un catalogo usando fuzzy matching."""
        if not candidate or not catalog:
            return candidate, False

        candidate_norm = cls._normalize(candidate)

        if require_exact:
            for item in catalog:
                if cls._normalize(item) == candidate_norm:
                    return item, True
            return candidate, False

        best_match = None
        best_score = 0.0

        for item in catalog:
            item_norm = cls._normalize(item)
            score = Levenshtein.ratio(candidate_norm, item_norm) * 100
            if score > best_score:
                best_score = score
                best_match = item

        if best_match is not None and best_score >= threshold:
            return best_match, True

        return candidate, False

    @classmethod
    def _validate_param(cls, field: str, value: str) -> str:
        """Valida un parametro contra su catalogo correspondiente."""
        if not value:
            return value

        if field == "proveedor":
            if cls._proveedores:
                validated, _ = cls._validate_candidate(
                    value, cls._proveedores, threshold=80
                )
                return validated
            return value

        if field == "categoria":
            if cls._categorias:
                validated, _ = cls._validate_candidate(value, cls._categorias, 85)
                return validated
            return value

        if field == "producto":
            if cls._productos:
                validated, _ = cls._validate_candidate(value, cls._productos, 80)
                return validated
            return value

        if field == "tipo_pago":
            val_norm = cls._normalize(value)
            for valid in cls.TIPO_PAGO_VALIDOS:
                if val_norm == cls._normalize(valid):
                    return valid
            if val_norm in ["efectivo", "transferencia", "tarjeta"]:
                return "contado"
            return value

        if field == "tipo_producto":
            val_norm = cls._normalize(value)
            for valid in cls.TIPO_PRODUCTO_VALIDOS:
                if val_norm == cls._normalize(valid):
                    return valid
            if val_norm in ["libras"]:
                return "libra"
            if val_norm in ["paquetes"]:
                return "paquete"
            return value

        return value

    @classmethod
    def extract(cls, question: str) -> dict[str, Any]:
        """Extrae parametros de preguntas en lenguaje natural."""
        params: dict[str, Any] = {}
        q = question.lower().strip()
        words = q.split()

        productos_known = [
            "posta de corona",
            "pechuga",
            "res",
            "cerdo",
            "pollo",
            "embutidos",
            "carne",
            "filete",
            "costilla",
            "chuleta",
            "costillar",
            "pierna",
            "paleta",
            "posta",
            "filete",
            "bandeja",
        ]

        proveedores_known = [
            "sukarne",
            "cacique",
            "pollo",
            "rico",
            "carnes",
            "brasas",
            "fuego",
            "maxi",
            "pali",
            "pricesmart",
            "lacolonia",
            "mercado",
            "disanicsa",
            "alavisa",
            "walmart",
        ]

        categorias_known = [
            "pollo",
            "res",
            "cerdo",
            "embutidos",
            "botanas",
            "congelados",
            "condimentos",
            "refrescos",
        ]

        palabras_producto = [
            "libras",
            "cantidad",
            "producto",
            "productos",
            "venta",
            "vendido",
            "vendidos",
            "top",
            "ranking",
            "mas vendido",
            "mejor vendido",
            "cuanto",
            "cuantas",
            "total",
            "sumar",
            "agrupar",
        ]

        is_producto = any(p in q for p in palabras_producto)

        if len(words) > 2:
            patrones_producto = [
                r"(?:cuantas|cuantos|cuanto|cuantos?|cuantos?) libras?",
                r"(?:cuantas|cuantos|cuanto|cuantos?|cuantos?) (?:producto|productos)",
                r"(?:cuantas|cuantos|cuanto|cuantos?|cuantos?) (?:venta|ventas|vendido|vendidos)",
                r"(?:cuantas|cuantos|cuanto|cuantos?|cuantos?) (?:top|ranking)",
                r"(?:cuantas|cuantos|cuanto|cuantos?|cuantos?) (?:mas|mejor) vendido",
                r"(?:cuantas|cuantos|cuanto|cuantos?|cuantos?) (?:total|sumar|agrupar)",
                r"(?:cuantas|cuantos|cuanto|cuantos?|cuantos?) (?:cantidad|cantidad)",
                r"(?:cuantas|cuantos|cuanto|cuantos?|cuantos?) (?:libra|libras)",
            ]

            for pattern in patrones_producto:
                if re.search(pattern, q):
                    for producto in productos_known:
                        if producto in q:
                            params["producto"] = producto
                            break
                    break

            if "producto" not in params and not is_producto:
                for proveedor in proveedores_known:
                    if proveedor in q:
                        params["proveedor"] = proveedor
                        break

        if len(words) <= 2:
            first = words[0] if words else ""
            if first in productos_known and is_producto:
                params["producto"] = first
            elif first in proveedores_known and not is_producto:
                params["proveedor"] = first
            elif first in categorias_known:
                params["categoria"] = first
            elif len(words) == 2:
                second = words[1]
                if first in ["proveedor", "proveedora"]:
                    params["proveedor"] = second
                elif first in ["categoria", "categoría"]:
                    params["categoria"] = second
                elif second in proveedores_known:
                    params["proveedor"] = second
                elif second in categorias_known:
                    params["categoria"] = second
                else:
                    params["proveedor"] = second
            else:
                params["proveedor"] = first
        else:
            proveedor_patterns = [
                r"(?:proveedor|proveedora)\s+(?:de\s+)?([a-záéíóúñ\s]+?)(?:\s+cuánto|\s+cuanto|\s+cantidad|\s+productos|\s+historial|$)",
                r"(?:comprado a|en)\s+([a-záéíóúñ\s]+?)(?:\s+cuánto|\s+cuanto|\s+cantidad|$)",
                r"(?:le\s+compré?\s+a|compré?\s+a|vendí?\s+a)\s+([a-záéíóúñ\s]+)",
                r"(?:le |a)\s+([a-záéíóúñ\s]+?)\s+(?:en|que|qué|cuánto|cuanto)",
            ]
            for pattern in proveedor_patterns:
                match = re.search(pattern, q)
                if match:
                    params["proveedor"] = match.group(1).strip()
                    break

            if "proveedor" not in params:
                known_proveedores = [
                    "sukarne",
                    "cacique",
                    "rico",
                    "carnes",
                    "brasas",
                    "fuego",
                ]
                for word in words:
                    if word.lower() in known_proveedores:
                        params["proveedor"] = word
                        break

            categoria_patterns = [
                r"(?:categoría|categoria)\s+(?:de\s+)?([a-záéíóúñ]+(?:\s+de\s+[a-záéíóúñ]+)?)",
                r"de\s+(categoría|categoria)\s+([a-záéíóúñ]+)",
                r"de\s+(pollo|res|cerdo|embutidos|botanas|congelados|condimentos|refrescos)\b",
                r"de\s+([a-záéíóúñ]+)\s+(?:en|para|del|durante)\s+\w+",
            ]
            for pattern in categoria_patterns:
                match = re.search(pattern, q)
                if match:
                    candidate = match.group(1).strip()
                    if cls._categorias:
                        validated, matched = cls._validate_candidate(
                            candidate, cls._categorias, threshold=85
                        )
                        if matched:
                            params["categoria"] = validated
                            break
                    if candidate not in [
                        "categoría",
                        "categoria",
                        "el",
                        "la",
                        "los",
                        "las",
                    ]:
                        params["categoria"] = candidate
                        break

            match = re.search(
                r"(?:producto|productos?)\s+(?:de\s+)?([a-záéíóúñ0-9\s]+?)(?:\s+cuánto|\s+cuanto|\s+vendidas|\s+historial|$)",
                q,
            )
            if match:
                params["producto"] = match.group(1).strip()

        for mes, num in cls.MESES.items():
            if mes in q and "mes" not in params:
                params["mes"] = f"{num:02d}"
                break

        match = re.search(r"20[12][0-9]", q)
        if match:
            params["año"] = match.group(0)

        if any(
            kw in q
            for kw in [
                "top",
                "últimas",
                "ultimas",
                "primeros",
                "primeras",
                "mejores",
                "mayores",
                "menos",
            ]
        ):
            num_match = re.search(r"\b([0-9]+)\b", q)
            if num_match:
                params["N"] = num_match.group(1)
                params["n"] = num_match.group(1)

        if re.search(r"stock\s+(?:mayor|mayores|superior|>)\s*0", q) or re.search(
            r"stock\s+(?:distinta|distinto|diferente)\s+de\s+0", q
        ):
            params["stock_gt_0"] = True

        for field in [
            "proveedor",
            "categoria",
            "producto",
            "tipo_pago",
            "tipo_producto",
        ]:
            if field in params:
                params[field] = cls._validate_param(field, str(params[field]))

        return params

    @classmethod
    def format_date_filter(cls, params: dict[str, Any]) -> dict[str, Any]:
        """Genera filtro de fecha basado en parametros extraidos."""
        if "año" in params and "mes" not in params:
            year_str = str(params["año"])
            return {
                "detected": True,
                "start": f"{year_str}-01-01",
                "end": f"{year_str}-12-31",
                "desc": f"Año {year_str}",
            }
        if "mes" in params:
            month_val = params["mes"]
            month: int
            if isinstance(month_val, str):
                if month_val.isdigit():
                    month = int(month_val)
                elif month_val.lower() in cls.MESES:
                    month = cls.MESES[month_val.lower()]
                else:
                    return {"detected": False, "start": None, "end": None, "desc": None}
            else:
                month = int(month_val)

            year_val = params.get("año", datetime.now().year)
            year_int = int(year_val)
            import calendar

            last_day = calendar.monthrange(year_int, month)[1]
            month_name = list(cls.MESES.keys())[month - 1]
            return {
                "detected": True,
                "start": f"{year_int}-{month:02d}-01",
                "end": f"{year_int}-{month:02d}-{last_day}",
                "desc": f"{month_name.capitalize()} {year_int}",
            }
        return {"detected": False, "start": None, "end": None, "desc": None}
