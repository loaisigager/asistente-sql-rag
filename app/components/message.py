"""Componentes de renderizado de mensajes."""

import streamlit as st


def render_message(msg: dict) -> None:
    """Renderiza un mensaje del chat con SQL, DataFrame y RAG.

    Args:
        msg: Diccionario con keys: role, content, sql, df, rag_examples, error, etc.
    """
    if msg.get("chat_response"):
        st.markdown(msg["chat_response"])
    else:
        st.markdown(msg["content"])

    if msg.get("warning"):
        st.warning(f"⚠️ {msg['warning']}")

    if msg.get("sql"):
        with st.expander("📝 **SQL Generado**", expanded=True):
            col1, col2 = st.columns([6, 1])
            with col1:
                st.code(msg["sql"], language="sql")
            with col2:
                _render_copy_button(msg["sql"], key=f"copy_{msg.get('id', 0)}")

    if msg.get("df") is not None and not msg["df"].empty:
        st.subheader("📊 Resultados")
        st.dataframe(msg["df"], use_container_width=True, hide_index=False)
        st.caption(f"✅ {msg.get('row_count', 0)} fila(s) devuelta(s)")

        if msg.get("cached"):
            st.caption("⚡ *Del cache*")

    if msg.get("rag_examples"):
        render_rag_examples(msg["rag_examples"])

    if msg.get("error"):
        st.error(f"❌ Error: {msg['error']}")


def render_rag_examples(examples: list) -> None:
    """Renderiza ejemplos del contexto RAG."""
    with st.expander(f"📚 **Contexto RAG** ({len(examples)} ejemplos)"):
        for i, ex in enumerate(examples, 1):
            st.markdown(f"**{i}. Pregunta:** {ex.get('question', 'N/A')}")
            st.code(ex.get("sql", ""), language="sql")
            if ex.get("reasoning"):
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
        height=40,
    )
