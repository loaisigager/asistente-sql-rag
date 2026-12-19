# Asistente SQL con RAG

[English version](README.en.md)

Preguntas en español sobre una base de ventas → **SQL de solo lectura** → tabla de resultados. Funciona con modelos locales (Ollama) o en la nube (Groq), desde la terminal, una interfaz en Streamlit o una API con FastAPI.

![pruebas](https://github.com/loaisigager/asistente-sql-rag/actions/workflows/pruebas.yml/badge.svg)

Una pregunta de la evaluación y lo que respondió `openai/gpt-oss-120b` (SQL y resultado reales):

```text
Ventas totales en dinero por categoría en 2025

SELECT c.nombre, SUM(dv.cantidad * dv.precio_unitario) AS total_ventas
FROM detalle_venta dv
JOIN ventas v ON dv.venta_id = v.id
JOIN products p ON dv.producto_id = p.producto_id
JOIN categorias c ON p.categoria_id = c.id
WHERE strftime('%Y', v.fecha) = '2025'
GROUP BY c.id ORDER BY total_ventas DESC;

nombre       total_ventas
-----------  ------------
res          1086591.29
cerdo        704253.363
pollo        359813.305
embutidos    120209.65
...
```

## Cómo funciona

```mermaid
flowchart LR
    P["Pregunta en español"] --> X["Extracción de parámetros<br/>fechas, productos, proveedores"]
    P --> R["RAG<br/>ejemplos y reglas parecidos<br/>(MiniLM multilingüe + FAISS)"]
    X --> PR["Prompt con el esquema<br/>de las tablas detectadas"]
    R --> PR
    PR --> M["Modelo<br/>Ollama local o Groq"]
    M --> V{"Postproceso y filtro<br/>solo SELECT / WITH<br/>una sentencia"}
    V -- rechazado --> E["No se ejecuta"]
    V -- válido --> DB[("SQLite abierta<br/>en solo lectura")]
    DB --> T["Tabla de resultados"]
```

- **RAG:** una base de conocimiento con reglas del esquema y ejemplos pregunta → SQL. Se buscan los más parecidos con embeddings (`paraphrase-multilingual-MiniLM-L12-v2`) y FAISS, y van al prompt.
- **Extracción de parámetros:** meses, años, productos y proveedores salen de la pregunta antes de llamar al modelo, para dárselos ya resueltos.
- **Postproceso:** corrige los errores de join más comunes del modelo y comprueba que las columnas existan.
- **Dos barreras contra escrituras:**
  - un filtro que solo deja pasar una consulta `SELECT` o `WITH`;
  - una conexión a SQLite en modo de solo lectura. Si el filtro fallara, la base igual rechaza la escritura.
- **Caché de planes:** una pregunta ya resuelta no vuelve a llamar al modelo.
- **Seguimiento de conversación:** un segundo paso con Groq reescribe "¿y en abril?" como pregunta completa, y el modelo que genera el SQL recibe además el turno anterior. Si la reescritura falla, la interfaz lo avisa.

## Evaluación de modelos

[`eval/evaluar_modelos.py`](eval/evaluar_modelos.py) hace 15 preguntas de negocio, cada una con un SQL de referencia escrito a mano. Una respuesta es correcta si devuelve los mismos datos que la referencia; no importan el orden de las columnas ni sus nombres.

| Modelo (Groq) | RAG | Correctas | Tiempo medio |
|---|---|---|---|
| `openai/gpt-oss-120b` | sí | **9/15 (60 %)** | 6,0 s |
| `openai/gpt-oss-120b` | no | 7/15 (47 %) | 5,4 s |

Los ejemplos del RAG suben el acierto de 7 a 9 de 15. Las preguntas que fallan muestran dónde se equivoca el modelo:

- **Confunde dinero con cantidad:** a "¿cuánto dinero se vendió en 2025?" respondió con la suma de libras.
- **Cuenta filas en vez de valores distintos:**
  - "¿cuántos clientes distintos…?" contó ventas;
  - "¿qué cliente compró más?" agrupó por venta, no por cliente.
- **Inventa valores:** escribió `'crédito'` con tilde, pero la base guarda `'credito'`.
- **Devuelve el detalle cuando se pide el total:** la existencia de un producto salió lote por lote, sin sumar.

Por eso el SQL generado se valida y se ejecuta en solo lectura: el modelo acierta mucho, pero no siempre.

Para repetir la evaluación (necesita `GROQ_API_KEY`):

```bash
python database/crear_bd_demo.py
python eval/evaluar_modelos.py --sin-rag-tambien --modelos openai/gpt-oss-120b
```

## Datos

[`database/crear_bd_demo.py`](database/crear_bd_demo.py) crea una base **sintética** que imita a una carnicería y distribuidora: 8 categorías, 36 productos, 42 clientes, ≈6.300 ventas entre 2024 y 2026, y compras por lote con existencias que bajan por FIFO. Todos los nombres, precios y cantidades son inventados, con semilla fija.

## Uso

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env              # GROQ_API_KEY: la usa la interfaz web por defecto
python database/crear_bd_demo.py

cd app
python sql_test.py --groq                     # terminal, con Groq
python sql_test.py --model fast               # terminal, con Ollama local
streamlit run streamlit_app.py                # interfaz web
cd .. && python start_api.py                  # API: /api/sql/query, /api/sql/execute, /api/tables…
```

## Pruebas

```bash
pip install -r requirements-test.txt
pytest -q
```

51 pruebas, sin llamar a ningún modelo:

- el filtro de SQL (lo que deja pasar y lo que bloquea);
- que la API no pueda escribir aunque se salte la validación;
- la clave de la caché;
- que filtrar por la categoría «res» no incluya «refrescos»;
- que cada sesión tenga su propio historial;
- el seguimiento de conversación: qué turno se usa como contexto y qué pasa si la reescritura falla;
- la consistencia y reproducibilidad de la base sintética.

Corren en GitHub Actions en cada push.

## Stack

Python 3.12 · SQLite · sentence-transformers + FAISS · Groq · Ollama · LangChain · FastAPI · SQLAlchemy · Streamlit · pytest.

---

**German Ernesto Loáisiga Medina** · [github.com/loaisigager](https://github.com/loaisigager)
