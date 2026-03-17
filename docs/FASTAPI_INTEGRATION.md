# FastAPI Integration Spec

## Visión General

Este documento describe la integración de FastAPI como backend para el proyecto SQLite Query Project, separando la lógica de negocio (FastAPI) de la interfaz de usuario (Streamlit).

## Arquitectura

```
┌─────────────────────────────────────────────────────────────────┐
│                         STREAMLIT UI                            │
│                     (app/streamlit_app.py)                      │
│                                                                  │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────────┐   │
│  │  Modo SQL   │    │ Chat Libre  │    │  Fallback      │   │
│  │  (Groq/Qwen)│    │ (LangChain) │    │  (sql_test.py) │   │
│  └──────┬──────┘    └──────┬──────┘    └────────┬────────┘   │
│         │                   │                     │             │
│         └───────────────────┴─────────────────────┘             │
│                           │                                     │
│                    call_fastapi_query()                         │
│                    call_fastapi_reformulate()                   │
└───────────────────────────┬─────────────────────────────────────┘
                            │
                            │ HTTP POST
                            ▼
┌─────────────────────────────────────────────────────────────────┐
│                       FASTAPI SERVER                            │
│                     (app/main.py)                               │
│                     Puerto: 8000                                │
│                                                                  │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │                    API Routes                             │   │
│  │  /api/sql/query        - Query completo + ejecución     │   │
│  │  /api/sql/reformulate - Reformulación de preguntas      │   │
│  │  /api/sql/generate    - Solo generar SQL               │   │
│  │  /api/sql/validate   - Validar SQL                    │   │
│  │  /api/sql/execute    - Ejecutar SQL                   │   │
│  │  /api/tables         - Listar tablas                   │   │
│  │  /api/tables/{name} - Info de tabla                  │   │
│  └────────────────────────────┬────────────────────────────┘   │
│                               │                                  │
│                               ▼                                  │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │              SQLGeneratorService                        │   │
│  │  (app/services/sql_generator.py)                       │   │
│  │                                                         │   │
│  │  • generate_sql() - Genera SQL con Ollama/Groq        │   │
│  │  • execute_sql()  - Ejecuta SQL en DB                │   │
│  │  • query()        - Genera + ejecuta + retorna        │   │
│  │                                                         │   │
│  │  Proveedores soportados:                               │   │
│  │  • Ollama Local (deepseek-coder-1.7b-instruct)       │   │
│  │  • Ollama Cloud (qwen3-coder-next:cloud)              │   │
│  │  • Groq (llama-3.3-70b-versatile)                    │   │
│  └────────────────────────────┬────────────────────────────┘   │
│                               │                                  │
│                               ▼                                  │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │              Dependencias (Lazy Load)                  │   │
│  │                                                         │   │
│  │  • sql_test.py (ParameterExtractor, build_prompt,     │   │
│  │    extract_sql, detect_tables, etc.)                  │   │
│  │  • RAG (SQLRAGManager) - Solo cuando use_rag=True    │   │
│  │  • Domain Map (DOMAIN_MAP)                            │   │
│  └─────────────────────────────────────────────────────────┘   │
│                                                                  │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │              Database Manager                            │   │
│  │  (app/services/sql_validator.py)                        │   │
│  │                                                         │   │
│  │  • validate_sql_syntax() - Valida sintaxis SQL        │   │
│  │  • validate_sql_schema() - Valida tablas/columnas     │   │
│  │  • execute_sql()       - Ejecuta SELECT               │   │
│  │                                                         │   │
│  │  ⚠️ SOLO SELECT - Bloquea INSERT/UPDATE/DELETE        │   │
│  └─────────────────────────────────────────────────────────┘   │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
                            │
                            │ SQLite
                            ▼
┌─────────────────────────────────────────────────────────────────┐
│                    BASE DE DATOS                                 │
│           /home/germanl/Code/sqlitequery-project/               │
│                      /database/database.sqlite                   │
│                                                                  │
│  Tablas: ventas, detalle_venta, products, categorias,          │
│          inventories, customers, users, sessions, cache         │
└─────────────────────────────────────────────────────────────────┘
```

## Flujo de Datos

### Flujo 1: Query SQL desde Streamlit

```
Streamlit                           FastAPI                          Base de Datos
  │                                    │                                  │
  │  1. Usuario selecciona modelo       │                                  │
  │     (Groq/Qwen/Ollama)             │                                  │
  │                                    │                                  │
  │  2. Llama call_fastapi_query()     │                                  │
  │     con question + config          │                                  │
  │                                    │                                  │
  │───────────────────────────────────▶│                                  │
  │     POST /api/sql/query            │                                  │
  │                                    │                                  │
  │                                    │  3. sql_generator.query()        │
  │                                    │     • Detecta tablas             │
  │                                    │     • Extrae parámetros         │
  │                                    │     • Recupera RAG (si enable)  │
  │                                    │                                  │
  │                                    │  4. Genera prompt               │
  │                                    │                                  │
  │                                    │  5. Llama modelo (Groq/Ollama)  │
  │                                    │◀─────────────────────────────────│
  │                                    │                                  │
  │                                    │  6. Extrae SQL de respuesta     │
  │                                    │                                  │
  │                                    │  7. Valida seguridad (SELECT)    │
  │                                    │                                  │
  │                                    │  8. Valida schema (tablas)      │
  │                                    │                                  │
  │                                    │  9. Ejecuta SQL                 │
  │                                    │─────────────────────────────────▶│
  │                                    │                                  │
  │                                    │ 10. Retorna resultados          │
  │◀──────────────────────────────────│                                  │
  │                                    │                                  │
  │  11. Muestra en UI                │                                  │
```

