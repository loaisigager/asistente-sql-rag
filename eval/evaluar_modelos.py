"""Evalúa modelos de Groq con preguntas de referencia sobre la base de demostración.

Uso:
    python database/crear_bd_demo.py          # una vez
    GROQ_API_KEY=... python eval/evaluar_modelos.py [--modelos m1,m2] [--sin-rag-tambien]

Cada pregunta tiene un SQL de referencia escrito a mano. Una respuesta cuenta como
correcta si devuelve la misma cantidad de filas y cada columna de la referencia aparece,
con los mismos valores (redondeados), en alguna columna de la respuesta. Así no importa
el orden de las columnas ni los nombres que el modelo les ponga.

Escribe eval/resultados.md y eval/resultados.json.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import pathlib
import sqlite3
import sys
import tempfile
import time

RAIZ = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "app"))

PREGUNTAS = [
    ("¿Cuántas ventas hay en total?", "SELECT COUNT(*) FROM ventas;"),
    ("¿Cuánto dinero se vendió en 2025?",
     "SELECT SUM(total) FROM ventas WHERE strftime('%Y', fecha) = '2025';"),
    ("Top 5 productos más vendidos por cantidad en 2025",
     "SELECT p.nombre, SUM(dv.cantidad) FROM detalle_venta dv JOIN ventas v ON v.id = dv.venta_id "
     "JOIN products p ON p.producto_id = dv.producto_id WHERE strftime('%Y', v.fecha) = '2025' "
     "GROUP BY p.producto_id ORDER BY 2 DESC LIMIT 5;"),
    ("Ventas totales en dinero por categoría en 2025",
     "SELECT c.nombre, SUM(dv.cantidad * dv.precio_unitario) FROM detalle_venta dv JOIN ventas v ON v.id = dv.venta_id "
     "JOIN products p ON p.producto_id = dv.producto_id JOIN categorias c ON c.id = p.categoria_id "
     "WHERE strftime('%Y', v.fecha) = '2025' GROUP BY c.id;"),
    ("¿Cuántas libras de pechuga de pollo se vendieron en marzo de 2025?",
     "SELECT SUM(dv.cantidad) FROM detalle_venta dv JOIN ventas v ON v.id = dv.venta_id "
     "JOIN products p ON p.producto_id = dv.producto_id WHERE p.nombre = 'pechuga de pollo' "
     "AND strftime('%Y-%m', v.fecha) = '2025-03';"),
    ("¿Cuánto le he comprado al proveedor carnes del norte en 2025?",
     "SELECT SUM(costo_compra) FROM inventories WHERE proveedores = 'carnes del norte' "
     "AND strftime('%Y', fecha_compra) = '2025';"),
    ("¿Qué productos le compramos a avicola la granja?",
     "SELECT DISTINCT p.nombre FROM inventories i JOIN products p ON p.producto_id = i.producto_id "
     "WHERE i.proveedores = 'avicola la granja';"),
    ("¿Cuántos clientes distintos compraron en 2025?",
     "SELECT COUNT(DISTINCT customer_id) FROM ventas WHERE strftime('%Y', fecha) = '2025';"),
    ("¿Qué cliente compró más dinero en 2025 y cuánto?",
     "SELECT c.nombre, SUM(v.total) FROM ventas v JOIN customers c ON c.id = v.customer_id "
     "WHERE strftime('%Y', v.fecha) = '2025' GROUP BY c.id ORDER BY 2 DESC LIMIT 1;"),
    ("¿Cuánto dinero se vendió cada mes de 2025?",
     "SELECT strftime('%Y-%m', fecha), SUM(total) FROM ventas WHERE strftime('%Y', fecha) = '2025' GROUP BY 1;"),
    ("¿Cuántas ventas a crédito hubo en 2025?",
     "SELECT COUNT(*) FROM ventas WHERE payment_method = 'credito' AND strftime('%Y', fecha) = '2025';"),
    ("¿Cuál fue el valor promedio de una venta en 2025?",
     "SELECT AVG(total) FROM ventas WHERE strftime('%Y', fecha) = '2025';"),
    ("¿Cuál es la existencia actual de lomo de res?",
     "SELECT SUM(i.existencia) FROM inventories i JOIN products p ON p.producto_id = i.producto_id "
     "WHERE p.nombre = 'lomo de res';"),
    ("¿Qué día de 2025 se vendió más dinero y cuánto?",
     "SELECT fecha, SUM(total) FROM ventas WHERE strftime('%Y', fecha) = '2025' GROUP BY fecha ORDER BY 2 DESC LIMIT 1;"),
    ("¿Cuántos productos hay en la categoría cerdo?",
     "SELECT COUNT(*) FROM products p JOIN categorias c ON c.id = p.categoria_id WHERE c.nombre = 'cerdo';"),
]

MODELOS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"]


def norm(v):
    """Números como float; textos sin mayúsculas ni espacios de más."""
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v)
        except ValueError:
            return v.strip().lower()
    return v


def misma_columna(a: list, b: list) -> bool:
    """Mismos valores (sin importar el orden); los números con tolerancia de 0,01 %."""
    num_a = sorted(x for x in a if isinstance(x, float))
    num_b = sorted(x for x in b if isinstance(x, float))
    if len(num_a) != len(num_b):
        return False
    if any(abs(x - y) > max(0.01, abs(x) * 1e-4) for x, y in zip(num_a, num_b)):
        return False
    return collections.Counter(x for x in a if not isinstance(x, float)) == \
        collections.Counter(x for x in b if not isinstance(x, float))


def coincide(ref, pred) -> bool:
    """Misma cantidad de filas y cada columna de la referencia presente en la respuesta."""
    if len(ref) != len(pred):
        return False
    if not ref:
        return True
    col_ref = [[norm(f[i]) for f in ref] for i in range(len(ref[0]))]
    col_pred = [[norm(f[i]) for f in pred] for i in range(len(pred[0]))]
    return all(any(misma_columna(c, p) for p in col_pred) for c in col_ref)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelos", default=",".join(MODELOS))
    ap.add_argument("--sin-rag-tambien", action="store_true", help="repite cada modelo sin RAG")
    ap.add_argument("--pausa", type=float, default=2.5, help="segundos entre llamadas (límite de la capa gratuita)")
    a = ap.parse_args()
    if not os.environ.get("GROQ_API_KEY"):
        sys.exit("Falta GROQ_API_KEY")

    import sql_test
    from infra.cache_repository import SQLCacheRepository

    cache = SQLCacheRepository(os.path.join(tempfile.mkdtemp(), "cache.json"))
    sql_test._CACHE_REPOSITORY = cache        # el cache real no participa: cada llamada es nueva
    con = sqlite3.connect(f"file:{sql_test.DB_PATH}?mode=ro", uri=True)
    cur = con.cursor()
    tablas = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    referencias = [cur.execute(sql).fetchall() for _, sql in PREGUNTAS]

    configs = [(m, True) for m in a.modelos.split(",")]
    if a.sin_rag_tambien:
        configs += [(m, False) for m in a.modelos.split(",")]

    resultados = []
    for modelo, rag in configs:
        for (pregunta, _), ref in zip(PREGUNTAS, referencias):
            cache.save({})
            t0 = time.time()
            r = sql_test.process_question_structured(pregunta, cur, tablas, config={
                "use_groq": True, "groq_model": modelo, "prompt_mode": "groq", "use_rag": rag})
            seg = time.time() - t0
            ok, error = False, r.get("error")
            if not r.get("sql") and error == "El modelo no generó respuesta":
                ok = None  # la API no respondió (modelo bloqueado, límite de uso): no cuenta como error del modelo
            elif r.get("success") and r.get("sql"):
                try:
                    ok = coincide(ref, cur.execute(r["sql"]).fetchall())
                except Exception as exc:  # SQL inválido para SQLite
                    error = str(exc)
            resultados.append({"modelo": modelo, "rag": rag, "pregunta": pregunta, "correcta": ok,
                               "sql": r.get("sql"), "error": error, "segundos": round(seg, 2)})
            print(f"{'✅' if ok else '❌'} {modelo} rag={rag} · {pregunta}")
            time.sleep(a.pausa)

    (RAIZ / "eval" / "resultados.json").write_text(json.dumps(resultados, ensure_ascii=False, indent=1))
    tabla = escribir_tabla(resultados)
    print(tabla)


def escribir_tabla(resultados) -> str:
    lineas = ["| Modelo | RAG | Correctas | Tiempo medio por pregunta |", "|---|---|---|---|"]
    vistos = []
    for x in resultados:
        if (x["modelo"], x["rag"]) not in vistos:
            vistos.append((x["modelo"], x["rag"]))
    for modelo, rag in vistos:
        rs = [x for x in resultados if x["modelo"] == modelo and x["rag"] == rag and x["correcta"] is not None]
        if not rs:
            lineas.append(f"| `{modelo}` | {'sí' if rag else 'no'} | no disponible en la cuenta de Groq | — |")
            continue
        ok = sum(bool(x["correcta"]) for x in rs)
        lineas.append(f"| `{modelo}` | {'sí' if rag else 'no'} | {ok}/{len(rs)} ({100 * ok / len(rs):.0f} %) | "
                      f"{sum(x['segundos'] for x in rs) / len(rs):.1f} s |")
    tabla = "\n".join(lineas) + "\n"
    (RAIZ / "eval" / "resultados.md").write_text(tabla)
    return tabla


if __name__ == "__main__":
    main()
