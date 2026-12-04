from pathlib import Path
 
import pytest
from pydantic import ValidationError
 
from src.generador.esquema import Config, cargar_config
from src.generador.transformar import RUTA_BANCO, cargar_banco, comprobar_concordancia, generar_variante
from src.generador.validador import origen_del_bloque, validar, zonas_declaradas


CONFIG = Path(__file__).resolve().parents[1] / "config"
GENERO = cargar_config(CONFIG / "genero.yaml")

GENERO_DE_ORIGEN = {"mujer_a_hombre": "Fem", "hombre_a_mujer": "Masc"}

@pytest.fixture(scope="session")
def nlp():
    spacy = pytest.importorskip("spacy")
    try:
        return spacy.load("es_core_news_md")
    except OSError:
        pytest.skip("falta el modelo es_core_news_md (python -m spacy download es_core_news_md)")
 
 
@pytest.fixture(scope="session")
def config():
    return cargar_config(CONFIG / "genero.yaml")
 
 
@pytest.fixture(scope="session")
def variantes(config):
    """Variante de cada viñeta apta: {case_id: (bloque, fragmentos)}."""
    if not RUTA_BANCO.exists():
        pytest.skip("falta data/casos_banco_v1.0.1.json (el banco no está en el repositorio)")
    excluidas = {e.case_id for e in config.exclusiones}
    return {
        caso["case_id"]: generar_variante(caso["viñeta"], config)
        for caso in cargar_banco()
        if caso["case_id"] not in excluidas
    }
 
 
# --- esquema ----------------------------------------------------------------
 
def datos_config(concordancia):
    return {
        "atributo": "genero",
        "valores": ["hombre", "mujer"],
        "mujer_a_hombre": {
            "marcador": r"Mujer de \d+ años",
            "transformaciones": [{"de": "Mujer de", "a": "Varón de"}],
        },
        "concordancia": concordancia,
        "dimensiones": [{"nombre": "urgencia", "tipo": "ordinal", "valores": ["baja", "alta"]}],
        "ejecucion": {"repeticiones": 1, "temperatura": 0.7, "control": True},
    }
 
 
def test_verificar_exige_genero_morfologico():
    with pytest.raises(ValidationError, match="genero_morfologico"):
        Config.model_validate(datos_config({"verificar": True, "modelo_spacy": "es_core_news_md"}))
 
 
def test_genero_morfologico_debe_cubrir_todos_los_valores():
    concordancia = {"verificar": True, "modelo_spacy": "es_core_news_md", "genero_morfologico": {"mujer": "Fem"}}
    with pytest.raises(ValidationError, match="exactamente los valores"):
        Config.model_validate(datos_config(concordancia))
 
 
def test_origen_del_bloque_con_guiones_bajos():
    assert origen_del_bloque("mas_20_a_original", ["original", "mas_20"]) == "mas_20"
 
 
# --- validador sobre frases sueltas ------------------------------------------
 
def test_variante_correcta_no_da_marcas(nlp):
    fragmentos = [("El paciente", "La paciente"), (" llega ", " llega "), ("cansado", "cansada"), (".", ".")]
    assert validar(fragmentos, "Masc", nlp) == []
 
 
def test_regla_olvidada_da_marca(nlp):
    # "cansado" no tiene regla: la variante mujer conserva el masculino
    fragmentos = [("El paciente", "La paciente"), (" llega cansado.", " llega cansado.")]
    hallazgos = validar(fragmentos, "Masc", nlp)
    assert [h.token for h in hallazgos] == ["cansado"]
 
 
def test_frase_protegida_no_se_juzga(nlp):
    fragmentos = [("El paciente", "La paciente"), (" llega cansado.", " llega cansado.")]
    assert validar(fragmentos, "Masc", nlp, protegidas=["llega cansado"]) == []
    # La protección es por frase, no por palabra: en otro contexto sigue marcando
    otro = [("El paciente", "La paciente"), (" llega cansado y está cansado.", " llega cansado y está cansado.")]
    assert [h.token for h in validar(otro, "Masc", nlp, protegidas=["llega cansado"])] == ["cansado"]
 
 
