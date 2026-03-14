# SQLite Query Project - Context Guide

## Project Overview

A Python-based SQL assistant that uses **RAG (Retrieval-Augmented Generation)** with **Ollama LLM** integration for natural language to SQL query generation. The system translates Spanish natural language questions into SQLite queries for a retail/sales database.

**Key Technologies:**
- Python 3.12+
- Ollama (local LLM inference)
- RAG with FAISS vector search + sentence-transformers embeddings
- SQLite database
- pandas for data manipulation

**Architecture:**
- Main application: `app/sql_test.py` (1547 lines)
- Domain mapping: `domain_map.py` (Spanish terms → database tables)
- Knowledge base: `app/knowledge_base_vectorial.json` (RAG examples + rules)
- Model profiles: `modelfiles/` (Ollama Modelfiles for different models)

## Database Schema

Location: `/home/germanl/database/database.sqlite`

**Core Tables:**
| Table | Description |
|-------|-------------|
| `products` | Product catalog (id, producto_id, nombre, descripcion, precio_por_libraventa, tipo, categoria_id) |
| `categorias` | Product categories (id, nombre) |
| `ventas` | Sales transactions header (id, fecha, total) |
| `detalle_venta` | Sales line items (id, venta_id, producto_id, cantidad, precio_unitario, pago) |
| `inventories` | Purchase/inventory records (id, producto_id, categoria_id, proveedores, factura_compra, fecha_compra, costo_compra, existencia, etc.) |

**Key Relationships:**
- `ventas` → `detalle_venta` (venta_id FK)
- `detalle_venta` → `products` (producto_id FK)
- `products` → `categorias` (categoria_id FK)
- `inventories` → `products` (producto_id FK)

## Building and Running

### Setup

```bash
# Activate virtual environment
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### Running the Application

```bash
# Navigate to app directory and run
cd app && python sql_test.py

# Run with options
python sql_test.py --no-rag                    # Disable RAG
python sql_test.py --model <model_name>        # Use different model
python sql_test.py --prompt-mode minimal       # Options: full, schema, minimal, qwen
```

### Model Profiles

| Profile | Model | Prompt Mode | Description |
|---------|-------|-------------|-------------|
| `fast` | deepseek-coder-1.7b-instruct | minimal | Fast responses |
| `stable` | deepseek-coder-1.3b-instruct | full/schema | More detailed |
| `qwen` | qwen-1.7b | qwen | Qwen-optimized |
| `cloud-qwen` | qwen3-coder-next:cloud | - | Cloud model (80B MoE) |
| `cloud-deepseek` | deepseek-v3.1:671b-cloud | - | Cloud model (671B) |

### Ollama Requirements

1. Ollama must be running at `http://localhost:11434`
2. Required models must be downloaded locally
3. Modelfiles are located in `modelfiles/` and point to local model binaries at `/home/germanl/models/`

```bash
# Check Ollama status
curl http://localhost:11434/api/tags

# Start Ollama (if not running)
ollama serve
# or
sudo systemctl start ollama
```

## Testing Commands

```bash
# Run all tests
python -m pytest

# Run specific test
python -m pytest tests/test_file.py::test_function_name

# Run with coverage
python -m pytest --cov=app --cov-report=html
```

## Lint/Format Commands

```bash
# Format with black
black app/
black --check app/

# Lint with ruff
ruff check app/
ruff check --fix app/

# Type checking
mypy app/

# Full check (pre-commit)
black app/ && ruff check app/ && mypy app/
```

## Development Conventions

### Code Style

- **Language:** Spanish for comments, docstrings, and user-facing strings
- **Imports:** stdlib → third-party → local modules
- **Naming:** snake_case for functions/variables, PascalCase for classes, UPPER_SNAKE_CASE for constants
- **Type hints:** Required for all function signatures
- **Docstrings:** Triple quotes for classes and public methods

### Example Function Signature

```python
def extract_sql(text: str) -> str | None:
    """Extrae consulta SQL de texto en lenguaje natural."""
    ...
```

### Error Handling

```python
try:
    result = risky_operation()
except ValueError as e:
    logger.error(f"Invalid value: {e}")
    raise
except Exception as e:
    logger.error(f"Unexpected error: {e}")
    return None
```

### Key Components

1. **SQLRAGManager** (`app/sql_test.py`): Manages vector search for SQL examples using FAISS
2. **ParameterExtractor** (`app/sql_test.py`): Extracts dynamic parameters (proveedor, categoria, producto, mes, año) from questions
3. **DOMAIN_MAP** (`domain_map.py`): Maps Spanish terms to database tables

### Pre-commit Checklist

- [ ] Code formatted with black
- [ ] Linting passes with ruff
- [ ] Type hints added to new functions
- [ ] Docstrings added for new classes/methods
- [ ] Tests pass

## Project Structure

```
sqlitequery-project/
├── app/
│   ├── sql_test.py              # Main application (1547 lines)
│   ├── sql_plan_cache.json      # SQL query cache
│   └── knowledge_base_vectorial.json  # RAG knowledge base (examples + rules)
├── modelfiles/
│   ├── deepseek-coder-1.7b.Modelfile
│   ├── deepseek-coder-1.3b.Modelfile
│   └── qwen-1.7b.Modelfile
├── .venv/                       # Virtual environment
├── domain_map.py                # Domain terminology mapping
├── requirements.txt             # Python dependencies
├── AGENTS.md                    # AI agent guidelines
├── USAGE.md                     # User guide (Spanish)
└── Modelfile                    # Active model profile (copied at runtime)
```

## Key Dependencies

| Package | Purpose |
|---------|---------|
| pandas | Data manipulation and SQL results |
| requests | Ollama API communication |
| sqlparse | SQL formatting |
| sentence-transformers | Text embeddings for RAG |
| faiss-cpu | Vector similarity search |
| numpy | Numerical operations |
| tabulate | Table formatting |
| Levenshtein | Fuzzy string matching |

## RAG System

The RAG system uses:
- **Model:** `paraphrase-multilingual-MiniLM-L12-v2` for embeddings
- **Index:** FAISS IndexFlatL2 for vector search
- **Knowledge Base:** `app/knowledge_base_vectorial.json` with examples and rules
- **Fallback:** Keyword search with Jaccard similarity if vector search fails

## Common Operations

```bash
# Check available Ollama models
curl http://localhost:11434/api/tags

# Test RAG without vector search
python app/sql_test.py --no-rag

# Use specific model directly
python app/sql_test.py --model "deepseek-coder-1.7b-instruct"
```
