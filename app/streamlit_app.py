import os
import uuid
from typing import TypedDict, cast

import pandas as pd
import requests
import streamlit as st
from dotenv import load_dotenv

from components.message import render_message
from config import DEFAULTS, PAGE_CONFIG
from services.database import get_all_tables, get_connection
from services.reformulator import reformulate_with_context
from sql_test import (
    MODEL_PROFILES,
    load_groq_api_key,
    process_question_structured,
    save_groq_api_key,
)


class ChatModelConfig(TypedDict):
    name: str
    model: str
    requires_api_key: bool


project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(project_root, ".env"))

try:
    from chat_langchain import LangChainChat

    LANGCHAIN_AVAILABLE = True
except ImportError:
    LANGCHAIN_AVAILABLE = False
    LangChainChat = None


# Configuración FastAPI
FASTAPI_URL = os.environ.get("FASTAPI_URL", "http://localhost:8000")
USE_FASTAPI = os.environ.get("USE_FASTAPI", "true").lower() == "true"


def call_fastapi_query(question: str, config: dict) -> dict | None:
    """Llama al endpoint /api/sql/query de FastAPI.

    Returns:
        Dict con la respuesta o None si falla la conexión.
    """
    if not USE_FASTAPI:
        return None

    try:
        payload = {
            "question": question,
            "model": config.get("model_name", "deepseek-coder-1.7b-instruct"),
            "use_rag": config.get("use_rag", True),
            "prompt_mode": config.get("prompt_mode", "minimal"),
            "use_groq": config.get("use_groq", False),
            "use_cloud": config.get("use_cloud", False),
            "groq_model": config.get("groq_model", "llama-3.3-70b-versatile"),
            "sql_context": config.get("sql_context"),
            "validate_before_execute": True,
        }

        response = requests.post(
            f"{FASTAPI_URL}/api/sql/query", json=payload, timeout=300
        )

        if response.status_code == 200:
            return response.json()
        else:
            print(f"⚠️ FastAPI error: {response.status_code} - {response.text}")
            return None

    except requests.exceptions.ConnectionError:
        print("⚠️ FastAPI no disponible, usando fallback local")
        return None
    except Exception as e:
        print(f"⚠️ Error conectando a FastAPI: {e}")
        return None


def call_fastapi_reformulate(
    question: str, history: list, model: str = "qwen3-coder-next:cloud"
) -> str | None:
    """Llama al endpoint /api/sql/reformulate de FastAPI.

    Returns:
        Pregunta reformulada o None si falla.
    """
    if not USE_FASTAPI:
        return None

    try:
        payload = {"question": question, "history": history, "model": model}

        response = requests.post(
            f"{FASTAPI_URL}/api/sql/reformulate", json=payload, timeout=60
        )

        if response.status_code == 200:
            return response.json().get("reformulated_question")
        else:
            return None

    except Exception:
        return None


st.set_page_config(**PAGE_CONFIG)

