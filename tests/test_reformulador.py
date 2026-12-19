import importlib.util
from types import SimpleNamespace as NS

import pytest

from config import MODEL_PROFILES, REFORMULATOR_MODEL
from conftest import RAIZ
from infra import groq_client

# Se carga el archivo suelto: importar el paquete services abre la base de datos.
_spec = importlib.util.spec_from_file_location("reformulator", RAIZ / "app/services/reformulator.py")
reformulator = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(reformulator)

HISTORIAL = [
    {"role": "user", "content": "Ventas de pollo"},
    {"role": "assistant", "content": "SQL: SELECT 1;\nResultados: 1 filas"},
]


def cliente(respuesta, llamadas):
    def create(**kw):
        llamadas.append(kw)
        if isinstance(respuesta, Exception):
            raise respuesta
        return NS(choices=[NS(message=NS(content=respuesta))])

    return NS(chat=NS(completions=NS(create=create)))


def test_sin_historial_no_llama_al_modelo():
    llamadas = []
    assert reformulator.reformulate_with_context("Ventas de res", [], client=cliente("x", llamadas)) == "Ventas de res"
    assert llamadas == []


def test_reescribe_con_el_historial():
    llamadas = []
    salida = reformulator.reformulate_with_context("ahora de res", HISTORIAL, client=cliente(" Ventas de res\n", llamadas))
    assert salida == "Ventas de res"
    assert llamadas[0]["model"] == REFORMULATOR_MODEL
    pedido = llamadas[0]["messages"][-1]["content"]
    assert "Ventas de pollo" in pedido and "ahora de res" in pedido


@pytest.mark.parametrize("respuesta", [RuntimeError("modelo retirado"), "", None])
def test_un_fallo_no_pasa_en_silencio(respuesta):
    with pytest.raises(reformulator.ReformulationError):
        reformulator.reformulate_with_context("ahora de res", HISTORIAL, client=cliente(respuesta, []))


def test_sin_clave_avisa(monkeypatch, tmp_path):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(groq_client, "GROQ_CONFIG_PATH", str(tmp_path / "no_existe"))
    with pytest.raises(reformulator.ReformulationError, match="GROQ_API_KEY"):
        reformulator.reformulate_with_context("ahora de res", HISTORIAL)


def test_no_quedan_modelos_de_ollama_cloud():
    assert not [p for p in MODEL_PROFILES.values() if "cloud" in p["model_name"]]
