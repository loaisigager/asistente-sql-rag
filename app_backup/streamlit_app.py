import os
import sqlite3

import streamlit as st
from dotenv import load_dotenv
import sql_test as sql_module
from sql_test import (
    DB_PATH,
    MODEL_PROFILES,
    USE_RAG,
    load_groq_api_key,
    process_question_structured,
    save_groq_api_key,
)

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(project_root, ".env"))

try:
    from chat_langchain import LangChainChat

    LANGCHAIN_AVAILABLE = True
except ImportError:
    LANGCHAIN_AVAILABLE = False
    LangChainChat = None

st.set_page_config(
    page_title="Asistente SQL",
    page_icon="🧠",
    layout="wide",
)

if "chat_mode" not in st.session_state:
    st.session_state.chat_mode = "SQL"

if "messages" not in st.session_state:
    st.session_state.messages = []

if "sql_conversation_history" not in st.session_state:
    st.session_state.sql_conversation_history = (
        []
    )  # Historial para modo SQL con memoria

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


def init_connection():
    if st.session_state.conn is None:
        st.session_state.conn = sqlite3.connect(DB_PATH)
    return st.session_state.conn


def get_all_tables(cursor):
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    return [row[0] for row in cursor.fetchall()]


def setup_groq():
    """Configura Groq si está seleccionado."""
    api_key = load_groq_api_key()

    if not api_key:
        st.sidebar.markdown("---")
        st.sidebar.markdown("### 🔑 Configuración Groq")
        st.sidebar.markdown(
            "Necesitas una API key de Groq. La obtener en: https://console.groq.com"
        )

        new_key = st.sidebar.text_input("Ingresa tu API key de Groq:", type="password")
        if st.sidebar.button("💾 Guardar API Key"):
            if new_key:
                if save_groq_api_key(new_key):
                    os.environ["GROQ_API_KEY"] = new_key
                    st.session_state.groq_configured = True
                    st.sidebar.success("✅ API key guardada!")
                    st.rerun()
                else:
                    os.environ["GROQ_API_KEY"] = new_key
                    st.session_state.groq_configured = True
                    st.sidebar.warning("⚠️ API key guardada solo para esta sesión")
                    st.rerun()
            else:
                st.sidebar.error("❌ Ingresa una API key válida")
        return False

    os.environ["GROQ_API_KEY"] = api_key
    st.session_state.groq_configured = True
    return True


st.title("🧠 Asistente SQL")
st.markdown("Pregunta en lenguaje natural y obtén consultas SQL + resultados")