for key, default in DEFAULTS.items():
    if key not in st.session_state:
        st.session_state[key] = default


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
        chat_models: dict[str, ChatModelConfig] = {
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

        model_keys = list(chat_models.keys())
        current_chat_model_key = cast(str, st.session_state.chat_model_key)
        if current_chat_model_key not in chat_models:
            current_chat_model_key = "qwen-cloud"
            st.session_state.chat_model_key = current_chat_model_key

        st.session_state.chat_model_key = st.selectbox(
            "Modelo para Chat Libre",
            options=model_keys,
            index=model_keys.index(current_chat_model_key),
            format_func=lambda x: chat_models[x]["name"],
        )

        selected_chat_model = chat_models[cast(str, st.session_state.chat_model_key)]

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
                    if LangChainChat is None:
                        raise ImportError("LangChainChat no está disponible")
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
    with get_connection() as conn:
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

    # Detectar si hubo reformulación para decidir el contexto de SQL generation
    was_reformed = False
    reformulated_question = question

    if st.session_state.sql_conversation_history:
        # Intentar FastAPI primero para reformulación
        reformulated_via_api = call_fastapi_reformulate(
            question,
            st.session_state.sql_conversation_history,
            "qwen3-coder-next:cloud",
        )

        if reformulated_via_api:
            reformulated_question = reformulated_via_api
            was_reformed = reformulated_question.strip() != question.strip()
            if was_reformed:
                print(
                    f"🔹 Pregunta reformulada (FastAPI): '{question}' → '{reformulated_question}'"
                )
        else:
            # Fallback: usar reformulator local
            try:
                reformulated_question = reformulate_with_context(
                    question,
                    st.session_state.sql_conversation_history,
                    "qwen3-coder-next:cloud",
                )
                was_reformed = reformulated_question.strip() != question.strip()
                if was_reformed:
                    print(
                        f"🔹 Pregunta reformulada: '{question}' → '{reformulated_question}'"
                    )
            except Exception as e:
                print(f"⚠️ Error en reformulación: {e}")
                reformulated_question = question
                was_reformed = False
    else:
        reformulated_question = question

    # Preparar contexto para SQL generation
    sql_context = None
    if was_reformed and len(st.session_state.sql_conversation_history) >= 2:
        # Usar el último par QA como contexto para seguir el hilo conversacional
        last_user_msg = None
        last_assistant_msg = None

        # Buscar el último intercambio (user -> assistant)
        for i in range(len(st.session_state.sql_conversation_history) - 1, -1, -1):
            msg = st.session_state.sql_conversation_history[i]
            if msg["role"] == "assistant" and last_user_msg is not None:
                last_assistant_msg = msg
                break
            elif msg["role"] == "user":
                last_user_msg = msg

        if last_user_msg and last_assistant_msg:
            sql_context = {
                "previous_question": last_user_msg["content"],
                "previous_answer": last_assistant_msg.get("content", ""),
                "current_question": reformulated_question,
                "is_follow_up": True,
            }
            print("🔹 Usando contexto conversacional para SQL generation")
            print(f"   Pregunta previa: {last_user_msg['content'][:50]}...")
            print(f"   Pregunta actual: {reformulated_question[:50]}...")

    config = {
        "use_rag": st.session_state.use_rag,
        "prompt_mode": st.session_state.prompt_mode,
        "model_name": selected_profile["model_name"],
        "use_groq": st.session_state.is_groq_model,
        "use_cloud": st.session_state.is_cloud_model,
        "sql_context": sql_context,
        "groq_model": selected_profile.get("groq_model", "llama-3.3-70b-versatile"),
        "was_reformed": was_reformed,
    }

    # Intentar usar FastAPI primero
    fastapi_result = call_fastapi_query(reformulated_question, config)

    if fastapi_result:
        # Convertir respuesta de FastAPI al formato esperado por Streamlit
        result = {
            "success": fastapi_result.get("success", False),
            "question": fastapi_result.get("question", question),
            "sql": fastapi_result.get("sql"),
            "df": (
                pd.DataFrame(fastapi_result.get("rows", []))
                if fastapi_result.get("rows")
                else None
            ),
            "tables": fastapi_result.get("tables", []),
            "params": fastapi_result.get("params", {}),
            "rag_examples": fastapi_result.get("rag_examples", []),
            "error": fastapi_result.get("error"),
            "row_count": fastapi_result.get("row_count", 0),
            "cached": fastapi_result.get("cached", False),
            "execution_time": fastapi_result.get("execution_time"),
        }
        print(f"✅ FastAPI query exitosa: {result.get('row_count')} filas")
    else:
        # Fallback: usar process_question_structured directamente
        print("🔄 Usando fallback local (sql_test.py)")
        with get_connection() as conn:
            cursor = conn.cursor()
            result = process_question_structured(
                reformulated_question, cursor, all_tables, config=config
            )

    if hasattr(st.session_state, "sql_conversation_history"):
        st.session_state.sql_conversation_history.append(
            {
                "role": "user",
                "content": question,
                "reformulated": (
                    reformulated_question if reformulated_question != question else None
                ),
            }
        )
        if result.get("success"):
            st.session_state.sql_conversation_history.append(
                {
                    "role": "assistant",
                    "content": f"SQL: {result.get('sql', '')}\nResultados: {result.get('row_count', 0)} filas",
                }
            )
        if len(st.session_state.sql_conversation_history) > 10:
            st.session_state.sql_conversation_history = (
                st.session_state.sql_conversation_history[-10:]
            )

    return result


for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        render_message(msg)


if prompt := st.chat_input(
    "Escribe tu pregunta..."
    if st.session_state.chat_mode == "Chat Libre"
    else "Ej: ¿Ventas de pollo? (luego puedes preguntar 'ahora de res')"
):
    st.session_state.messages.append(
        {"role": "user", "content": prompt, "id": str(uuid.uuid4())}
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
                            "id": str(uuid.uuid4()),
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
                "id": str(uuid.uuid4()),
                "sql": result.get("sql"),
                "df": result.get("df"),
                "row_count": result.get("row_count", 0),
                "cached": result.get("cached", False),
                "rag_examples": result.get("rag_examples", []),
                "error": result.get("error"),
            }
            st.session_state.messages.append(msg_data)

            render_message(msg_data)

    st.rerun()
