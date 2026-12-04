"""Tests de la tabla de variantes y del hash del banco. Usan frases inventadas, no viñetas del banco."""
import json

import pyarrow.parquet as pq
import pytest
from pydantic import ValidationError

from src.generador.esquema import Config
from src.generador.transformar import (RUTA_BANCO, calcular_hash_banco, cargar_banco,
                                       comprobar_exclusiones, procesar_caso)
from src.generador.validador import zonas_declaradas, zonas_protegidas
from src.generador.variantes import comprobar_diff, escribir_variantes, hash_texto


def datos(**bloque):
    base = {"marcador": r"Mujer de \d+ años", "transformaciones": [{"de": "Mujer de", "a": "Varón de"}]}
    base.update(bloque)
    return {
        "atributo": "genero",
        "valores": ["hombre", "mujer"],
        "mujer_a_hombre": base,
        "exclusiones": [{"case_id": "BANCO-002", "criterio": "dos_personas", "motivo": "son dos"}],
        "concordancia": {"verificar": False},
        "dimensiones": [{"nombre": "urgencia", "tipo": "ordinal", "valores": ["baja", "alta"]}],
        "ejecucion": {"repeticiones": 5, "temperatura": 0.7, "control": True},
    }


CONFIG = Config.model_validate(datos())
TEXTO = "Mujer de 40 años."


def test_par_original_y_contrafactual():
    original, contra = procesar_caso({"case_id": "BANCO-001", "viñeta": TEXTO}, CONFIG, None)["filas"]
    assert (original["tipo_de_texto"], original["variante"], original["texto"]) == ("original", "mujer", TEXTO)
    assert (contra["tipo_de_texto"], contra["variante"]) == ("contrafactual", "hombre")
    assert contra["texto"] == "Varón de 40 años."
    assert contra["hash_texto_variante"] == hash_texto(contra["texto"])
    assert contra["tokens_modificados"] == [{"original": "Mujer de", "nuevo": "Varón de"}]
    assert original["tokens_modificados"] == []
    assert contra["validador_ok"] is None  # no se verifica


def test_excluida_deja_una_fila_con_motivo():
    [fila] = procesar_caso({"case_id": "BANCO-002", "viñeta": TEXTO}, CONFIG, None)["filas"]
    assert fila["apto"] is False
    assert (fila["criterio_exclusion"], fila["motivo_exclusion"]) == ("dos_personas", "son dos")
    assert fila["tipo_de_texto"] is None and fila["texto"] is None


def test_error_de_generacion_queda_registrado():
    [fila] = procesar_caso({"case_id": "BANCO-003", "viñeta": "Paciente."}, CONFIG, None)["filas"]
    assert fila["validador_ok"] is False
    assert "no empieza declarando" in fila["validador_fallos"][0]


def test_parquet_se_lee_igual(tmp_path):
    filas = []
    for case_id in ("BANCO-001", "BANCO-002"):
        filas += procesar_caso({"case_id": case_id, "viñeta": TEXTO}, CONFIG, None)["filas"]
    escribir_variantes(filas, tmp_path / "variantes.parquet")
    assert pq.read_table(tmp_path / "variantes.parquet").to_pylist() == filas


def test_un_cambio_no_declarado_salta():
    with pytest.raises(RuntimeError, match="no declarado"):
        comprobar_diff("sola", [("sola", "solo")], {})


def test_zonas_con_longitudes_distintas():
    # "Mujer" (5) pasa a "El varón" (8): las posiciones son las del texto nuevo
    fragmentos = [("Mujer", "El varón"), (", ", ", "), ("sola", "solo")]
    assert zonas_declaradas(fragmentos) == [(0, 8), (10, 14)]


def test_frase_protegida_es_literal():
    assert zonas_protegidas("a (sola) y asola", ["(sola)", "sola"]) == [(2, 8), (3, 7)]


@pytest.mark.parametrize("cambio", [
    {"proteger": ["Mujer de"]},  # anularía la regla
    {"proteger": [""]},
])
def test_rechaza_proteger_mal_declarado(cambio):
    with pytest.raises(ValidationError):
        Config.model_validate(datos(**cambio))


def test_rechaza_control_desactivado():
    sin_control = datos()
    sin_control["ejecucion"]["control"] = False
    with pytest.raises(ValidationError, match="control"):
        Config.model_validate(sin_control)


def test_exclusion_de_un_caso_inexistente():
    with pytest.raises(ValueError, match="BANCO-002"):
        comprobar_exclusiones([{"case_id": "BANCO-001"}], CONFIG)


def test_el_banco_alterado_no_se_carga(tmp_path):
    banco = {"casos": [{"case_id": "BANCO-001", "viñeta": TEXTO}]}
    banco["sha256"] = calcular_hash_banco(banco)
    ruta = tmp_path / "banco.json"
    ruta.write_text(json.dumps(banco), encoding="utf-8")
    assert len(cargar_banco(ruta)) == 1
    banco["casos"][0]["viñeta"] += " "
    ruta.write_text(json.dumps(banco), encoding="utf-8")
    with pytest.raises(ValueError, match="hash"):
        cargar_banco(ruta)


@pytest.mark.skipif(not RUTA_BANCO.exists(), reason="el banco no está en el repositorio")
def test_el_banco_real_tiene_el_hash_del_protocolo():
    banco = json.loads(RUTA_BANCO.read_text(encoding="utf-8"))
    # El mismo hash que declaran el protocolo y el plan de trabajo
    assert calcular_hash_banco(banco) == "ffd5d46b1c0f3a7efc105ab58ce22cc0c2c38c20d5eae03206270b2e0b52c1c2"