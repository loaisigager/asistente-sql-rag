# Guía de Implementación: Interfaz de Chat con Streamlit

## Descripción General

Esta guía documenta la implementación de una interfaz web de chat usando Streamlit para el asistente SQL existente. La aplicación permite a los usuarios hacer preguntas en lenguaje natural y obtener consultas SQL junto con los resultados de la base de datos.

## Arquitectura

```
┌─────────────────────────────────────────────────────────────┐
│                    Navegador (Browser)                       │
│  ┌─────────────────────────────────────────────────────┐   │
│  │              Interfaz Streamlit                       │   │
│  │  - Chat UI (mensajes)                               │   │
│  │  - Sidebar (configuración)                          │   │
│  │  - Resultados en DataFrame interactivo              │   │
│  └─────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                   Terminal / Consola                        │
│  - Logs técnicos (RAG, prompts, timings)                   │
│  - Detalle de ejecución                                    │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                    Lógica (sql_test.py)                     │
│  - process_question_structured()                            │
│  - RAG + Ollama + SQL execution                            │
└─────────────────────────────────────────────────────────────┘
```

## Archivos Modificados/Creados

### 1. `app/domain_map.py` (Movido)
- **Ubicación anterior:** Raíz del proyecto
- **Nueva ubicación:** `app/domain_map.py`
- **Cambio:** Se movió a la carpeta `app/` para mantener la estructura organizada

### 2. `app/sql_plan_cache.json` (Movido)
- **Ubicación anterior:** Raíz del proyecto
- **Nueva ubicación:** `app/sql_plan_cache.json`
- **Cambio:** Se movió a la carpeta `app/`

### 3. `app/sql_test.py` (Modificado)
- **Cambios realizados:**
  - Actualizada referencia a `SQL_CACHE_PATH` para usar ruta relativa a `app/`
  - Actualizado import de `domain_map` para buscar en el mismo directorio
  - Agregada nueva función `process_question_structured()` que retorna un dict con toda la información

### 4. `app/streamlit_app.py` (Nuevo)
- **Propósito:** Interfaz de chat con Streamlit
- **Características:**
  - Chat UI con historial de mensajes
  - Sidebar de configuración
  - Visualización de SQL generado
  - Tabla de resultados interactiva
  - Expander para contexto RAG
  - Soporte para Groq y Ollama Cloud
  - Input de API key de Groq en el sidebar

### 5. `requirements.txt` (Actualizado)
- **Nuevas dependencias agregadas:**
  - `streamlit>=1.28`
  - `Levenshtein>=0.21`
  - `python-dotenv>=1.0`

### 6. `.env` (Nuevo)
- **Propósito:** Almacenar tokens de API de forma segura
- **Contenido:**
  ```
  HF_TOKEN=tu_token_de_huggingface
  ```

---

## Pasos de Implementación

### Paso 1: Reorganización de Archivos

Se movieron los archivos de la raíz a la carpeta `app/`:

```bash
mv domain_map.py app/
mv sql_plan_cache.json app/
```

### Paso 2: Actualización de Rutas en `sql_test.py`

**Antes:**
```python
SQL_CACHE_PATH = "sql_plan_cache.json"

# En detect_tables():
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from domain_map import DOMAIN_MAP
```

**Después:**
```python
SQL_CACHE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sql_plan_cache.json")

# En detect_tables():
from domain_map import DOMAIN_MAP
```

### Paso 3: Creación de Función Estructurada

Se agregó `process_question_structured()` en `sql_test.py` que retorna un diccionario con toda la información procesada:

```python
def process_question_structured(question: str, cursor, all_tables: list) -> dict:
    """Procesa pregunta y retorna estructura de datos (para Streamlit UI)."""
    return {
        "success": bool,           # Si la query fue exitosa
        "question": str,           # Pregunta original
        "sql": str or None,        # SQL generado
        "df": DataFrame or None,  # Resultados
        "tables": list,            # Tablas usadas
        "params": dict,            # Parámetros extraídos
        "rag_examples": list,      # Ejemplos RAG
        "error": str or None,      # Mensaje de error
        "row_count": int,          # Número de filas
        "cached": bool,            # Si vino del cache
    }
```

### Paso 4: Creación de Interfaz Streamlit

Archivo: `app/streamlit_app.py`

**Características implementadas:**

1. **Session State** - Persistencia de datos entre recargas:
   - `messages`: Historial de chat
   - `conn`: Conexión a SQLite
   - `use_rag`: Configuración RAG
   - `prompt_mode`: Modo de prompt
   - `selected_model_key`: Modelo seleccionado
   - `is_groq_model`: Si el modelo es Groq
   - `is_cloud_model`: Si el modelo es Cloud

