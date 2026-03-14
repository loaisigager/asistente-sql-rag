# Revisión de Código - Asistente SQL Streamlit

## Tabla de Contenido

- [Problemas Críticos](#problemas-críticos)
  - [1. Conexión SQLite en session_state](#1-conexión-sqlite-en-session_state-peligroso)
  - [2. Mutación de variables globales](#2-mutación-de-variables-globales-del-módulo-muy-peligroso)
  - [3. Código de renderizado duplicado](#3-código-de-renderizado-duplicado)
- [Mejoras de Estructura](#mejoras-de-estructura)
  - [4. Inicialización de session_state](#4-inicialización-de-session_state)
  - [5. Separar lógica de reformulación](#5-separar-la-lógica-de-reformulación)
  - [6. IDs con colisiones](#6-ids-con-colisiones)
  - [7. Botón copiar que no copia](#7-botón-copiar-que-no-copia)
- [Estructura de Archivos Sugerida](#estructura-de-archivos-sugerida)
- [App.py Refactorizado](#apppy-refactorizado)
- [Resumen de Prioridades](#resumen-de-prioridades)

---

## Problemas Críticos

### 1. Conexión SQLite en session_state (peligroso)

SQLite no es thread-safe y las conexiones no deben persistir entre reruns de Streamlit.

**❌ ANTES:**

```python
if "conn" not in st.session_state:
    st.session_state.conn = None

def init_connection():
    if st.session_state.conn is None:
        st.session_state.conn = sqlite3.connect(DB_PATH)
    return st.session_state.conn
```

**✅ DESPUÉS - usar context manager:**

```python
from contextlib import contextmanager

@contextmanager
def get_connection():
    conn = sqlite3.connect(DB_PATH)
    try:
        yield conn
    finally:
        conn.close()

# Uso:
with get_connection() as conn:
    cursor = conn.cursor()
    result = handle_question(prompt, cursor, all_tables)
```

**¿Por qué?**

- Las conexiones SQLite pueden corromperse entre reruns
- Streamlit puede ejecutar el script múltiples veces en paralelo
- Un context manager garantiza que la conexión se cierra siempre

---

### 2. Mutación de variables globales del módulo (muy peligroso)

Si dos usuarios usan la app simultáneamente, uno pisa la configuración del otro.

**❌ ANTES - estado global compartido:**

```python
sql_module.USE_RAG = st.session_state.use_rag
sql_module.PROMPT_MODE = st.session_state.prompt_mode
sql_module.MODEL_NAME = selected_profile["model_name"]
sql_module.USE_GROQ = True
sql_module.GROQ_MODEL = selected_profile["model_name"]
```

**✅ DESPUÉS - pasar configuración como parámetro:**

```python
def handle_question(question: str, cursor, tables):
    config = {
        "use_rag": st.session_state.use_rag,
        "prompt_mode": st.session_state.prompt_mode,
        "model_name": selected_profile["model_name"],
        "use_groq": st.session_state.is_groq_model,
        "use_cloud": st.session_state.is_cloud_model,
    }
    result = process_question_structured(question, cursor, tables, config=config)
    return result
```

**¿Por qué?**

- Las variables globales son compartidas por todos los usuarios
- Condiciones de carrera pueden causar bugs difíciles de reproducir
- Pasar configuración como parámetro es más explícito y seguro

---

### 3. Código de renderizado duplicado

El mismo bloque para mostrar SQL, DataFrame y RAG aparece dos veces: una para el historial y otra para mensajes nuevos.

**✅ DESPUÉS - extraer a funciones:**

```python
def render_message(msg):
    """Renderiza un mensaje del chat."""
    if msg.get("chat_response"):
        st.markdown(msg["chat_response"])
    else:
        st.markdown(msg["content"])

    if msg.get("sql"):
        with st.expander("📝 **SQL Generado**", expanded=True):
            st.code(msg["sql"], language="sql")

    if msg.get("df") is not None and not msg["df"].empty:
        st.subheader("📊 Resultados")
        st.dataframe(msg["df"], use_container_width=True, hide_index=False)
        st.caption(f"✅ {msg.get('row_count', 0)} fila(s)")
        if msg.get("cached"):
            st.caption("⚡ *Del cache*")

    if msg.get("rag_examples"):
        render_rag_examples(msg["rag_examples"])

    if msg.get("error"):
        st.error(f"❌ Error: {msg['error']}")


def render_rag_examples(examples):
    """Renderiza ejemplos RAG."""
    with st.expander(f"📚 **Contexto RAG** ({len(examples)} ejemplos)"):
        for i, ex in enumerate(examples, 1):
            st.markdown(f"**{i}. Pregunta:** {ex.get('question', 'N/A')}")
            st.code(ex.get('sql', ''), language="sql")
            if ex.get('reasoning'):
                st.markdown(f"   *{ex.get('reasoning')}*")
            st.divider()
```

**Uso simplificado:**

```python
# Historial
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        render_message(msg)

# Mensaje nuevo
with st.chat_message("assistant"):
    render_message(msg_data)
```

---

## Mejoras de Estructura

### 4. Inicialización de session_state

**❌ ANTES - 12 bloques repetitivos:**

```python
if "chat_mode" not in st.session_state:
    st.session_state.chat_mode = "SQL"
if "messages" not in st.session_state:
    st.session_state.messages = []
if "sql_conversation_history" not in st.session_state:
    st.session_state.sql_conversation_history = []
if "conn" not in st.session_state:
    st.session_state.conn = None
if "use_rag" not in st.session_state:
    st.session_state.use_rag = USE_RAG
if "prompt_mode" not in st.session_state:
    st.session_state.prompt_mode = "minimal"
if "groq_configured" not in st.session_state:
    st.session_state.groq_configured = False
if "selected_model_key" not in st.session_state:
    st.session_state.selected_model_key = "fast"
if "is_groq_model" not in st.session_state:
    st.session_state.is_groq_model = False
if "is_cloud_model" not in st.session_state:
    st.session_state.is_cloud_model = False
if "langchain_chat" not in st.session_state:
    st.session_state.langchain_chat = None
```

**✅ DESPUÉS - diccionario con valores por defecto:**

```python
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

for key, default in DEFAULTS.items():
    if key not in st.session_state:
        st.session_state[key] = default
```

---

### 5. Separar la lógica de reformulación

La función handle_question tiene ~200 líneas. La reformulación sola ocupa ~60 líneas.

**✅ DESPUÉS - función separada:**

```python
def reformulate_with_context(question: str, history: list, model: str) -> str:
    """Reformula una pregunta usando el historial de conversación."""
    if not history:
        return question

    try:
        from chat_langchain import LangChainChat
        from langchain_core.messages import HumanMessage, SystemMessage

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

**Uso en handle_question:**

```python
def handle_question(question: str, cursor, tables):
    selected_profile = MODEL_PROFILES[st.session_state.selected_model_key]

    full_question = reformulate_with_context(
        question,
        st.session_state.sql_conversation_history,
        selected_profile["model_name"]
    )

    result = process_question_structured(full_question, cursor, tables)
    return result
```

---

### 6. IDs con colisiones

**❌ ANTES - puede repetir IDs:**

```python
"id": len(st.session_state.messages)
```

**✅ DESPUÉS - IDs únicos:**

```python
import uuid

"id": str(uuid.uuid4())
```

---

### 7. Botón copiar que no copia

**❌ ANTES - no hace nada real:**

```python
if st.button("📋", key=f"copy_{msg.get('id', 0)}"):
    st.toast("¡Copiado!")
```

**✅ DESPUÉS - copiar real con JavaScript:**

```python
def copy_button(text: str, key: str):
    """Botón que copia al portapapeles."""
    escaped = text.replace("`", "\\`").replace("$", "\\$")
    st.components.v1.html(f"""
        <button onclick="navigator.clipboard.writeText(`{escaped}`)"
                style="padding:4px 8px; cursor:pointer; border-radius:4px;
                       border:1px solid #ccc; background:#f0f0f0;">
            📋 Copiar
        </button>
    """, height=40)
```

---

## Estructura de Archivos Sugerida

```
proyecto/
├── app.py                  # Solo UI principal (limpio)
├── components/
│   ├── __init__.py
│   ├── sidebar.py          # Toda la lógica del sidebar
│   └── message.py          # render_message, render_rag
├── services/
│   ├── __init__.py
│   ├── database.py         # get_connection, queries
│   ├── reformulator.py     # reformulate_with_context
│   └── chat_handler.py     # handle_question, handle_chat
├── config.py               # DEFAULTS, modelos, constantes
├── sql_test.py
├── chat_langchain.py
└── .env
```

### config.py

```python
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
        "name": "Ollama Cloud (qwen3-coder-next:cloud) - 80B MoE",
        "model": "qwen3-coder-next:cloud",
        "requires_api_key": False,
    },
    "deepseek-local": {
        "name": "Ollama Local (deepseek-coder-1.7b-instruct)",
        "model": "deepseek-coder-1.7b-instruct",
        "requires_api_key": False,
    },
    "deepseek-6b-local": {
        "name": "Ollama Local (deepseek-coder-6.7b-instruct)",
        "model": "deepseek-coder-6.7b-instruct",
        "requires_api_key": False,
    },
    "sql-qwen-local": {
        "name": "Ollama Local (sql-qwen)",
        "model": "sql-qwen",
        "requires_api_key": False,
    },
    "gemini": {
        "name": "Google Gemini (gemini-2.0-flash)",
        "model": "gemini-2.0-flash",
        "requires_api_key": True,
    },
}
```

---

## streamlit_app.py Refactorizado

```python
import streamlit as st
from config import DEFAULTS, PAGE_CONFIG
from components.sidebar import render_sidebar
from components.message import render_message
from services.chat_handler import handle_sql_question, handle_chat_question

st.set_page_config(**PAGE_CONFIG)

# Inicializar estado
for key, default in DEFAULTS.items():
    if key not in st.session_state:
        st.session_state[key] = default

st.title("🧠 Asistente SQL")
st.markdown("Pregunta en lenguaje natural y obtén consultas SQL + resultados")

render_sidebar()

# Historial
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        render_message(msg)

# Input
if prompt := st.chat_input("Escribe tu pregunta..."):
    st.session_state.messages.append({
        "role": "user",
        "content": prompt,
        "id": str(__import__("uuid").uuid4()),
    })

    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        if st.session_state.chat_mode == "SQL":
            msg_data = handle_sql_question(prompt)
        else:
            msg_data = handle_chat_question(prompt)

        render_message(msg_data)

    st.session_state.messages.append(msg_data)
    st.rerun()
```

---

## Resumen de Prioridades

| Prioridad | Problema | Impacto |
|-----------|----------|---------|
| 🔴 Alta | Conexión SQLite en session_state | Crashes, corrupción de datos |
| 🔴 Alta | Mutación de variables globales del módulo | Bugs entre usuarios simultáneos |
| 🟡 Media | Código de renderizado duplicado (~100 líneas) | Difícil de mantener, bugs al cambiar uno y no el otro |
| 🟡 Media | Reformulación dentro de handle_question | Función de 200+ líneas ilegible |
| 🟡 Media | Error Pylance línea 230 (acceso a None) | Warning en IDE, posible crash |
| 🟢 Baja | IDs con len() pueden colisionar | Bugs esporádicos en botones |
| 🟢 Baja | Botón copiar no copia realmente | UX incompleta |
| 🟢 Baja | Separar en archivos/módulos | Organización del proyecto |
