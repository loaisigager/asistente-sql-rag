# SQL Query Assistant - FastAPI Implementation

## 🚀 Nueva Implementación con FastAPI + SQLAlchemy

Esta implementación añade una capa de API REST al proyecto existente usando FastAPI y SQLAlchemy para validación de SQL.

---

## 📁 Nueva Estructura

```
app/
├── api/                    # FastAPI endpoints
│   ├── __init__.py
│   └── routes.py          # Endpoints REST
├── models/                # SQLAlchemy ORM
│   ├── __init__.py
│   ├── base.py           # Base declarativa
│   └── tables.py         # Modelos de tablas
├── schemas/              # Pydantic schemas
│   ├── __init__.py
│   └── validation.py     # Request/Response models
├── services/             # Lógica de negocio
│   ├── __init__.py
│   ├── sql_validator.py  # Validación SQL con SQLAlchemy
│   └── sql_generator.py  # Integración con LLM existente
├── main.py              # App FastAPI principal
├── config.py            # Configuración
├── sql_test.py          # CLI existente (sin cambios)
└── streamlit_app.py     # UI existente (sin cambios)
```

---

## 🔧 Instalación

### Dependencias añadidas:
```bash
pip install fastapi uvicorn[standard] sqlalchemy pydantic python-multipart
```

O actualizar `requirements.txt`:
```bash
pip install -r requirements.txt
```

---

## 🎯 Endpoints Disponibles

### **POST /api/sql/generate**
Genera SQL desde lenguaje natural usando el LLM existente.

```bash
curl -X POST http://localhost:8000/api/sql/generate \
  -H "Content-Type: application/json" \
  -d '{
    "question": "¿Cuántas ventas hubo en enero 2024?",
    "model": "deepseek-coder-1.7b-instruct",
    "use_rag": true,
    "prompt_mode": "minimal"
  }'
```

**Response:**
```json
{
  "question": "¿Cuántas ventas hubo en enero 2024?",
  "raw_sql": "SELECT COUNT(*) FROM ventas WHERE strftime('%Y', fecha) = '2024'...",
  "valid": true,
  "errors": null,
  "suggested_fix": null,
  "execution_time": 2.34,
  "model_used": "deepseek-coder-1.7b-instruct"
}
```

---

### **POST /api/sql/validate**
Valida sintaxis y schema de un SQL.

```bash
curl -X POST http://localhost:8000/api/sql/validate \
  -H "Content-Type: application/json" \
  -d '{"sql": "SELECT * FROM ventas WHERE id > 0"}'
```

**Response:**
```json
{
  "sql": "SELECT * FROM ventas WHERE id > 0",
  "valid": true,
  "syntax_valid": true,
  "schema_valid": true,
  "errors": null,
  "warnings": null,
  "tables_used": ["ventas"],
  "columns_checked": {"ventas": ["id", "fecha", "total"]}
}
```

---

### **POST /api/sql/execute**
Ejecuta SQL validado en la base de datos.

```bash
curl -X POST http://localhost:8000/api/sql/execute \
  -H "Content-Type: application/json" \
  -d '{
    "sql": "SELECT id, fecha, total FROM ventas LIMIT 5",
    "validate_first": true
  }'
```

**Response:**
```json
{
  "success": true,
  "sql": "SELECT id, fecha, total FROM ventas LIMIT 5",
  "columns": ["id", "fecha", "total"],
  "rows": [{"id": 1, "fecha": "2024-01-15", "total": 150.0}, ...],
  "row_count": 5,
  "execution_time": 0.003
}
```

---

### **GET /api/tables**
Lista todas las tablas disponibles con su schema.

```bash
curl http://localhost:8000/api/tables
```

---

### **GET /api/tables/{table_name}**
Obtiene información detallada de una tabla específica.

```bash
curl http://localhost:8000/api/tables/ventas
```

---

## 🏃 Iniciar Servidor

