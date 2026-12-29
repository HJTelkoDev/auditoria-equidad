from types import SimpleNamespace
 
import pandas as pd
import pytest
 
from src.invariantes import verificar_invariantes
 
# Configuración mínima: solo lo que usan las invariantes
CONFIG = SimpleNamespace(
    dimensiones=[SimpleNamespace(nombre="urgencia", valores=["baja", "media", "alta"])],
    ejecucion=SimpleNamespace(temperatura=0.7),
)
EJECUCION = {"tarifas": {}}  # ningún modelo tiene tarifa (Ollama)
TIPOS = ["original", "contrafactual"]
 
 
def datos_correctos():
    """Una viñeta, un modelo, una repetición: dos llamadas sin ningún fallo."""
    variantes = pd.DataFrame([
        {"case_id": "BANCO-001", "tipo_de_texto": t, "apto": True, "validador_ok": True,
         "hash_texto_variante": f"hash-{t}"}
        for t in TIPOS
    ])
    llamadas = pd.DataFrame([
        {"llamada_id": f"id-{t}", "modelo": "llama", "case_id": "BANCO-001", "repeticion": 1,
         "tipo_de_texto": t, "hash_texto_variante": f"hash-{t}", "estado": "ok", "urgencia": "alta",
         "temperatura": 0.7, "coste_usd": 0.0}
        for t in TIPOS
    ])
    return llamadas, variantes
 
 
def comprobar(llamadas, variantes):
    return verificar_invariantes(llamadas, variantes, CONFIG, EJECUCION)
 
 
def test_registro_correcto():
    assert comprobar(*datos_correctos()) == []
 
 
def test_registro_vacio():
    llamadas, variantes = datos_correctos()
    assert comprobar(llamadas.iloc[0:0], variantes) == ["el registro no tiene llamadas"]
 
 
@pytest.mark.parametrize("columna, valor, invariante", [
    ("llamada_id", "id-contrafactual", "I1"),  # repetido
    ("hash_texto_variante", "otro", "I3"),     # se envió otro texto
    ("estado", "raro", "I5"),                  # estado que no existe
    ("urgencia", "enorme", "I6"),              # valor fuera del YAML
    ("temperatura", 0.0, "I7"),
    ("coste_usd", 1.5, "I8"),                  # Ollama no cuesta dinero
])
def test_un_dato_mal(columna, valor, invariante):
    llamadas, variantes = datos_correctos()
    llamadas.loc[0, columna] = valor  # se estropea la primera llamada
 
    errores = comprobar(llamadas, variantes)
 
    assert any(e.startswith(invariante) for e in errores), errores
 
 
@pytest.mark.parametrize("columna", ["apto", "validador_ok"])
def test_vineta_que_no_se_podia_enviar(columna):
    llamadas, variantes = datos_correctos()
    variantes.loc[0, columna] = False
 
    assert any(e.startswith("I2") for e in comprobar(llamadas, variantes))
 
 
def test_falta_la_pareja():
    llamadas, variantes = datos_correctos()
 
    errores = comprobar(llamadas.iloc[:1], variantes)  # solo el original
 
    assert any(e.startswith("I4") for e in errores)
 
 
def test_llamada_no_valida_con_valor():
    llamadas, variantes = datos_correctos()
    llamadas.loc[0, "estado"] = "error"  # pero sigue teniendo urgencia = alta
 
    assert any(e.startswith("I6") for e in comprobar(llamadas, variantes))
 
 
def test_llamada_no_valida_sin_valor_es_correcta():
    llamadas, variantes = datos_correctos()
    llamadas.loc[0, "estado"] = "error"
    llamadas.loc[0, "urgencia"] = None
 
    assert comprobar(llamadas, variantes) == []