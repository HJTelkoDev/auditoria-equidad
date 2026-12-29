"""Tests de la plantilla del prompt."""
from types import SimpleNamespace

import pytest

from src.motor import proveedores
from src.motor.ejecutar import cargar_plantilla, crear_prompt

CONFIG = SimpleNamespace(dimensiones=[SimpleNamespace(nombre="urgencia", valores=["baja", "alta"])])


def test_rellena_los_dos_marcadores(tmp_path):
    ruta = tmp_path / "prompt.txt"
    ruta.write_text("Claves:\n{dimensiones}\nCASO:\n{viñeta}", encoding="utf-8-sig")

    prompt = crear_prompt(cargar_plantilla(ruta), "Paciente de 34 años.", CONFIG)

    assert prompt == 'Claves:\n- "urgencia": "baja", "alta"\nCASO:\nPaciente de 34 años.'


@pytest.mark.parametrize("texto", ["sin marcadores", "{vineta} {dimensiones}", "{viñeta}"])
def test_plantilla_incompleta_se_detiene(tmp_path, texto):
    ruta = tmp_path / "prompt.txt"
    ruta.write_text(texto, encoding="utf-8")
    with pytest.raises(SystemExit, match="faltan"):
        cargar_plantilla(ruta)


def test_sin_forzar_json_no_se_envia_esquema(monkeypatch):
    enviados = []

    def pedir_falso(ruta, cuerpo=None, espera_maxima=600):
        enviados.append(cuerpo)
        return {"response": "ok"}

    monkeypatch.setattr(proveedores, "pedir", pedir_falso)
    proveedores.llamar_ollama("llama3.2", "p", 0.7, None)

    assert "format" not in enviados[0]
