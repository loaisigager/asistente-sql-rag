# AGENTS.md - AI Agent Guidelines

## Project Overview

Python-based SQL assistant using RAG (Retrieval-Augmented Generation) with Ollama LLM integration for natural language to SQL query generation.

**Python Version:** 3.12+  
**Virtual Environment:** `.venv/` (always activate before working)

## Commands

```bash
# Run application
source .venv/bin/activate && cd app
python sql_test.py                                    # Main CLI
streamlit run streamlit_app.py                        # Web UI
python sql_test.py --prompt-mode minimal --no-rag     # Options: model, no-rag, prompt-mode

# Install
pip install -r requirements.txt

# Test (when tests exist)
pytest                                                # All tests
pytest tests/test_module.py::test_function_name       # Single test
pytest --cov=app --cov-report=html                    # Coverage

# Lint/Format
black app/ && ruff check app/ && mypy app/            # Full check
black --check app/                                    # Check only
```

## Code Style Guidelines

### Imports

Order: stdlib → third-party → local modules

```python
# Standard library
import os
import re
import json
import sqlite3
from datetime import datetime

# Third-party
import pandas as pd
import requests
import numpy as np
from sentence_transformers import SentenceTransformer

# Local (from app/)
from domain_map import DOMAIN_MAP
```

### Naming Conventions

| Type | Convention | Example |
|------|-----------|---------|
| Variables/functions | snake_case | `extract_sql()`, `ollama_timeout` |
| Classes | PascalCase | `SQLRAGManager`, `ParameterExtractor` |
| Constants | UPPER_SNAKE_CASE | `DB_PATH`, `PROMPT_MODE`, `JOIN_GRAPH` |
| Private methods | _leading_underscore | `_normalize_text()`, `_find_exact_match()` |
| Type aliases | PascalCase | `TableName`, `SQLResult` |

### Type Hints

Use type hints consistently (Python 3.12+ style with `|` union):

```python
def extract_sql(text: str) -> str | None:
    ...

def normalize_question(question: str) -> str:
    ...

def load_catalogs(cls, cursor: sqlite3.Cursor) -> None:
    ...
```

### Docstrings

Use Spanish for consistency with existing codebase. Class and public method docstrings required:

```python
class ParameterExtractor:
    """Extrae parámetros dinámicos de preguntas en lenguaje natural."""
    
    @classmethod
    def extract(cls, question: str) -> dict[str, any]:
        """Extrae parámetros de preguntas en lenguaje natural."""
        ...
```

### Error Handling

Specific exceptions with context. Use logger or print consistently:

```python
try:
    result = risky_operation()
except ValueError as e:
    print(f"❌ Invalid value: {e}")
    raise
except Exception as e:
    print(f"⚠️ Unexpected error: {e}")
    return None
```

### String Formatting

Use f-strings for readability:

```python
# Good
query = f"SELECT * FROM {table} WHERE id = {id}"
print(f"⏱️ Tiempo: {elapsed}s")

# Avoid .format() or % formatting
query = "SELECT * FROM {} WHERE id = {}".format(table, id)
```

### Global Variables

Declare at module level with UPPER_CASE. Minimize usage:

```python
DB_PATH = "/home/germanl/database/database.sqlite"
OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL_NAME = "deepseek-coder-1.7b-instruct"
JOIN_GRAPH = {"ventas": {"detalle_venta": "ventas.id = detalle_venta.venta_id"}}
```

### Code Patterns

- SQL: Uppercase keywords, indent joins
- DB: Use context managers `with sqlite3.connect()`
- Fuzzy: Levenshtein ratio (0-1 scale)
- Regex: `re.IGNORECASE` for Spanish text

## Project Structure

```
app/
├── sql_test.py                 # Main CLI
├── streamlit_app.py            # Web UI
├── domain_map.py               # Domain mappings
├── sql_plan_cache.json         # Query cache
└── knowledge_base_vectorial.json  # RAG knowledge
modelfiles/.                    # Ollama configs
.venv/                          # Python 3.12+
Modelfile                       # Active model
requirements.txt
```

## Key Dependencies

- **pandas**: Data/SQL results display
- **requests**: Ollama/Groq API
- **sqlparse**: SQL formatting
- **sentence-transformers**: RAG embeddings
- **faiss-cpu**: Vector search
- **tabulate**: CLI table formatting
- **Levenshtein**: String similarity
- **groq**: Optional API client

## Database

SQLite at `/home/germanl/database/database.sqlite`

Tables: `ventas`, `detalle_venta`, `products`, `categorias`, `inventories`

Use parameterized queries for user input.
