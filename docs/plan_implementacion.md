# Plan de Implementación - Refactorización SQL Assistant

## Objetivo

Implementar todos los cambios sugeridos en `analisis_codigo.md` para resolver los 7 problemas identificados, reorganizando la estructura del proyecto de forma incremental y segura.

---

## Fase 0: Preparación

### 0.1 Backup del proyecto

```bash
cp -r app app_backup
```

### 0.2 Verificar estado actual

```bash
cd app
source ../.venv/bin/activate
python -c "import streamlit; print(streamlit.__version__)"
```

---

## Fase 1: Crear nueva estructura

### 1.1 Árbol de directorios objetivo

```
proyecto/
├── app/
│   ├── __init__.py
│   ├── config.py                    # NUEVO: constantes y defaults
│   ├── components/                  # NUEVO
│   │   ├── __init__.py
│   │   ├── sidebar.py              # MOVIDO: desde streamlit_app.py
│   │   └── message.py              # NUEVO: render_message, render_rag
│   ├── services/                    # NUEVO
│   │   ├── __init__.py
│   │   ├── database.py             # NUEVO: get_connection()
│   │   ├── reformulator.py         # NUEVO: reformulate_with_context()
│   │   └── chat_handler.py         # NUEVO: handle_sql_question()
│   ├── sql_test.py                 # MODIFICADO: eliminar globales
│   ├── streamlit_app.py            # MODIFICADO: usar nuevos módulos
│   └── chat_langchain.py           # EXISTENTE
├── docs/
└── ...
```

### 1.2 Crear directorios

```bash
mkdir -p app/components app/services
touch app/components/__init__.py app/services/__init__.py
```

---

## Fase 2: Resolver problemas críticos

### 2.1 Problema 1: SQLite en session_state

**Archivo:** `app/services/database.py` (NUEVO)

```python
"""Servicio de base de datos SQLite."""
from contextlib import contextmanager
import sqlite3
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(PROJECT_ROOT, "database", "database.sqlite")


@contextmanager
def get_connection():
    """Context manager para conexión SQLite.
    
    Garantiza que la conexión se cierre siempre,
    evitando corrupción de datos entre reruns de Streamlit.
    """
    conn = sqlite3.connect(DB_PATH)
    try:
        yield conn
    finally:
        conn.close()


def get_all_tables(cursor):
    """Obtiene todas las tablas de la base de datos."""
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    return [row[0] for row in cursor.fetchall()]
```

**Cambios en `app/streamlit_app.py`:**

- Eliminar función `init_connection()` (líneas 73-76)
- Eliminar `st.session_state.conn = None` de inicialización
- Reemplazar uso:

```python
# ANTES (peligroso)
conn = init_connection()
cursor = conn.cursor()

# DESPUÉS (seguro)
with get_connection() as conn:
    cursor = conn.cursor()
    # ... operaciones con cursor
# Conexión se cierra automáticamente
```

---

### 2.2 Problema 2: Mutación de variables globales

**Modificar:** `app/sql_test.py`

Agregar parámetro `config` a `process_question_structured`:

```python
def process_question_structured(
    question: str, 
    cursor, 
    all_tables: list,
    config: dict | None = None
) -> dict:
    """Procesa pregunta y retorna resultado SQL.
    
    Args:
        question: Pregunta en lenguaje natural
        cursor: Cursor de SQLite
        all_tables: Lista de tablas disponibles
        config: Configuración opcional (si es None, usa valores por defecto)
    """
    # Valores por defecto
    if config is None:
        config = {
            "use_rag": True,
            "prompt_mode": "minimal",
            "model_name": "deepseek-coder-1.7b-instruct",
            "use_groq": False,
            "use_cloud": False,
        }
    
    # Usar config en lugar de globales
    USE_RAG = config.get("use_rag", USE_RAG)
    PROMPT_MODE = config.get("prompt_mode", PROMPT_MODE)
    # ... resto de la lógica
```

**Modificar `app/streamlit_app.py`:**

```python
# ANTES (líneas 384-399) - PELIGROSO
sql_module.USE_RAG = st.session_state.use_rag
sql_module.PROMPT_MODE = st.session_state.prompt_mode
sql_module.MODEL_NAME = selected_profile["model_name"]
result = process_question_structured(full_question, cursor, all_tables)

# DESPUÉS - SEGURO
config = {
    "use_rag": st.session_state.use_rag,
    "prompt_mode": st.session_state.prompt_mode,
    "model_name": selected_profile["model_name"],
    "use_groq": st.session_state.is_groq_model,
    "use_cloud": st.session_state.is_cloud_model,
}
with get_connection() as conn:
    cursor = conn.cursor()
    result = process_question_structured(full_question, cursor, all_tables, config=config)
```