with st.sidebar:
    st.header("⚙️ Configuración")

    st.session_state.chat_mode = st.radio(
        "Modo",
        options=["SQL", "Chat Libre"],
        index=0 if st.session_state.chat_mode == "SQL" else 1,
        horizontal=True,
        help="SQL: Genera consultas SQL. Chat Libre: Conversación normal con memoria.",
    )

    st.divider()

    if st.session_state.chat_mode == "SQL":
        st.session_state.use_rag = st.checkbox(
            "Enable RAG",
            value=st.session_state.use_rag,
            help="Usar embeddings para recuperar ejemplos relevantes",
        )

        st.divider()
        st.subheader("🤖 Modelo SQL")

        model_keys = list(MODEL_PROFILES.keys())
        current_index = (
            model_keys.index(st.session_state.selected_model_key)
            if st.session_state.selected_model_key in model_keys
            else 0
        )

        st.session_state.selected_model_key = st.selectbox(
            "Seleccionar modelo",
            options=model_keys,
            index=current_index,
            format_func=lambda x: f"{x} - {MODEL_PROFILES[x].get('description', MODEL_PROFILES[x]['model_name'])}",
            key="model_selector",
        )

        selected_profile = MODEL_PROFILES[st.session_state.selected_model_key]
        st.session_state.is_groq_model = selected_profile.get("is_groq", False)
        st.session_state.is_cloud_model = selected_profile.get("is_cloud", False)

        if st.session_state.is_groq_model:
            groq_setup_ok = setup_groq()
            if not groq_setup_ok:
                st.warning("⚠️ Groq requiere API key.")

        st.session_state.prompt_mode = st.selectbox(
            "Prompt mode",
            options=["minimal", "full", "schema", "qwen", "cloud", "groq"],
            index=["minimal", "full", "schema", "qwen", "cloud", "groq"].index(
                st.session_state.prompt_mode
            ),
        )

    else:
        st.subheader("💬 Chat Libre")

        # Model selection for Chat Libre
        chat_models = {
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

        if "chat_model_key" not in st.session_state:
            st.session_state.chat_model_key = (
                "qwen-cloud"  # Default: qwen3-coder-next:cloud
            )

        st.session_state.chat_model_key = st.selectbox(
            "Modelo para Chat Libre",
            options=list(chat_models.keys()),
            index=list(chat_models.keys()).index(st.session_state.chat_model_key),
            format_func=lambda x: chat_models[x]["name"],
        )

        selected_chat_model = chat_models[st.session_state.chat_model_key]

        if selected_chat_model["requires_api_key"]:
            google_api_key = os.environ.get("GOOGLE_API_KEY")
            if not google_api_key:
                st.warning("⚠️ GOOGLE_API_KEY no encontrada en .env")
            else:
                st.caption("✅ GOOGLE_API_KEY cargada")
        else:
            if ":cloud" in selected_chat_model["model"]:
                st.caption("☁️ Usando Ollama Cloud (requiere conexión a internet)")
            else:
                st.caption("🔌 Usando Ollama Local")

        if not LANGCHAIN_AVAILABLE:
            st.error(
                "⚠️ LangChain no está instalado. Ejecuta: pip install langchain langchain-google-genai"
            )
        else:
            # Initialize chat with selected model
            need_init = st.session_state.langchain_chat is None

            # Check if model changed
            chat_obj = st.session_state.langchain_chat

            if (
                not need_init
                and chat_obj is not None
                and getattr(chat_obj, "model", None) != selected_chat_model["model"]
            ):
                print(
                    f"🔹 Modelo cambiado: {chat_obj.model} -> {selected_chat_model['model']}"
                )
                st.session_state.langchain_chat = None
                need_init = True
                st.rerun()

            if need_init:
                try:
                    print(
                        f"🔹 Inicializando LangChainChat con modelo: {selected_chat_model['model']}"
                    )
                    chat_instance = LangChainChat(model=selected_chat_model["model"])
                    assert (
                        chat_instance is not None
                    ), "LangChainChat initialization failed"
                    st.session_state.langchain_chat = chat_instance
                    st.success("✅ Chat inicializado")
                except Exception as e:
                    import traceback

                    print(f"❌ Error al inicializar LangChainChat: {e}")
                    print(traceback.format_exc())
                    st.error(f"❌ Error al inicializar Chat: {e}")
                    with st.expander("🔍 Detalles"):
                        st.code(traceback.format_exc())

            if st.button("🔄 Reiniciar chat", use_container_width=True):
                if st.session_state.langchain_chat:
                    st.session_state.langchain_chat.clear_history()
                st.session_state.messages = []
                st.rerun()

            if st.session_state.langchain_chat:
                try:
                    history = st.session_state.langchain_chat.get_history_text()
                    st.caption(
                        f"📜 Historial: {len(st.session_state.langchain_chat.get_history())} mensajes"
                    )
                except Exception as e:
                    print(f"⚠️ Error al obtener historial: {e}")
                    st.caption("📜 Historial: no disponible")

    st.divider()

    if st.button("🗑️ Clear chat", use_container_width=True):
        st.session_state.messages = []
        if (
            st.session_state.chat_mode == "Chat Libre"
            and st.session_state.langchain_chat
        ):
            st.session_state.langchain_chat.clear_history()
        elif st.session_state.chat_mode == "SQL":
            # Limpiar historial de conversación SQL
            st.session_state.sql_conversation_history = []
            print("🔹 Historial de conversación SQL limpiado")
        st.rerun()

    st.divider()
    st.markdown(
        "**ℹ️ Tech Info:** Los detalles técnicos se muestran en la terminal/consola"
    )

conn = None
cursor = None
all_tables = []

if st.session_state.chat_mode == "SQL":
    conn = init_connection()
    cursor = conn.cursor()
    all_tables = get_all_tables(cursor)


def handle_question(question: str):
    if st.session_state.chat_mode != "SQL":
        return {"success": False, "error": "Modo chat seleccionado"}

    if (
        st.session_state.selected_model_key is None
        or st.session_state.selected_model_key not in MODEL_PROFILES
    ):
        st.error("⚠️ Por favor selecciona un modelo en el sidebar")
        return {"success": False, "error": "Modelo no seleccionado"}

    selected_profile = MODEL_PROFILES[st.session_state.selected_model_key]

    # Agregar contexto conversacional si hay historial
    full_question = question

    # Si hay historial de conversación, usar LangChain para reformular la pregunta con contexto
    if (
        hasattr(st.session_state, "sql_conversation_history")
        and st.session_state.sql_conversation_history
    ):
        try:
            # Crear instancia temporal de LangChainChat con el modelo actual
            from chat_langchain import LangChainChat

            # Usar el mismo modelo que está configurado para SQL
            sql_model = selected_profile["model_name"]

            # Convertir modelo SQL a formato Ollama si es necesario
            if not sql_model.endswith(":cloud") and ":" not in sql_model:
                # Es un modelo local, usar directamente
                ollama_model = sql_model
            else:
                ollama_model = sql_model

            print(
                f"🔹 SQL Mode: Reformulando pregunta con contexto usando {ollama_model}"
            )

            # Crear chat temporal solo para reformular
            temp_chat = LangChainChat(model=ollama_model, memory_k=2)

            # Construir historial de conversación en formato legible
            history_text = ""
            for msg in st.session_state.sql_conversation_history[
                -6:
            ]:  # Últimos 6 mensajes
                if msg["role"] == "user":
                    history_text += f"Usuario: {msg['content']}\n"
                    if msg.get("reformulated"):
                        history_text += f"  (reformulado: {msg['reformulated']})\n"
                elif msg["role"] == "assistant":
                    history_text += f"Asistente: {msg['content']}\n"

            reformulate_prompt = f"""Eres un asistente que ayuda a reformular preguntas para consultas SQL.

Historial de conversación reciente:
{history_text}

Pregunta actual del usuario: {question}

Tu tarea: Reformula la pregunta actual incluyendo el contexto del historial para que sea autocontenida.
Si la pregunta hace referencia a algo anterior (como "ahora de res", "el anterior", "ese producto", "la categoría anterior"), incluye explícitamente a qué se refiere.

Ejemplos:
- Historial: "Ventas de pollo" → Pregunta: "ahora de res" → Reformulada: "Ventas de res"
- Historial: "Productos más vendidos en enero" → Pregunta: "¿y en febrero?" → Reformulada: "Productos más vendidos en febrero"
- Historial: "Ganancia de productos lácteos" → Pregunta: "¿cuál es el total?" → Reformulada: "¿Cuál es la ganancia total de productos lácteos?"

Solo devuelve la pregunta reformulada, sin explicaciones."""

            # Usar el LLM directamente para reformular
            from langchain_core.messages import HumanMessage, SystemMessage

            messages = [
                SystemMessage(
                    content="Eres un asistente que reformula preguntas SQL con contexto. Devuelve SOLO la pregunta reformulada."
                ),
                HumanMessage(content=reformulate_prompt),
            ]

            reformulated = temp_chat.llm.invoke(messages)
            reformulated_text = (
                reformulated.content
                if hasattr(reformulated, "content")
                else str(reformulated)
            )

            # Ensure it's a string before using strip()
            if not isinstance(reformulated_text, str):
                reformulated_text = str(reformulated_text) if reformulated_text else ""

            print(f"🔹 Pregunta original: {question}")
            print(f"🔹 Pregunta reformulada: {reformulated_text}")

            # Usar la pregunta reformulada si es diferente
            if reformulated_text.strip() and reformulated_text.strip() != question:
                full_question = reformulated_text.strip()

        except Exception as e:
            print(f"⚠️ No se pudo reformular la pregunta: {e}")
            # Continuar con la pregunta original si falla la reformulación
            full_question = question

    sql_module.USE_RAG = st.session_state.use_rag
    sql_module.PROMPT_MODE = st.session_state.prompt_mode
    sql_module.MODEL_NAME = selected_profile["model_name"]

    if st.session_state.is_groq_model:
        sql_module.USE_GROQ = True
        sql_module.GROQ_MODEL = selected_profile["model_name"]
    else:
        sql_module.USE_GROQ = False

    if st.session_state.is_cloud_model:
        sql_module.USE_CLOUD = True
    else:
        sql_module.USE_CLOUD = False

    result = process_question_structured(full_question, cursor, all_tables)

    # Agregar al historial de conversación SQL
    if hasattr(st.session_state, "sql_conversation_history"):
        st.session_state.sql_conversation_history.append(
            {
                "role": "user",
                "content": question,
                "reformulated": full_question if full_question != question else None,
            }
        )
        if result.get("success"):
            st.session_state.sql_conversation_history.append(
                {
                    "role": "assistant",
                    "content": f"SQL: {result.get('sql', '')}\nResultados: {result.get('row_count', 0)} filas",
                }
            )
        # Mantener solo las últimas 5 interacciones (10 mensajes)
        if len(st.session_state.sql_conversation_history) > 10:
            st.session_state.sql_conversation_history = (
                st.session_state.sql_conversation_history[-10:]
            )

    return result


for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        if msg.get("chat_response"):
            st.markdown(msg["chat_response"])
        else:
            st.markdown(msg["content"])

        if msg.get("sql"):
            with st.expander("📝 **SQL Generado**", expanded=True):
                col1, col2 = st.columns([6, 1])
                with col1:
                    st.code(msg["sql"], language="sql")
                with col2:
                    if st.button("📋", key=f"copy_{msg.get('id', 0)}"):
                        st.toast("¡Copiado!")

        if msg.get("df") is not None and not msg["df"].empty:
            st.subheader("📊 Resultados")
            st.dataframe(
                msg["df"],
                use_container_width=True,
                hide_index=False,
            )
            st.caption(f"✅ {msg.get('row_count', 0)} fila(s) devuelta(s)")

            if msg.get("cached"):
                st.caption("⚡ *Del cache*")

        if msg.get("rag_examples"):
            with st.expander(
                f"📚 **Contexto RAG** ({len(msg['rag_examples'])} ejemplos)"
            ):
                for i, ex in enumerate(msg["rag_examples"], 1):
                    st.markdown(f"**{i}. Pregunta:** {ex.get('question', 'N/A')}")
                    st.code(ex.get("sql", ""), language="sql")
                    if ex.get("reasoning"):
                        st.markdown(f"   *{ex.get('reasoning')}*")
                    st.divider()

        if msg.get("error"):
            st.error(f"❌ Error: {msg['error']}")


if prompt := st.chat_input(
    "Escribe tu pregunta..."
    if st.session_state.chat_mode == "Chat Libre"
    else "Ej: ¿Ventas de pollo? (luego puedes preguntar 'ahora de res')"
):
    st.session_state.messages.append(
        {"role": "user", "content": prompt, "id": len(st.session_state.messages)}
    )

    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        if st.session_state.chat_mode == "Chat Libre":
            if not LANGCHAIN_AVAILABLE:
                st.error("⚠️ LangChain no está instalado")
            elif not st.session_state.langchain_chat:
                st.error("⚠️ Chat no inicializado. Verificá GOOGLE_API_KEY en .env")
            else:
                with st.spinner("💬 Pensando..."):
                    try:
                        print("🔹 Chat Libre: Enviando consulta a LangChain...")
                        print(
                            f"🔹 LangChain chat object type: {type(st.session_state.langchain_chat)}"
                        )
                        response = st.session_state.langchain_chat.chat(prompt)
                        print(
                            f"✅ Chat Libre: Respuesta recibida ({len(response)} caracteres)"
                        )
                        print(f"🔹 Response type: {type(response)}")

                        msg_data = {
                            "role": "assistant",
                            "content": prompt,
                            "chat_response": response,
                            "id": len(st.session_state.messages),
                        }
                        st.session_state.messages.append(msg_data)
                        st.markdown(response)

                    except Exception as e:
                        import traceback

                        print(f"❌ Error en Chat Libre: {e}")
                        print(traceback.format_exc())
                        st.error(f"❌ Error: {e}")
                        with st.expander("🔍 Detalles del error"):
                            st.code(traceback.format_exc())
        else:
            with st.spinner("🤔 Pensando..."):
                result = handle_question(prompt)

            msg_data = {
                "role": "assistant",
                "content": prompt,
                "id": len(st.session_state.messages),
                "sql": result.get("sql"),
                "df": result.get("df"),
                "row_count": result.get("row_count", 0),
                "cached": result.get("cached", False),
                "rag_examples": result.get("rag_examples", []),
                "error": result.get("error"),
            }
            st.session_state.messages.append(msg_data)

            if result.get("success"):
                with st.expander("📝 **SQL Generado**", expanded=True):
                    col1, col2 = st.columns([6, 1])
                    with col1:
                        st.code(result.get("sql", ""), language="sql")
                    with col2:
                        if st.button("📋", key=f"copy_{msg_data['id']}"):
                            st.toast("¡Copiado!")

                if result.get("df") is not None and not result["df"].empty:
                    st.subheader("📊 Resultados")
                    st.dataframe(
                        result["df"],
                        use_container_width=True,
                        hide_index=False,
                    )
                    st.caption(f"✅ {result.get('row_count', 0)} fila(s) devuelta(s)")

                    if result.get("cached"):
                        st.caption("⚡ *Del cache*")

                if result.get("rag_examples"):
                    with st.expander(
                        f"📚 **Contexto RAG** ({len(result['rag_examples'])} ejemplos)"
                    ):
                        for i, ex in enumerate(result["rag_examples"], 1):
                            st.markdown(
                                f"**{i}. Pregunta:** {ex.get('question', 'N/A')}"
                            )
                            st.code(ex.get("sql", ""), language="sql")
                            if ex.get("reasoning"):
                                st.markdown(f"   *{ex.get('reasoning')}*")
                            st.divider()
            else:
                st.error(f"❌ Error: {result.get('error', 'Error desconocido')}")

    st.rerun()
