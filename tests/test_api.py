#!/usr/bin/env python3
"""
Test script para la API FastAPI de SQL Query Assistant.

Prueba los endpoints principales:
- GET /api/tables - Lista todas las tablas
- POST /api/sql/generate - Genera SQL desde pregunta natural
- POST /api/sql/validate - Valida sintaxis y schema de SQL
- POST /api/sql/execute - Ejecuta SQL validado
"""

import requests
import json
import sys

BASE_URL = "http://localhost:8000"


def test_health():
    print("\n" + "="*70)
    print("🏥 Testing /health")
    print("="*70)
    
    response = requests.get(f"{BASE_URL}/health")
    print(f"Status: {response.status_code}")
    print(f"Response: {response.json()}")
    return response.status_code == 200


def test_list_tables():
    print("\n" + "="*70)
    print("📊 Testing GET /api/tables")
    print("="*70)
    
    response = requests.get(f"{BASE_URL}/api/tables")
    print(f"Status: {response.status_code}")
    
    if response.status_code == 200:
        data = response.json()
        print(f"Tablas encontradas: {len(data['tables'])}")
        for table in data['tables']:
            print(f"  - {table['name']}: {len(table['columns'])} columnas")
        return True
    else:
        print(f"Error: {response.text}")
        return False


def test_get_table_info():
    print("\n" + "="*70)
    print("📊 Testing GET /api/tables/ventas")
    print("="*70)
    
    response = requests.get(f"{BASE_URL}/api/tables/ventas")
    print(f"Status: {response.status_code}")
    
    if response.status_code == 200:
        data = response.json()
        print(f"Tabla: {data['name']}")
        print(f"Columnas: {len(data['columns'])}")
        for col in data['columns'][:5]:
            print(f"  - {col['name']}: {col['type']}")
        return True
    else:
        print(f"Error: {response.text}")
        return False


def test_generate_sql():
    print("\n" + "="*70)
    print("🤖 Testing POST /api/sql/generate")
    print("="*70)
    
    payload = {
        "question": "¿Cuántas ventas hubo en enero 2024?",
        "model": "deepseek-coder-1.7b-instruct",
        "use_rag": True,
        "prompt_mode": "minimal"
    }
    
    response = requests.post(
        f"{BASE_URL}/api/sql/generate",
        json=payload,
        timeout=120
    )
    
    print(f"Status: {response.status_code}")
    
    if response.status_code == 200:
        data = response.json()
        print(f"Pregunta: {data['question']}")
        print(f"SQL generado: {data['raw_sql'][:100]}...")
        print(f"Válido: {data['valid']}")
        print(f"Modelo: {data['model_used']}")
        print(f"Tiempo: {data['execution_time']:.2f}s")
        return True
    else:
        print(f"Error: {response.text}")
        return False


def test_validate_sql():
    print("\n" + "="*70)
    print("✅ Testing POST /api/sql/validate")
    print("="*70)
    
    payload = {
        "sql": "SELECT * FROM ventas WHERE id > 0"
    }
    
    response = requests.post(
        f"{BASE_URL}/api/sql/validate",
        json=payload
    )
    
    print(f"Status: {response.status_code}")
    
    if response.status_code == 200:
        data = response.json()
        print(f"SQL: {data['sql']}")
        print(f"Válido: {data['valid']}")
        print(f"Sintaxis: {data['syntax_valid']}")
        print(f"Schema: {data['schema_valid']}")
        print(f"Tablas: {data['tables_used']}")
        return True
    else:
        print(f"Error: {response.text}")
        return False


def test_execute_sql():
    print("\n" + "="*70)
    print("⚡ Testing POST /api/sql/execute")
    print("="*70)
    
    payload = {
        "sql": "SELECT id, fecha, total FROM ventas LIMIT 5",
        "validate_first": True
    }
    
    response = requests.post(
        f"{BASE_URL}/api/sql/execute",
        json=payload
    )
    
    print(f"Status: {response.status_code}")
    
    if response.status_code == 200:
        data = response.json()
        print(f"Success: {data['success']}")
        print(f"Columnas: {data['columns']}")
        print(f"Filas: {data['row_count']}")
        print(f"Tiempo: {data['execution_time']:.3f}s")
        
        if data['rows']:
            print("\nPrimeras filas:")
            for row in data['rows'][:3]:
                print(f"  {row}")
        return True
    else:
        print(f"Error: {response.text}")
        return False


def test_invalid_sql():
    print("\n" + "="*70)
    print("❌ Testing SQL inválido (DELETE)")
    print("="*70)
    
    payload = {
        "sql": "DELETE FROM ventas",
        "validate_first": True
    }
    
    response = requests.post(
        f"{BASE_URL}/api/sql/execute",
        json=payload
    )
    
    print(f"Status: {response.status_code}")
    
    if response.status_code == 422:
        data = response.json()
        print(f"Error esperado: {data['detail']}")
        return True
    else:
        print(f"Response inesperada: {response.text}")
        return False


def run_all_tests():
    print("\n" + "="*70)
    print("🧪 SUITE DE TESTS PARA SQL API")
    print("="*70)
    
    tests = [
        ("Health Check", test_health),
        ("List Tables", test_list_tables),
        ("Get Table Info", test_get_table_info),
        ("Generate SQL", test_generate_sql),
        ("Validate SQL", test_validate_sql),
        ("Execute SQL", test_execute_sql),
        ("Invalid SQL", test_invalid_sql)
    ]
    
    results = []
    for name, test_func in tests:
        try:
            result = test_func()
            results.append((name, result))
        except Exception as e:
            print(f"\n❌ {name} falló con excepción: {e}")
            results.append((name, False))
    
    print("\n" + "="*70)
    print("📊 RESUMEN DE TESTS")
    print("="*70)
    
    passed = sum(1 for _, r in results if r)
    total = len(results)
    
    for name, result in results:
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{status}: {name}")
    
    print(f"\nTotal: {passed}/{total} tests pasados")
    
    return passed == total


if __name__ == "__main__":
    try:
        success = run_all_tests()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Error general: {e}")
        sys.exit(1)
