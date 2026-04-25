#!/usr/bin/env python3
"""Test script para verificar la memoria conversacional en modo SQL."""
# type: ignore

import sqlite3
import sys
import os

# Agregar app al path para imports
_app_path = os.path.join(os.path.dirname(__file__), '..', 'app')
if _app_path not in sys.path:
    sys.path.insert(0, _app_path)

def test_sql_memory():
    """Prueba el flujo de conversación con memoria."""
    from sql_test import DB_PATH, process_question_structured
    
    print("=" * 70)
    print("TEST: Memoria conversacional en modo SQL")
    print("=" * 70)
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Obtener tablas
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    all_tables = [r[0] for r in cursor.fetchall()]
    
    # Simular historial de conversación
    conversation_history = []
    
    # Test 1: Primera pregunta
    print("\n📍 TEST 1: Primera pregunta")
    print("-" * 70)
    question1 = "¿Ventas totales de pollo?"
    print(f"Pregunta: {question1}")
    
    result1 = process_question_structured(question1, cursor, all_tables)
    
    if result1.get("success"):
        print(f"✅ SQL generado: {result1.get('sql', '')[:100]}...")
        print(f"✅ Filas: {result1.get('row_count', 0)}")
        
        # Guardar en historial
        conversation_history.append({
            "role": "user",
            "content": question1
        })
        conversation_history.append({
            "role": "assistant",
            "content": f"SQL: {result1.get('sql', '')}\nResultados: {result1.get('row_count', 0)} filas"
        })
    else:
        print(f"❌ Error: {result1.get('error')}")
    
    # Test 2: Pregunta con referencia
    print("\n📍 TEST 2: Pregunta con referencia ('ahora de res')")
    print("-" * 70)
    question2 = "ahora de res"
    print(f"Pregunta: {question2}")
    print(f"Historial disponible: {len(conversation_history)} mensajes")
    
    # Simular reformulación
    if conversation_history:
        print("\n🔹 Reformulando con contexto...")
        history_text = ""
        for msg in conversation_history[-6:]:
            if msg["role"] == "user":
                history_text += f"Usuario: {msg['content']}\n"
            elif msg["role"] == "assistant":
                history_text += f"Asistente: {msg['content']}\n"
        
        print(f"Historial:\n{history_text}")
        
        # Usar LangChain para reformular
        try:
            from chat_langchain import LangChainChat
            from langchain_core.messages import HumanMessage, SystemMessage
            
            temp_chat = LangChainChat(model="qwen3-coder-next:cloud", memory_k=2)
            
            reformulate_prompt = f"""Eres un asistente que ayuda a reformular preguntas para consultas SQL.

Historial de conversación reciente:
{history_text}

Pregunta actual del usuario: {question2}

Tu tarea: Reformula la pregunta actual incluyendo el contexto del historial para que sea autocontenida.
Si la pregunta hace referencia a algo anterior (como "ahora de res", "el anterior", "ese producto"), incluye explícitamente a qué se refiere.

Ejemplos:
- Historial: "Ventas de pollo" → Pregunta: "ahora de res" → Reformulada: "Ventas de res"
- Historial: "Productos más vendidos en enero" → Pregunta: "¿y en febrero?" → Reformulada: "Productos más vendidos en febrero"

Solo devuelve la pregunta reformulada, sin explicaciones."""

            messages = [
                SystemMessage(content="Eres un asistente que reformula preguntas SQL con contexto. Devuelve SOLO la pregunta reformulada."),
                HumanMessage(content=reformulate_prompt)
            ]
            
            reformulated = temp_chat.llm.invoke(messages)
            reformulated_content = reformulated.content if hasattr(reformulated, 'content') else str(reformulated)
            reformulated_text = str(reformulated_content).strip()

            print(f"\n✅ Pregunta reformulada: {reformulated_text}")

            # Procesar pregunta reformulada
            result2 = process_question_structured(reformulated_text, cursor, all_tables)
            
            if result2.get("success"):
                print(f"✅ SQL generado: {result2.get('sql', '')[:100]}...")
                print(f"✅ Filas: {result2.get('row_count', 0)}")
            else:
                print(f"❌ Error: {result2.get('error')}")
                
        except Exception as e:
            print(f"❌ Error al reformular: {e}")
            import traceback
            traceback.print_exc()
    
    conn.close()
    
    print("\n" + "=" * 70)
    print("TEST COMPLETADO")
    print("=" * 70)

if __name__ == "__main__":
    test_sql_memory()
