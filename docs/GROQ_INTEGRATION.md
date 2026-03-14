# 🚀 Groq Integration - SQL Assistant

## Overview

Integration of **Groq Cloud API** as an alternative LLM provider for the SQL Assistant, enabling fast cloud-based inference without requiring local Ollama models.

## Features

### ✅ What Was Implemented

1. **Groq API Client** - Native integration using the official `groq` Python library
2. **Secure API Key Management** - Interactive prompt + local config file storage
3. **New Prompt Mode** - `groq` mode with minimal schema (similar to `qwen` mode)
4. **CLI Arguments** - Simple `--groq` flag to activate Groq mode
5. **Automatic Fallback** - Loads API key from environment variable or config file

### 🔒 Security Features

- **No CLI exposure** - API key never shown in command line arguments
- **Interactive prompt** - Uses `getpass.getpass()` for hidden input
- **Secure storage** - Config file saved with `600` permissions (owner read/write only)
- **Config file location** - `~/.groq_config` (hidden in home directory)

## Installation

```bash
# Activate virtual environment
source .venv/bin/activate

# Install Groq client
pip install groq
```

## Usage

### First Time Setup

```bash
# Run with --groq flag
python app/sql_test.py --groq

# You'll be prompted to enter your API key:
# 📝 Configuración de Groq API
# ==================================================
# Ingresa tu API key de Groq:
# (Se guardará en ~/.groq_config para uso futuro)
# ==================================================
# 🔑 GROQ_API_KEY: [hidden input]
# ✅ API key guardada en /home/youruser/.groq_config
# ✅ API key configurada correctamente
```

### Subsequent Uses

```bash
# API key loads automatically from config file
python app/sql_test.py --groq

# With custom model
python app/sql_test.py --groq --groq-model "groq/llama-3.1-70b-versatile"

# Using prompt mode
python app/sql_test.py --prompt-mode groq

# Disable RAG if needed
python app/sql_test.py --groq --no-rag
```

### Available Groq Models

```bash
# Default model (fast inference)
python app/sql_test.py --groq

# Alternative models
python app/sql_test.py --groq --groq-model "groq/llama-3.1-70b-versatile"
python app/sql_test.py --groq --groq-model "groq/mixtral-8x7b-32768"
python app/sql_test.py --groq --groq-model "groq/gemma2-9b-it"
```

## Configuration Priority

The system loads the API key in this order:

1. **Environment variable** `GROQ_API_KEY` (highest priority)
2. **Config file** `~/.groq_config`
3. **Interactive prompt** (if not found in above)

```bash
# Using environment variable (overrides config file)
export GROQ_API_KEY="your-api-key"
python app/sql_test.py --groq
```

## Management

### View Saved API Key

```bash
# Warning: This shows your API key in plain text
cat ~/.groq_config
```

### Delete Saved API Key

```bash
# Remove config file
rm ~/.groq_config

# Next run will prompt for API key again
python app/sql_test.py --groq
```

### Change API Key

```bash
# Delete old config and run again
rm ~/.groq_config
python app/sql_test.py --groq
```

## Performance Comparison

| Mode | Model | Avg. Response Time | Notes |
|------|-------|-------------------|-------|
| **Groq Cloud** | `groq/compound-mini` | **~1 second** | ⚡ Fastest - LPU hardware |
| Ollama Local | `deepseek-coder-1.3b` | ~5-15 seconds | Depends on hardware |
| Ollama Local | `deepseek-coder-1.7b` | ~10-30 seconds | Better quality, slower |
| Ollama Cloud | `qwen3-coder-next:cloud` | ~2-5 seconds | ☁️ 80B MoE model |

## Technical Details

### Files Modified

1. **`requirements.txt`** - Added `groq>=0.4.0` dependency
2. **`app/sql_test.py`** - Main integration:
   - Groq import with fallback handling
   - `groq_generate()` function for API calls
   - `load_groq_api_key()` function for config loading
   - `save_groq_api_key()` function for secure storage
   - Updated `build_prompt()` with `groq` mode
   - Updated `process_question()` to use Groq when enabled
   - Updated `main()` with interactive API key prompt

### New Configuration Variables

