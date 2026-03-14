# Guía rápida: Configuración de Ollama, modelos y ejecución del asistente SQL

Este documento explica los pasos mínimos para preparar Ollama, registrar/configurar modelos (Modelfile) y ejecutar el script `app/sql_test.py`, eligiendo el `--prompt-mode` y/o el `--model`.

## Requisitos
- Linux con Ollama instalado y corriendo (por defecto en `http://localhost:11434`).
- Python 3.12+ y entorno virtual (se recomienda `.venv/`).
- Modelos locales ubicados (por ejemplo) en `/home/germanl/models/` y Modelfiles en `modelfiles/`.

## Preparar entorno Python
1. Activar entorno virtual:

```bash
source .venv/bin/activate
```

2. Instalar dependencias (si no están):

```bash
pip install -r requirements.txt
# o instalar solo lo necesario para RAG
pip install sentence-transformers faiss-cpu numpy
```

## Verificar Ollama
1. Asegúrate de que Ollama esté corriendo (servicio local).
2. Comprobar modelos disponibles:

```bash
curl http://localhost:11434/api/tags
```

Si la salida lista modelos, Ollama está respondiendo.

### Levantar Ollama

Dependiendo de cómo instalaste Ollama, puedes arrancarlo de varias formas:

- Con la CLI local (si `ollama` está en PATH):

```bash
ollama serve
```

- Con systemd (si Ollama está instalado como servicio):

```bash
sudo systemctl start ollama
sudo systemctl status ollama
```

- Usando Docker (ejemplo genérico):

```bash
docker run --rm -p 11434:11434 <ollama-image> ollama serve
```

> Nota: Ajusta `<ollama-image>` al nombre de la imagen que uses localmente.

### Comprobar que Ollama está corriendo

1. Usar `curl` al endpoint de tags (método usado por el script):

```bash
curl http://localhost:11434/api/tags
```

2. Comprobar disponibilidad de un modelo concreto (reemplaza `MODEL_NAME`):

```bash
curl http://localhost:11434/api/tags | jq '.models[].name'
# o filtrar por texto:
curl http://localhost:11434/api/tags | grep MODEL_NAME
```

3. Si `curl` falla, revisa que el puerto `11434` esté en escucha:

```bash
ss -ltnp | grep 11434
```

Si ves el servicio escuchando en `127.0.0.1:11434` u `0.0.0.0:11434`, Ollama está activo.

## Modelfiles y convención del proyecto
- Este repositorio contiene `modelfiles/` con un `Modelfile` por perfil de modelo:
  - `modelfiles/deepseek-coder-1.7b.Modelfile`
  - `modelfiles/deepseek-coder-1.3b.Modelfile`
  - `modelfiles/qwen-1.7b.Modelfile`

- El script `app/sql_test.py` selecciona un perfil basado en `--model` o `--prompt-mode` y copia el `Modelfile` activo al fichero `Modelfile` en la raíz del repo (si existe) para que Ollama pueda usarlo según tu flujo local.

- Si usas un modelo distinto, crea un Modelfile en `modelfiles/` con la ruta al binario local (ver ejemplo en `Modelfile`).

## Perfiles soportados por defecto
- `fast`: `deepseek-coder-1.7b-instruct` (prompt `minimal`)  
- `stable`: `deepseek-coder-1.3b-instruct` (prompt `full`/`schema`)  
- `qwen`: `qwen-1.7b` (prompt `qwen`)

También puedes pasar directamente el nombre del modelo instalado en Ollama con `--model`.

## Ejecutar el asistente
Ejemplos de uso:

- Modo minimal (rápido, con RAG si está activo):

```bash
python app/sql_test.py --prompt-mode minimal
```

- Forzar perfil/modelo `fast` (equivalente a minimal):

```bash
python app/sql_test.py --model fast
```

- Usar perfil `stable` (más tokens / respuesta más extensa):

```bash
python app/sql_test.py --model stable --prompt-mode full
```

- Usar `qwen` (modo especial):

```bash
python app/sql_test.py --prompt-mode qwen
```

- Deshabilitar RAG (no incluir ejemplos RAG):

```bash
python app/sql_test.py --no-rag
```

- Pasar nombre de modelo exacto registrado en Ollama:

```bash
python app/sql_test.py --model "deepseek-coder-1.7b-instruct"
```

## Notas útiles
- Si el `Modelfile` asociado a un perfil no existe en `modelfiles/`, el script imprimirá una advertencia y seguirá intentando usar el nombre de `MODEL_NAME` en Ollama.
- Para depurar la conexión a Ollama, revisa `check_ollama_connection()` en `app/sql_test.py` y el endpoint `http://localhost:11434/api/tags`.
- RAG requiere dependencias adicionales (`sentence-transformers`, `faiss-cpu`). Si no están instaladas, el script intentará instalarlas.

## Añadir un nuevo modelo al proyecto
1. Coloca el binario/archivo del modelo en una ubicación local accesible (p. ej. `/home/germanl/models/`).
2. Crea un Modelfile en `modelfiles/` apuntando con `FROM /ruta/al/modelo.gguf` y los parámetros necesarios (ve los ejemplos en `modelfiles/`).
3. Actualiza `MODEL_PROFILES` en `app/sql_test.py` si quieres añadir un alias (p. ej. `"mi-perfil": {"model_name": "mi-modelo", "modelfile": "modelfiles/mi-modelfile"}`).

## Recursos
- Archivo principal: [app/sql_test.py](app/sql_test.py#L1)
- Modelfile de ejemplo: [Modelfile](Modelfile)
- Carpeta de Modelfiles: [modelfiles/](modelfiles/)