---

## Fase 3: Resolver problemas medios

### 3.1 Problema 3: Código de renderizado duplicado

**Archivo:** `app/components/message.py` (NUEVO)

```python
"""Componentes de renderizado de mensajes."""
import streamlit as st


def render_message(msg: dict) -> None:
    """Renderiza un mensaje del chat con SQL, DataFrame y RAG.
    
    Args:
        msg: Diccionario con keys: role, content, sql, df, rag_examples, error, etc.
    """
    # Contenido del mensaje
    if msg.get("chat_response"):
        st.markdown(msg["chat_response"])
    else:
        st.markdown(msg["content"])

    # SQL generado
    if msg.get("sql"):
        with st.expander("📝 **SQL Generado**", expanded=True):
            col1, col2 = st.columns([6, 1])
            with col1:
                st.code(msg["sql"], language="sql")
            with col2:
                _render_copy_button(msg["sql"], key=f"copy_{msg.get('id', 0)}")

    # DataFrame resultados
    if msg.get("df") is not None and not msg["df"].empty:
        st.subheader("📊 Resultados")
        st.dataframe(
            msg["df"], 
            use_container_width=True, 
            hide_index=False
        )
        st.caption(f"✅ {msg.get('row_count', 0)} fila(s) devuelta(s)")
        
        if msg.get("cached"):
            st.caption("⚡ *Del cache*")

    # Contexto RAG
    if msg.get("rag_examples"):
        render_rag_examples(msg["rag_examples"])

    # Error
    if msg.get("error"):
        st.error(f"❌ Error: {msg['error']}")


def render_rag_examples(examples: list) -> None:
    """Renderiza ejemplos del contexto RAG."""
    with st.expander(f"📚 **Contexto RAG** ({len(examples)} ejemplos)"):
        for i, ex in enumerate(examples, 1):
            st.markdown(f"**{i}. Pregunta:** {ex.get('question', 'N/A')}")
            st.code(ex.get('sql', ''), language="sql")
            if ex.get('reasoning'):
                st.markdown(f"   *{ex.get('reasoning')}*")
            st.divider()


def _render_copy_button(text: str, key: str) -> None:
    """Botón que copia texto al portapapeles usando JavaScript."""
    escaped = text.replace("`", "\\`").replace("$", "\\$")
    st.components.v1.html(
        f"""
        <button onclick="navigator.clipboard.writeText(`{escaped}`)"
                style="padding:4px 8px; cursor:pointer; border-radius:4px;
                       border:1px solid #ccc; background:#f0f0f0;">
            📋 Copiar
        </button>
        """,
        height=40
    )
```

**Actualizar `app/streamlit_app.py`:**

```python
from app.components.message import render_message

# Reemplazar bloque de renderizado (líneas 420-458) con:
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        render_message(msg)
```

---

### 3.2 Problema 4: session_state repetitivo

**Archivo:** `app/config.py` (NUEVO)

```python
"""Configuración centralizada de la aplicación."""
from sql_test import USE_RAG, MODEL_PROFILES

PAGE_CONFIG = {
    "page_title": "Asistente SQL",
    "page_icon": "🧠",
    "layout": "wide",
}

DEFAULTS = {
    "chat_mode": "SQL",
    "messages": [],
    "sql_conversation_history": [],
    "use_rag": USE_RAG,
    "prompt_mode": "minimal",
    "groq_configured": False,
    "selected_model_key": "fast",
    "is_groq_model": False,
    "is_cloud_model": False,
    "langchain_chat": None,
    "chat_model_key": "qwen-cloud",
}

CHAT_MODELS = {
    "qwen-cloud": {
        "name": "Ollama Cloud (qwen3-coder-next:cloud)",
        "model": "qwen3-coder-next:cloud",
        "requires_api_key": False,
    },
    "deepseek-local": {
        "name": "Ollama Local (deepseek-coder-1.7b-instruct)",
        "model": "deepseek-coder-1.7b-instruct",
        "requires_api_key": False,
    },
    # ... más modelos
}
```

**Actualizar `app/streamlit_app.py`:**

```python
# ANTES: 12 bloques if repetitivos
if "chat_mode" not in st.session_state:
    st.session_state.chat_mode = "SQL"
if "messages" not in st.session_state:
    st.session_state.messages = []
# ... 10 más

# DESPUÉS:
from app.config import DEFAULTS

for key, default in DEFAULTS.items():
    if key not in st.session_state:
        st.session_state[key] = default
```