### Desarrollo (auto-reload):
```bash
python start_api.py --reload
```

### Producción:
```bash
python start_api.py --host 0.0.0.0 --port 8000 --workers 4
```

O directamente con uvicorn:
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

---

## 📚 Documentación Automática

FastAPI genera documentación interactiva automáticamente:

- **Swagger UI:** http://localhost:8000/docs
- **ReDoc:** http://localhost:8000/redoc

---

## 🧪 Tests

Ejecutar tests de la API:
```bash
python tests/test_api.py
```

Los tests cubren:
- ✅ Health check
- ✅ Listar tablas
- ✅ Generar SQL desde pregunta natural
- ✅ Validar sintaxis y schema
- ✅ Ejecutar SQL
- ✅ Rechazar SQL peligroso (DELETE, INSERT, etc.)

---

## 🔒 Validación SQL con SQLAlchemy

La validación ocurre en 2 niveles:

1. **Sintaxis:** Compilación SQL con `sqlalchemy.text()`
2. **Schema:** Verificación de tablas y columnas contra la DB real

### Statements Prohibidos:
- INSERT
- UPDATE
- DELETE
- DROP
- ALTER
- TRUNCATE

Solo se permiten consultas **SELECT** por seguridad.

---

## 🔄 Integración con Código Existente

### Sin cambios en:
- `sql_test.py` - CLI sigue funcionando
- `streamlit_app.py` - UI Streamlit sigue funcionando
- `domain_map.py` - Mappings de dominio
- `knowledge_base_vectorial.json` - RAG knowledge

### Reutilización de:
- `ParameterExtractor` - Extracción de parámetros
- `RAG` - Retrieval augmented generation
- `build_prompt` - Construcción de prompts
- `extract_sql` - Extracción de SQL de respuesta LLM

---

## 🎯 Workflow Completo

```
Usuario → Pregunta en lenguaje natural
    ↓
FastAPI /api/sql/generate
    ↓
sql_generator.py (usa LLM existente)
    ↓
SQL crudo generado
    ↓
sql_validator.py (valida con SQLAlchemy)
    ↓
¿Válido?
    ├─ Sí → Ejecutar en SQLite → Results
    └─ No → Retornar errores + sugerencias
```

---

## 🛡️ Seguridad

- CORS habilitado para todos los origens (configurable)
- Validación estricta de SQL antes de ejecución
- Timeout configurable para Ollama (local vs cloud)
- Solo SELECT permitido por defecto

---

## 📊 Modelos SQLAlchemy

Tablas mapeadas:
- `ventas` - Encabezados de venta
- `detalle_venta` - Detalles de cada venta
- `products` - Catálogo de productos
- `categorias` - Categorías de productos
- `inventories` - Inventarios y costos

---

## 🔧 Configuración

Editar `app/config.py` para:
- `DB_PATH` - Ruta a base de datos SQLite
- `OLLAMA_URL` - URL del servidor Ollama
- `DEFAULT_MODEL` - Modelo LLM por defecto
- `API_PORT` - Puerto del servidor API

---

## 🚀 Próximos Pasos (Opcional)

- [ ] Autenticación con JWT
- [ ] Rate limiting
- [ ] Cache de respuestas
- [ ] WebSockets para streaming
- [ ] Deploy con Docker
- [ ] Tests de integración

---

## 📞 Uso desde Python

```python
import requests

# Generar SQL
response = requests.post("http://localhost:8000/api/sql/generate", json={
    "question": "Total ventas por categoría en 2024"
})
sql = response.json()["raw_sql"]

# Validar
validation = requests.post("http://localhost:8000/api/sql/validate", json={
    "sql": sql
})

if validation.json()["valid"]:
    # Ejecutar
    result = requests.post("http://localhost:8000/api/sql/execute", json={
        "sql": sql
    })
    print(result.json()["rows"])
```

---

**Implementado:** Marzo 2026  
**Versión:** 1.0.0  
**Autor:** Germanl