```python
USE_GROQ = False              # Toggle for Groq mode
GROQ_MODEL = "groq/compound-mini"  # Default Groq model
GROQ_CONFIG_PATH = "~/.groq_config"  # API key storage location
```

### Prompt Structure (Groq Mode)

The `groq` prompt mode uses a minimal schema format:

```
Genera SOLAMENTE la consulta SQL SQLite.

TABLAS: ventas, detalle_venta, products
ventas: id, fecha, total
detalle_venta: id, venta_id, producto_id, cantidad, precio_unitario
products: id, producto_id, nombre, descripcion, precio_por_libraventa

REGLAS:
- products.producto_id (NO products.id)
- categorias.nombre (nombre de categoría)
- JOIN ventas->detalle_venta(venta_id), detalle_venta->products(producto_id)
- strftime('%Y-%m', fecha) para filtrar por mes

Pregunta: ¿Cuántas ventas hay en total?
SQL:
```

## Error Handling

### Common Errors

```bash
# Groq not installed
❌ Groq no está instalado. Ejecuta: pip install groq

# API key not configured
⚠️ GROQ_API_KEY no configurada. Usa --groq-api-key o exporta GROQ_API_KEY

# Invalid API key
❌ Error Groq: Error code: 401 - {'message': 'Invalid API key'}

# Rate limit exceeded
❌ Error Groq: Error code: 429 - {'message': 'Rate limit exceeded'}
```

## Advantages of Using Groq

### ✅ Pros

- **⚡ Blazing Fast** - LPU hardware acceleration (10-50x faster than local CPU)
- **🎯 No Local Resources** - Doesn't use your CPU/RAM for inference
- **🔧 No Model Management** - No need to download/manage local models
- **📈 High Quality** - Access to large models (70B+ parameters)
- **💰 Cost Effective** - Free tier available, pay-per-use pricing

### ⚠️ Considerations

- **🌐 Requires Internet** - Cloud API needs network connection
- **🔑 API Key Required** - Must obtain key from https://console.groq.com
- **💸 Usage Limits** - Free tier has rate limits, paid tiers available
- **🔒 Data Privacy** - Queries sent to external API (consider for sensitive data)

## Getting a Groq API Key

1. Visit https://console.groq.com
2. Sign up for a free account
3. Navigate to "API Keys" section
4. Click "Create API Key"
5. Copy and save your key securely

## Example Session

```bash
$ python app/sql_test.py --groq

🚀 Modo GROQ activado: groq/compound-mini
✅ API key cargada desde configuración

📊 Base de datos: /home/germanl/database/database.sqlite
📐 Modo prompt: groq

👤 Tú: ¿Cuántas ventas hay en total?

⏳ Enviando a Groq (modelo: groq/compound-mini)...
⏱️  🕐 Tiempo Groq: 0m 1s
📡 Groq response_len: 55
```sql
SELECT COUNT(*) AS total_ventas
FROM ventas;
```

╒════════════════╕
│   total_ventas │
╞════════════════╡
│            363 │
╘════════════════╛

✅ 1 fila(s) devuelta(s)
```

## Troubleshooting

### Groq API Returns 401 Error

```bash
# Delete config and re-enter API key
rm ~/.groq_config
python app/sql_test.py --groq
```

### Slow Response Times

```bash
# Try a different model
python app/sql_test.py --groq --groq-model "groq/llama-3.1-70b-versatile"

# Check internet connection
ping console.groq.com
```

### Import Error

```bash
# Reinstall groq package
pip uninstall groq
pip install groq
```

## Future Enhancements

Potential improvements for future versions:

- [ ] Support for multiple Groq API keys (rotation)
- [ ] Automatic model selection based on query complexity
- [ ] Response caching for repeated queries
- [ ] Streaming responses for faster first-token time
- [ ] Async Groq client for concurrent requests
- [ ] Usage tracking and cost estimation

## References

- **Groq Documentation**: https://console.groq.com/docs
- **Groq Python SDK**: https://github.com/groq/groq-python
- **Available Models**: https://console.groq.com/docs/models
- **Rate Limits**: https://console.groq.com/docs/rate-limits

---

**Version**: 1.0  
**Date**: February 28, 2026  
**Author**: SQL Assistant Development Team