---

### 3.3 Problema 5: Reformulación mezclada

**Archivo:** `app/services/reformulator.py` (NUEVO)

```python
"""Servicio de reformulación de preguntas con contexto."""
from chat_langchain import LangChainChat
from langchain_core.messages import HumanMessage, SystemMessage


def reformulate_with_context(
    question: str, 
    history: list, 
    model: str
) -> str:
    """Reformula una pregunta usando el historial de conversación.
    
    Args:
        question: Pregunta actual del usuario
        history: Historial de conversación (lista de dicts con 'role' y 'content')
        model: Nombre del modelo a usar
    
    Returns:
        Pregunta reformulada o original si no hay contexto
    """
    if not history:
        return question

    try:
        # Construir historial en formato legible
        history_text = "\n".join(
            f"{'Usuario' if m['role'] == 'user' else 'Asistente'}: {m['content']}"
            for m in history[-6:]
        )

        prompt = f"""Historial:
{history_text}

Pregunta actual: {question}

Reformula la pregunta para que sea autocontenida. Solo devuelve la pregunta reformulada."""

        temp_chat = LangChainChat(model=model, memory_k=2)
        response = temp_chat.llm.invoke([
            SystemMessage(content="Reformula preguntas SQL con contexto."),
            HumanMessage(content=prompt),
        ])

        result = response.content if hasattr(response, 'content') else str(response)

        if result.strip() and result.strip() != question:
            print(f"🔹 Reformulada: {question} → {result.strip()}")
            return result.strip()

    except Exception as e:
        print(f"⚠️ No se pudo reformular: {e}")

    return question
```

**Actualizar `app/streamlit_app.py`:**

```python
from app.services.reformulator import reformulate_with_context

# En handle_question, reemplazar líneas 306-382 con:
full_question = reformulate_with_context(
    question,
    st.session_state.sql_conversation_history,
    selected_profile["model_name"]
)
```

---

### 3.4 Problema 6: IDs con colisiones

**Actualizar `app/streamlit_app.py`:**

```python
import uuid

# En línea 465, cambiar:
# ANTES
"id": len(st.session_state.messages)

# DESPUÉS
"id": str(uuid.uuid4())
```

---

### 3.5 Problema 7: Botón copiar no funciona

**Solución:** Ya incluido en `app/components/message.py` (sección 3.1)

La función `_render_copy_button()` usa JavaScript real:

```python
navigator.clipboard.writeText(`{escaped}`)
```

---

## Fase 4: Integración final

### 4.1 Imports actualizados en streamlit_app.py

```python
import streamlit as st
import uuid

from app.config import DEFAULTS, PAGE_CONFIG
from app.components.sidebar import render_sidebar
from app.components.message import render_message
from app.services.database import get_connection
from app.services.reformulator import reformulate_with_context
from app.sql_test import process_question_structured, MODEL_PROFILES
```

### 4.2 Verificar funcionamiento

```bash
cd app
source ../.venv/bin/activate
streamlit run streamlit_app.py
```

### 4.3 Limpiar código obsoleto

- Eliminar `init_connection()`原来的定义
- Eliminar bloques duplicados de renderizado
- Eliminar los 12 `if` statements de session_state

---

## Resumen de archivos

| Archivo | Acción | Problemas resueltos |
|---------|--------|---------------------|
| `app/config.py` | Crear | #4 |
| `app/services/database.py` | Crear | #1 |
| `app/services/reformulator.py` | Crear | #5 |
| `app/services/chat_handler.py` | Crear (opcional) | #2 |
| `app/components/message.py` | Crear | #3, #7 |
| `app/components/sidebar.py` | Mover código | - |
| `app/sql_test.py` | Modificar | #2 |
| `app/streamlit_app.py` | Refactorizar | #1-7 |

---

## Orden de implementación recomendado

1. **`app/config.py`** - Base para los demás
2. **`app/services/database.py`** - Crítico, probar primero
3. **`app/components/message.py`** - UI, fácil de probar
4. **`app/services/reformulator.py`** - Lógica, independiente
5. **Actualizar `app/streamlit_app.py`** - Integrar todo
6. **Probar** - Verificar que funciona
7. **Limpiar** - Eliminar código obsoleto

---

## Notas

- La refactorización es **incremental**: cada archivo nuevo puede probarse independientemente
- Mantener `app_backup/` hasta confirmar que todo funciona
- Los tests (si existen) deben ejecutarse después de cada cambio pequeño