### Flujo 2: Reformulación de Pregunta

```
Streamlit                           FastAPI
  │                                    │
  │  1. Usuario hace follow-up         │
  │     "ahora de res"                 │
  │                                    │
  │  2. Llama call_fastapi_reformulate │
  │     con question + history         │
  │                                    │
  │───────────────────────────────────▶│
  │     POST /api/sql/reformulate      │
  │                                    │
  │  3. reformulate_with_context()    │
  │     usando LangChain + qwen        │
  │                                    │
  │  4. Retorna pregunta reformulada   │
  │◀──────────────────────────────────│
  │                                    │
  │  5. Continúa flujo normal          │
  │     (Flujo 1)                     │
```

### Flujo 3: Fallback (FastAPI no disponible)

```
Streamlit                           FastAPI                  sql_test.py
  │                                    │                          │
  │  1. Llama call_fastapi_query()    │                          │
  │                                    │                          │
  │                                    │ (No disponible)          │
  │     ConnectionError               │                          │
  │                                    │                          │
  │  2. Usa fallback:                 │                          │
  │     process_question_structured()  │                          │
  │────────────────────────────────────┼─────────────────────────▶│
  │                                    │                          │
  │                                    │  3. Ejecuta igual que    │
  │                                    │     antes directamente   │
  │                                    │                          │
  │  4. Retorna resultados            │                          │
  │◀───────────────────────────────────┼──────────────────────────│
```

## Endpoints

### POST /api/sql/query
**Query completo: genera SQL y lo ejecuta.**

Request:
```json
{
  "question": "¿Ventas de pollo en enero?",
  "model": "deepseek-coder-1.7b-instruct",
  "use_rag": true,
  "prompt_mode": "minimal",
  "use_groq": false,
  "use_cloud": false,
  "groq_model": "llama-3.3-70b-versatile",
  "sql_context": null,
  "validate_before_execute": true
}
```

Response:
```json
{
  "success": true,
  "question": "¿Ventas de pollo en enero?",
  "sql": "SELECT ... FROM ventas ...",
  "valid": true,
  "errors": null,
  "columns": ["fecha", "producto", "cantidad"],
  "rows": [{"fecha": "2024-01-01", "producto": "pollo", "cantidad": 100}],
  "row_count": 50,
  "tables": ["ventas", "detalle_venta", "products"],
  "params": {"producto": "pollo", "mes": "01"},
  "rag_examples": [...],
  "cached": false,
  "execution_time": 1.23,
  "model_used": "llama-3.3-70b-versatile",
  "error": null
}
```

### POST /api/sql/reformulate
**Reformula pregunta con contexto conversacional.**

Request:
```json
{
  "question": "ahora de res",
  "history": [
    {"role": "user", "content": "Ventas de pollo"},
    {"role": "assistant", "content": "SQL: SELECT... (7595 ventas)"}
  ],
  "model": "qwen3-coder-next:cloud"
}
```

Response:
```json
{
  "original_question": "ahora de res",
  "reformulated_question": "Ventas de res",
  "was_reformed": true,
  "model_used": "qwen3-coder-next:cloud"
}
```

## Modelos Soportados

| Modelo | Provider | Tipo | Descripción |
|--------|----------|------|-------------|
| `deepseek-coder-1.7b-instruct` | Ollama | Local | Modelo pequeño, rápido |
| `qwen3-coder-next:cloud` | Ollama | Cloud | Modelo grande en la nube |
| `llama-3.3-70b-versatile` | Groq | Cloud | Modelo rápido de Groq |

## Seguridad

### Validaciones de SQL

1. **Bloqueo de operaciones peligrosas:**
   - INSERT, UPDATE, DELETE, DROP, ALTER, TRUNCATE
   - Verificado en `enforce_safe_sql()` y `validate_sql_schema()`

2. **Validación de sintaxis:**
   - Usa SQLAlchemy para verificar SQL válido

3. **Validación de schema:**
   - Verifica que las tablas existan en la DB
   - Verifica que las columnas sean válidas

## Configuración

### Variables de Entorno (.env)

```bash
# FastAPI
USE_FASTAPI=true
FASTAPI_URL=http://localhost:8000

# Modelos
GROQ_API_KEY=tu_api_key_aqui

# Database
DB_PATH=/home/germanl/Code/sqlitequery-project/database/database.sqlite
```

### Iniciar Servicios

**Terminal 1 - FastAPI:**
```bash
cd /home/germanl/Code/sqlitequery-project
source .venv/bin/activate
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

**Terminal 2 - Streamlit:**
```bash
cd /home/germanl/Code/sqlitequery-project
source .venv/bin/activate
streamlit run app/streamlit_app.py
```

## Logs

Los logs aparecen en la terminal de FastAPI:
- Parámetros extraídos
- Tablas identificadas
- Estado de RAG
- Modelo usado
- SQL generado
- Tiempo de ejecución
- Errores

## Archivos Clave

| Archivo | Descripción |
|---------|-------------|
| `app/main.py` | Aplicación FastAPI |
| `app/api/routes.py` | Endpoints de la API |
| `app/services/sql_generator.py` | Lógica de generación SQL |
| `app/services/sql_validator.py` | Validación y ejecución SQL |
| `app/schemas/validation.py` | Modelos Pydantic |
| `app/streamlit_app.py` | Interfaz Streamlit |
| `app/sql_test.py` | Lógica original (fallback) |

## Estado de la Rama

- **Rama**: `feature/fastapi-integration`
- **Commits**: Integración FastAPI completada
