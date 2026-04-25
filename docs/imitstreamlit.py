import streamlit as st
import requests

# === Configuración de página ===
st.set_page_config(
    page_title="LLM Chat",
    page_icon="🦙",
    layout="centered",
    initial_sidebar_state="collapsed",
)

# === CSS imitando llama.cpp dark UI ===
st.markdown(
    """
<style>
    /* Fondo general */
    .stApp {
        background-color: #1a1a2e;
        color: #e0e0e0;
    }

    /* Header */
    header[data-testid="stHeader"] {
        background-color: #16213e;
        border-bottom: 1px solid #0f3460;
    }

    /* Sidebar */
    [data-testid="stSidebar"] {
        background-color: #16213e;
        border-right: 1px solid #0f3460;
    }

    /* Input de texto */
    .stChatInput > div {
        background-color: #16213e !important;
        border: 1px solid #0f3460 !important;
        border-radius: 8px;
    }

    .stChatInput textarea {
        color: #e0e0e0 !important;
    }

    /* Mensajes del usuario */
    [data-testid="stChatMessage"]:nth-child(odd) {
        background-color: #16213e;
        border: 1px solid #0f3460;
        border-radius: 10px;
        padding: 10px;
        margin: 5px 0;
    }

    /* Mensajes del asistente */
    [data-testid="stChatMessage"]:nth-child(even) {
        background-color: #1a1a2e;
        border: 1px solid #1a1a3e;
        border-radius: 10px;
        padding: 10px;
        margin: 5px 0;
    }

    /* Texto general */
    .stMarkdown, p, span, label {
        color: #e0e0e0 !important;
    }

    /* Selectbox */
    .stSelectbox > div > div {
        background-color: #16213e !important;
        color: #e0e0e0 !important;
        border: 1px solid #0f3460 !important;
    }

    /* Slider */
    .stSlider > div > div {
        color: #e0e0e0 !important;
    }

    /* Botones */
    .stButton > button {
        background-color: #0f3460;
        color: #e0e0e0;
        border: 1px solid #533483;
        border-radius: 6px;
    }

    .stButton > button:hover {
        background-color: #533483;
        border: 1px solid #e94560;
    }

    /* Título */
    h1, h2, h3 {
        color: #e94560 !important;
    }

    /* Scrollbar */
    ::-webkit-scrollbar {
        width: 8px;
    }

    ::-webkit-scrollbar-track {
        background: #1a1a2e;
    }

    ::-webkit-scrollbar-thumb {
        background: #0f3460;
        border-radius: 4px;
    }

    /* Código */
    code {
        background-color: #0d1117 !important;
        color: #58a6ff !important;
        border-radius: 4px;
        padding: 2px 6px;
    }

    pre {
        background-color: #0d1117 !important;
        border: 1px solid #0f3460 !important;
        border-radius: 8px;
    }

    /* Quitar footer de Streamlit */
    footer {visibility: hidden;}

    /* Barra superior personalizada */
    .top-bar {
        background-color: #16213e;
        padding: 10px 20px;
        border-bottom: 1px solid #0f3460;
        border-radius: 0 0 10px 10px;
        margin-bottom: 20px;
        display: flex;
        justify-content: space-between;
        align-items: center;
    }

    .model-badge {
        background-color: #0f3460;
        color: #e94560;
        padding: 4px 12px;
        border-radius: 12px;
        font-size: 0.8em;
        font-weight: bold;
    }
</style>
""",
    unsafe_allow_html=True,
)


# === Funciones para conectar a backends ===


def query_llamacpp(prompt, history, params):
    """Consulta llama.cpp local"""
    messages = [{"role": m["role"], "content": m["content"]} for m in history]
    messages.append({"role": "user", "content": prompt})

    try:
        response = requests.post(
            "http://localhost:8080/v1/chat/completions",
            json={
                "messages": messages,
                "temperature": params["temperature"],
                "max_tokens": params["max_tokens"],
                "stream": False,
            },
            timeout=120,
        )
        data = response.json()
        return data["choices"][0]["message"]["content"]
    except requests.exceptions.ConnectionError:
        return "❌ No se pudo conectar a llama.cpp. ¿Ejecutaste `run-server`?"
    except Exception as e:
        return f"❌ Error: {str(e)}"


def query_groq(prompt, history, params, api_key):
    """Consulta Groq API"""
    messages = [{"role": m["role"], "content": m["content"]} for m in history]
    messages.append({"role": "user", "content": prompt})

    try:
        response = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": params["model"],
                "messages": messages,
                "temperature": params["temperature"],
                "max_tokens": params["max_tokens"],
            },
            timeout=30,
        )
        data = response.json()
        return data["choices"][0]["message"]["content"]
    except Exception as e:
        return f"❌ Error: {str(e)}"


# === Sidebar ===
with st.sidebar:
    st.markdown("## ⚙️ Configuración")

    backend = st.selectbox("Backend", ["llama.cpp (local)", "Groq (nube)"])

    if backend == "Groq (nube)":
        groq_key = st.text_input("API Key de Groq", type="password")
        model = st.selectbox(
            "Modelo",
            [
                "llama-3.3-70b-versatile",
                "llama-3.1-8b-instant",
                "mixtral-8x7b-32768",
                "gemma2-9b-it",
            ],
        )
    else:
        model = "local"

    temperature = st.slider("Temperatura", 0.0, 2.0, 0.7, 0.1)
    max_tokens = st.slider("Max tokens", 64, 2048, 512, 64)

    st.markdown("---")

    if st.button("🗑️ Limpiar chat"):
        st.session_state.messages = []
        st.rerun()

    st.markdown("---")
    if backend == "llama.cpp (local)":
        st.markdown("🟢 Conecta a `localhost:8080`")
    else:
        st.markdown("☁️ Conecta a API de Groq")


# === Header ===
col1, col2 = st.columns([3, 1])
with col1:
    st.markdown("# 🦙 LLM Chat")
with col2:
    badge = "LOCAL" if backend == "llama.cpp (local)" else "GROQ"
    st.markdown(
        f'<div style="text-align:right; margin-top:15px;">'
        f'<span class="model-badge">{badge}</span></div>',
        unsafe_allow_html=True,
    )

# === Historial de mensajes ===
if "messages" not in st.session_state:
    st.session_state.messages = []

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# === Input del chat ===
if prompt := st.chat_input("Escribe tu mensaje..."):
    # Mostrar mensaje del usuario
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # Obtener respuesta
    with st.chat_message("assistant"):
        with st.spinner("Pensando..."):
            params = {
                "temperature": temperature,
                "max_tokens": max_tokens,
                "model": model if backend == "Groq (nube)" else None,
            }

            if backend == "llama.cpp (local)":
                response = query_llamacpp(
                    prompt, st.session_state.messages[:-1], params
                )
            else:
                if not groq_key:
                    response = "❌ Ingresa tu API Key de Groq en la barra lateral."
                else:
                    response = query_groq(
                        prompt, st.session_state.messages[:-1], params, groq_key
                    )

            st.markdown(response)

    st.session_state.messages.append({"role": "assistant", "content": response})