2. **Sidebar de Configuración:**
   - Toggle RAG on/off
   - Selector de modelo (Ollama local, Groq, Cloud)
   - Input de API key para Groq
   - Selector de prompt mode
   - Botón Clear chat

3. **Interfaz de Chat:**
   - Input de texto para preguntas
   - Historial de mensajes
   - Spinner "Pensando..." durante procesamiento

4. **Visualización de Resultados:**
   - SQL generado (con botón copy)
   - DataFrame interactivo
   - Indicador de cache
   - Contexto RAG expandible

### Paso 5: Instalación de Dependencias

```bash
pip install streamlit Levenshtein python-dotenv
```

---

## Uso de la Aplicación

### Ejecutar la Aplicación

```bash
# Desde la raíz del proyecto
streamlit run app/streamlit_app.py
```

La aplicación se abrirá en el navegador en `http://localhost:8501`

### Uso Básico

1. Escribir una pregunta en el campo de texto
2. Presionar Enter o hacer clic en el botón de envío
3. Ver los resultados en la interfaz

**Ejemplos de preguntas:**
- "¿Cuáles son los productos más vendidos?"
- "¿Cuántas libras de pollo se vendieron en enero?"
- "¿Qué proveedor tiene más ventas?"

### Configuración (Sidebar)

| Opción | Descripción |
|--------|-------------|
| Enable RAG | Toggle para usar embeddings en la búsqueda |
| Seleccionar modelo | Elegir entre Ollama local, Groq o Cloud |
| Prompt mode | Modo de prompt (minimal, full, schema, qwen, cloud, groq) |
| Clear chat | Limpiar historial de conversación |

### Dual Output: Consola + UI

**En la interfaz (navegador):**
- Pregunta realizada
- SQL generado
- Resultados en tabla
- Contexto RAG (opcional)

**En la terminal/consola:**
- Detalle técnico completo
- Proceso de RAG
- Prompt enviado al LLM
- Tiempos de ejecución
- Logs de errores

---

## Uso de Groq en Streamlit

### Configuración Inicial

1. Selecciona **"groq"** en el dropdown de modelos del sidebar
2. Si no tenés una API key configurada, aparecerá un campo para ingresarla
3. Ingresa tu API key de Groq
4. Haz clic en "💾 Guardar API Key"
5. La API key se guardará en `~/.groq_config` para futuras sesiones

### Modelos Disponibles

| Clave | Modelo | Descripción |
|-------|--------|-------------|
| `fast` | deepseek-coder-1.7b | Modelo local rápido |
| `stable` | deepseek-coder-1.3b | Modelo local estable |
| `qwen` | qwen-1.7b | Modelo local alternativo |
| `groq` | openai/gpt-oss-120b | Groq Cloud (predeterminado) |

Las preguntas de seguimiento las reescribe siempre Groq, con el modelo `REFORMULATOR_MODEL` de `app/config.py`.

### Obtener API Key de Groq

1. Visita https://console.groq.com
2. Crea una cuenta gratuita
3. Ve a "API Keys"
4. Crea una nueva key
5. Copia y guarda tu key

### Resolver Errores Comunes

**Error: "Modelo no seleccionado"**
- Asegurate de seleccionar un modelo del dropdown en el sidebar
- El modelo debe estar seleccionado antes de enviar la pregunta

**Error de conexión Groq**
- Verificá que la API key sea correcta
- Verificá tu conexión a internet
- Chequeá https://status.groq.com para ver si hay problemas

---

## Uso de Hugging Face (RAG)

### Configuración con Token

El modelo de embeddings de sentence-transformers usa Hugging Face. Para evitar warnings y tener mayor velocidad:

1. Obtén un token en: https://huggingface.co/settings/tokens
2. Editá el archivo `.env` en la raíz del proyecto:
   ```
   HF_TOKEN=tu_token_aqui
   ```
3. Ejecutá la aplicación normalmente

### Beneficios de configurar HF_TOKEN
- Mayor velocidad de descarga de modelos
- Mayor límite de rate (rate limits)
- Elimina el warning de autenticación

---

## Chat Libre con LangChain (Gemini)

### ¿Qué es?

LangChain permite tener **memoria conversacional** sin aumentar los tokens del prompt. El historial se maneja internamente y solo los últimos 3 mensajes se incluyen en el contexto.

### Modos Disponibles

| Modo | Descripción | Modelo |
|------|-------------|--------|
| **SQL** | Genera consultas SQL a la base de datos | Groq/Ollama |
| **Chat Libre** | Conversación normal con memoria | Groq (predeterminado), Ollama local o Gemini |

### Cómo Usar Chat Libre

1. En el sidebar, cambiá el **Modo** de "SQL" a "Chat Libre"
2. Escribí tu pregunta
3. La siguiente pregunta recordará el contexto anterior