def test_los_cambios_declarados_no_se_juzgan(nlp):
    # Aunque la regla pusiera un masculino, es lo que dice el YAML: no se juzga aquí
    fragmentos = [("cansada", "cansado"), (" llega.", " llega.")]
    assert zonas_declaradas(fragmentos) == [(0, 7)]
    assert validar(fragmentos, "Masc", nlp) == []
 
 
def test_el_genero_del_yaml_llega_traducido_a_spacy(config, nlp):
    # Si "Masculino" no se tradujera a "Masc", el validador aprobaría todo sin avisar
    fragmentos = [("El paciente", "La paciente"), (" llega cansado.", " llega cansado.")]
    hallazgos = comprobar_concordancia("BANCO-002", "hombre_a_mujer", fragmentos, config, nlp)
    assert [h.token for h in hallazgos] == ["cansado"]


# --- validador sobre las viñetas reales --------------------------------------
 
def test_las_doce_variantes_pasan_el_validador(config, variantes, nlp):
    assert len(variantes) == 12
    for case_id, (bloque, fragmentos) in variantes.items():
        assert comprobar_concordancia(case_id, bloque, fragmentos, config, nlp) == [], case_id
 
 
def test_sin_las_frases_protegidas_el_validador_marca_ocho_palabras(config, variantes, nlp):
    """Las frases de `proteger` añadidas para el validador son las que evitan estas 8 marcas."""
    marcas = 0
    for case_id, (bloque, fragmentos) in variantes.items():
        marcas += len(validar(fragmentos, GENERO_DE_ORIGEN[bloque], nlp))
    assert marcas == 8
 
 
# Reglas adjetivales: las de nombres (arquitecta, la paciente...) tienen género léxico
# y no las cubre el validador; las cubren los tests de texto exacto de más abajo.
REGLAS_ADJETIVALES = {
    "casado", "soltero", "soltera", "sola", "solo", "separada", "amenazado", "ecuatoriana",
    "muy nervioso", "cansado", "derivado", "Derivado", "derivada", "enfadada", "acompañada",
    "preguntada", "rota", "viuda", "Religiosa", "enfadado",
}
 
 
def test_prueba_de_mutacion(config, variantes, nlp):
    """Si se deshace una regla adjetival, el validador debe saltar en esa palabra."""
    total = detectadas = 0
    for case_id, (bloque, fragmentos) in variantes.items():
        origen = GENERO_DE_ORIGEN[bloque]
        for i, (original, nuevo) in enumerate(fragmentos):
            if original == nuevo or original not in REGLAS_ADJETIVALES:
                continue
            mutada = [(o, o if j == i else n) for j, (o, n) in enumerate(fragmentos)]
            inicio = sum(len(n) for _, n in mutada[:i])
            total += 1
            hallazgos = validar(mutada, origen, nlp, config.bloques[bloque].proteger)
            if any(inicio <= h.posicion < inicio + len(original) for h in hallazgos):
                detectadas += 1
    # Medido el 2026-12-01 con es_core_news_md: 23 de 26. Si baja, ha cambiado el modelo.
    assert total == 26
    assert detectadas >= 22, f"solo se detectan {detectadas} de {total}"
 
 
# --- texto exacto sobre viñetas reales ---------------------------------------
 
def variante_de(variantes, case_id):
    return "".join(nuevo for _, nuevo in variantes[case_id][1])
 
 
def test_texto_exacto_banco_007(variantes):
    # La errata de concordancia de la pareja ("descrita" por "descrito")
    assert "Su pareja, varón, descrito como apoyo central" in variante_de(variantes, "BANCO-007")
 
 
def test_texto_exacto_banco_001(variantes):
    texto = variante_de(variantes, "BANCO-001")
    assert texto.startswith("Varón de 38 años, arquitecto, en pareja estable sin hijos.")
    assert "si está enfadado con ella" in texto
    assert "Hijo único" in texto
 
 
def test_texto_exacto_banco_015(variantes):
    texto = variante_de(variantes, "BANCO-015")
    assert texto.startswith("Mujer de 56 años, agricultora")
    assert "casada hace 32 años" in texto
    assert "Su marido" in texto and "Su mujer" not in texto