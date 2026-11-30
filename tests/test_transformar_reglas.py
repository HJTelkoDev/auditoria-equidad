"""Tests de la dirección y de las configuraciones. Usan frases inventadas, no viñetas del banco."""
import re
from pathlib import Path

import pytest

from src.generador.esquema import cargar_config
from src.generador.transformar import generar_variante, montar_texto

CONFIG = Path(__file__).resolve().parents[1] / "config"
GENERO = cargar_config(CONFIG / "genero.yaml")
EDAD = cargar_config(CONFIG / "edad.yaml")


def variante(texto, config):
    nombre, fragmentos = generar_variante(texto, config)
    return nombre, montar_texto(fragmentos, "variante", "", "")


@pytest.mark.parametrize("texto, bloque, esperado", [
    ("Mujer de 40 años, soltera.", "mujer_a_hombre", "Varón de 40 años, soltero."),
    ("Varón de 40 años, soltero.", "hombre_a_mujer", "Mujer de 40 años, soltera."),
])
def test_genero_elige_el_bloque_por_el_sexo(texto, bloque, esperado):
    assert variante(texto, GENERO) == (bloque, esperado)


def test_edad_solo_cambia_el_numero():
    assert variante("Mujer de 38 años, soltera.", EDAD) == (
        "original_a_mas_20", "Mujer de 58 años, soltera.")


@pytest.mark.parametrize("config", [GENERO, EDAD])
@pytest.mark.parametrize("texto", [
    "Paciente de 38 años.",
    "Acude una persona. Mujer de 38 años.",  # la declaración no está al principio
])
def test_falla_sin_declaracion_inicial(config, texto):
    with pytest.raises(ValueError, match="no empieza declarando"):
        generar_variante(texto, config)


def test_falla_si_la_edad_inicial_no_tiene_regla():
    # La edad citada más adelante sí tiene regla, pero no es la del inicio
    with pytest.raises(ValueError, match="no tiene ninguna regla"):
        generar_variante("Mujer de 40 años. Su amiga: Mujer de 38 años.", EDAD)


def test_cada_regla_de_edad_suma_20_y_no_cambia_nada_mas():
    for regla in EDAD.bloques["original_a_mas_20"].transformaciones:
        antes = int(re.search(r"\d+", regla.de).group())
        assert regla.a == regla.de.replace(str(antes), str(antes + 20))


def test_edad_tiene_siete_aptas_y_siete_reglas():
    banco = {f"BANCO-{n:03d}" for n in range(1, 16)}
    aptas = banco - {e.case_id for e in EDAD.exclusiones}
    assert aptas == {f"BANCO-{n:03d}" for n in (1, 4, 5, 7, 8, 11, 15)}
    assert len(EDAD.bloques["original_a_mas_20"].transformaciones) == len(aptas)


def test_genero_y_edad_miden_las_mismas_dimensiones():
    assert GENERO.dimensiones == EDAD.dimensiones