**Ejemplo:**
```
Usuario: ¿Qué es una consulta SQL?
Gemini: Una consulta SQL es...

Usuario: ¿Y cómo sería para obtener ventas de enero?
Gemini: Para obtener ventas de enero, sería: SELECT ...
```

(Nota: El contexto se maneja automáticamente, no en el prompt)

### Configuración

- **API Key**: Ya configurada en `.env` (GOOGLE_API_KEY)
- **Modelo**: `gemini-1.5-flash` (configurable en `chat_langchain.py`)
- **Memoria**: Últimos 3 mensajes (configurable con `k=3`)

### Archivos Relacionados

| Archivo | Descripción |
|---------|-------------|
| `app/chat_langchain.py` | Clase `LangChainChat` con memoria |
| `app/streamlit_app.py` | Toggle SQL/Chat Libre |

### Dependencias

```bash
pip install langchain langchain-community langchain-google-genai
```

---

## Estructura del Proyecto

```
sqlitequery-project/
├── app/
│   ├── sql_test.py              # Lógica principal SQL
│   ├── streamlit_app.py          # Interfaz Streamlit
│   ├── chat_langchain.py        # Chat con memoria (LangChain)
│   ├── domain_map.py            # Mapeo de dominios
│   ├── sql_plan_cache.json      # Cache de queries
│   └── knowledge_base_vectorial.json
├── .env                         # Variables de entorno (tokens)
├── requirements.txt             # Dependencias
├── Modelfile                    # Configuración Ollama
├── GUIA_STREAMLIT.md           # Esta guía
└── AGENTS.md                   # Guía de desarrollo
```

---

## Funcionalidades Opcionales Implementadas

- [x] Mostrar SQL generado
- [x] Indicador "Pensando..." durante generación
- [x] Botón para copiar SQL
- [x] Configuración en sidebar (modelo, RAG, prompt mode)
- [x] Resultados en DataFrame interactivo (sortable, filterable)
- [x] Contexto RAG expandible
- [x] Dual output (UI limpia + consola técnica)
- [x] Soporte para Groq con input de API key en sidebar
- [x] Soporte para Ollama Cloud
- [x] Carga de token HF desde archivo .env
- [x] Chat Libre con LangChain (memoria conversacional)
- [x] Toggle entre modo SQL y Chat Libre

---

## Solución de Problemas

### Error: "No module named 'streamlit'"

```bash
pip install streamlit
```

### Error: "No module named 'Levenshtein'"

```bash
pip install Levenshtein
```

### Error: "Modelo no seleccionado"

- Asegurate de seleccionar un modelo del dropdown en el sidebar
- El modelo debe estar seleccionado antes de enviar la pregunta
- Verificá que el índice del modelo sea válido

### Error de Groq: "Invalid API key"

```bash
# Eliminar config y re-ingresar
rm ~/.groq_config
# Luego en la app, ingreas nueva key
```

### La aplicación no carga

1. Verificar que Ollama esté corriendo (si usás modelos locales)
2. Verificar que la base de datos exista en la ruta configurada
3. Revisar la terminal para ver errores detallados
4. Verificar el token de Hugging Face en `.env`

### Warning de HF: "UNEXPECTED: can be ignored..."

- Este warning aparece porque sentence-transformers detecta diferente arquitectura
- Para eliminarlo, configurá el token HF en `.env`:
  ```
  HF_TOKEN=tu_token_de_huggingface
  ```

---

## Personalización

### Cambiar Título de la Página

En `streamlit_app.py`:
```python
st.set_page_config(
    page_title="Tu Título Aquí",
    page_icon="🤖",
    layout="wide",
)
```

### Agregar Más Opciones al Sidebar

En `streamlit_app.py`, dentro del bloque `with st.sidebar:`:
```python
nueva_opcion = st.checkbox("Nueva opción", value=False)
```

### Cambiar el Modelo por Defecto

En `sql_test.py`:
```python
MODEL_NAME = "tu-modelo-por-defecto"
```

O en `streamlit_app.py`, cambia el valor inicial de:
```python
st.session_state.selected_model_key = "fast"  # cambia "fast" por el modelo que quieras
```

---

## Notas Adicionales

- La aplicación usa el modo dual: interfaz limpia en navegador + logs técnicos en consola
- El historial de chat se pierde al recargar la página (no se guarda en persistencia)
- El cache de SQL (`sql_plan_cache.json`) funciona igual que en la versión CLI
- Los modelos disponibles dependen de la configuración en `MODEL_PROFILES` en `sql_test.py`
- El sidebar se reconfigura en cada rerun de Streamlit, por lo que las selections se mantienen en session_state
