# SQL assistant with RAG

[Versión en español](README.md)

Questions in Spanish about a sales database → **read-only SQL** → a results table. It runs with local models (Ollama) or in the cloud (Groq), from the terminal, a Streamlit UI or a FastAPI API.

![tests](https://github.com/loaisigager/asistente-sql-rag/actions/workflows/pruebas.yml/badge.svg)

One question from the evaluation and what `openai/gpt-oss-120b` answered (real SQL and output; the question means "Total sales in money by category in 2025"):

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

## How it works

```mermaid
flowchart LR
    P["Question in Spanish"] --> X["Parameter extraction<br/>dates, products, suppliers"]
    P --> R["RAG<br/>similar examples and rules<br/>(multilingual MiniLM + FAISS)"]
    X --> PR["Prompt with the schema<br/>of the detected tables"]
    R --> PR
    PR --> M["Model<br/>local Ollama or Groq"]
    M --> V{"Post-processing and filter<br/>SELECT / WITH only<br/>one statement"}
    V -- rejected --> E["Never runs"]
    V -- valid --> DB[("SQLite opened<br/>read-only")]
    DB --> T["Results table"]
```

- **RAG:** a knowledge base of schema rules and question → SQL examples. The closest ones are found with embeddings (`paraphrase-multilingual-MiniLM-L12-v2`) and FAISS, and go into the prompt.
- **Parameter extraction:** months, years, products and suppliers are pulled out of the question before calling the model, so it gets them already resolved.
- **Post-processing:** fixes the model's most common join mistakes and checks that columns exist.
- **Two barriers against writes:**
  - a filter that only lets one `SELECT` or `WITH` query through;
  - a read-only SQLite connection. If the filter ever failed, the database would still refuse the write.
- **Plan cache:** a question that was already solved doesn't call the model again.
- **Follow-ups:** a second step on Groq rewrites "and in April?" as a full question, and the model that writes the SQL also gets the previous turn. If the rewrite fails, the UI says so.

## Model evaluation

[`eval/evaluar_modelos.py`](eval/evaluar_modelos.py) asks 15 business questions, each with a hand-written reference SQL. An answer is correct if it returns the same data as the reference; column order and column names don't matter.

| Model (Groq) | RAG | Correct | Mean time |
|---|---|---|---|
| `openai/gpt-oss-120b` | yes | **9/15 (60%)** | 6.0 s |
| `openai/gpt-oss-120b` | no | 7/15 (47%) | 5.4 s |

The RAG examples raise accuracy from 7 to 9 out of 15. The questions that fail show where the model goes wrong:

- **It mixes up money and quantity:** "how much money was sold in 2025?" got the sum of pounds.
- **It counts rows instead of distinct values:**
  - "how many different customers…?" counted sales;
  - "which customer bought the most?" grouped by sale, not by customer.
- **It invents values:** it wrote `'crédito'` with an accent, but the database stores `'credito'`.
- **It returns detail when a total is asked for:** a product's stock came back lot by lot, not summed.

That's why the generated SQL is validated and run read-only: the model is right often, but not always.

To run the evaluation again (needs `GROQ_API_KEY`):

```bash
python database/crear_bd_demo.py
python eval/evaluar_modelos.py --sin-rag-tambien --modelos openai/gpt-oss-120b
```

## Data

[`database/crear_bd_demo.py`](database/crear_bd_demo.py) builds a **synthetic** database that mimics a butcher shop and meat distributor:

- 8 categories, 36 products and 42 customers;
- ≈6,300 sales between 2024 and 2026;
- purchases by lot, with stock drawn down FIFO.

Every name, price and quantity is made up, from a fixed seed.

## Usage

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env              # GROQ_API_KEY: the web UI uses it by default
python database/crear_bd_demo.py

cd app
python sql_test.py --groq                     # terminal, with Groq
python sql_test.py --model fast               # terminal, with local Ollama
streamlit run streamlit_app.py                # web UI
cd .. && python start_api.py                  # API: /api/sql/query, /api/sql/execute, /api/tables…
```

## Tests

```bash
pip install -r requirements-test.txt
pytest -q
```

51 tests, none of which call a model. They check:

- the SQL filter (what it allows and what it blocks);
- that the API can't write even when validation is skipped;
- the cache key;
- that filtering by the "res" (beef) category doesn't include "refrescos" (soft drinks);
- that each session keeps its own history;
- conversation follow-ups: which turn is used as context and what happens when the rewrite fails;
- the synthetic database's consistency and reproducibility.

They run on GitHub Actions on every push.

## Stack

Python 3.12 · SQLite · sentence-transformers + FAISS · Groq · Ollama · LangChain · FastAPI · SQLAlchemy · Streamlit · pytest.

---

**German Ernesto Loáisiga Medina** · [github.com/loaisigager](https://github.com/loaisigager)
