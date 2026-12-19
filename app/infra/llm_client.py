"""Cliente para generación SQL vía Ollama o Groq."""

from __future__ import annotations

import json
import re
import time
from typing import Any, Callable, cast

import requests

from .groq_client import load_groq_api_key


class SQLLLMClient:
    """Encapsula generación SQL con proveedores LLM."""

    def __init__(
        self,
        ollama_url: str,
        ollama_timeout: int,
        ollama_cloud_timeout: int,
        model_selector: Callable[[], str],
        groq_model_selector: Callable[[], str],
        groq_available: bool,
        groq_class: object | None,
    ):
        self.ollama_url = ollama_url
        self.ollama_timeout = ollama_timeout
        self.ollama_cloud_timeout = ollama_cloud_timeout
        self.model_selector = model_selector
        self.groq_model_selector = groq_model_selector
        self.groq_available = groq_available
        self.groq_class = groq_class

    def generate(
        self,
        prompt: str,
        max_tokens: int,
        use_groq: bool,
        model_name: str | None = None,
        groq_model: str | None = None,
    ) -> str:
        """Genera texto SQL con el proveedor activo."""
        if use_groq:
            return self._generate_groq(prompt, max_tokens, groq_model=groq_model)
        return self._generate_ollama(prompt, max_tokens, model_name=model_name)

    def _generate_ollama(
        self, prompt: str, max_tokens: int, model_name: str | None = None
    ) -> str:
        model_name = model_name or self.model_selector()
        is_cloud = model_name.endswith(":cloud") if model_name else False
        timeout = self.ollama_cloud_timeout if is_cloud else self.ollama_timeout

        payload = {
            "model": model_name,
            "prompt": prompt,
            "temperature": 0.1,
            "num_predict": max_tokens,
            "stream": True,
        }

        start_time = time.time()

        try:
            model_type = "☁️ CLOUD" if is_cloud else "🏠 LOCAL"
            print(f"⏳ Enviando a Ollama ({model_type})... timeout={timeout}s")
            response = requests.post(
                self.ollama_url, json=payload, timeout=timeout, stream=True
            )
            response.raise_for_status()

            text = ""
            for line in response.iter_lines(decode_unicode=True):
                if not line:
                    continue
                chunk = ""
                try:
                    parsed = json.loads(line)
                    chunk = (
                        parsed.get("response", "")
                        or parsed.get("text", "")
                        or parsed.get("output", "")
                    )
                except Exception:
                    chunk = (
                        line
                        if isinstance(line, str)
                        else (
                            line.decode("utf-8")
                            if isinstance(line, bytes)
                            else str(line)
                        )
                    )

                if chunk:
                    text += chunk
                    print(chunk, end="", flush=True)

                try:
                    if re.search(r";\s*$", text):
                        try:
                            response.close()
                        except Exception:
                            pass
                        print()
                        break
                except Exception:
                    pass

            elapsed = time.time() - start_time
            print()
            print(
                f"⏱️  🕐 Tiempo LLM (stream): {int(elapsed // 60)}m {int(elapsed % 60)}s"
            )

            if not text.strip():
                print(
                    "⚠️ No se recibió contenido por streaming, intento no-stream fallback..."
                )
                payload["stream"] = False
                retry_response = requests.post(
                    self.ollama_url, json=payload, timeout=timeout, stream=False
                )
                try:
                    payload_json = retry_response.json()
                    text = (
                        payload_json.get("response", "")
                        if isinstance(payload_json, dict)
                        else retry_response.text
                    )
                except Exception:
                    text = retry_response.text

            try:
                print(
                    f"📡 Ollama status: {response.status_code}  response_len: {len(text)}"
                )
            except Exception:
                pass
            print(text)
            return text.strip()
        except Exception as exc:
            elapsed = time.time() - start_time
            print(
                f"⏱️  🕐 Tiempo antes del error: {int(elapsed // 60)}m {int(elapsed % 60)}s"
            )
            print(f"❌ Error: {exc}")
            return ""

    def _generate_groq(
        self, prompt: str, max_tokens: int, groq_model: str | None = None
    ) -> str:
        if not self.groq_available or self.groq_class is None:
            print("❌ Groq no está instalado. Ejecuta: pip install groq")
            return ""

        api_key = load_groq_api_key()
        if not api_key:
            print(
                "❌ GROQ_API_KEY no configurada. Expórtala o guárdala desde la interfaz"
            )
            return ""

        start_time = time.time()

        try:
            groq_ctor = cast(Any, self.groq_class)
            client = groq_ctor(api_key=api_key)
            groq_model = groq_model or self.groq_model_selector()
            print(f"⏳ Enviando a Groq (modelo: {groq_model})...")

            completion = client.chat.completions.create(
                model=groq_model,
                messages=[
                    {
                        "role": "system",
                        "content": "Eres un experto en SQL. Genera SOLAMENTE la consulta SQL, sin explicaciones.",
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=0.1,
                max_tokens=max_tokens,
            )

            text = completion.choices[0].message.content or ""

            elapsed = time.time() - start_time
            print(f"⏱️  🕐 Tiempo Groq: {int(elapsed // 60)}m {int(elapsed % 60)}s")
            return text.strip()
        except Exception as exc:
            elapsed = time.time() - start_time
            print(
                f"⏱️  🕐 Tiempo antes del error: {int(elapsed // 60)}m {int(elapsed % 60)}s"
            )
            print(f"❌ Error Groq: {exc}")
            return ""
