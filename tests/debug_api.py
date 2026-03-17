#!/usr/bin/env python3
"""Debug script para testear API directamente"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services.sql_validator import db_manager
from app.api.routes import router
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

print("="*70)
print("Testing /api/tables")
print("="*70)

try:
    response = client.get("/api/tables")
    print(f"Status: {response.status_code}")
    print(f"Response: {response.text[:500]}")
    
    if response.status_code == 200:
        data = response.json()
        print(f"\n✅ Success! Tables: {len(data.get('tables', []))}")
    else:
        print(f"\n❌ Error: {response.text}")
        
except Exception as e:
    print(f"\n❌ Exception: {e}")
    import traceback
    traceback.print_exc()

print("\n" + "="*70)
print("Testing /health")
print("="*70)

try:
    response = client.get("/health")
    print(f"Status: {response.status_code}")
    print(f"Response: {response.json()}")
except Exception as e:
    print(f"❌ Exception: {e}")
