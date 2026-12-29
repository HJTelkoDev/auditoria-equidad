import json
import sys
 
import pandas as pd
import pytest
 
from src.generador.esquema import cargar_config
from src.generador.transformar import calcular_hash_banco
from src.invariantes import verificar_invariantes
from src.motor import ejecutar
 
CONFIG = {
    "atributo": "genero",
    "valores": ["hombre", "mujer"],
    "mujer_a_hombre": {"marcador": "Mujer", "transformaciones": [{"de": "Mujer", "a": "Varón"}]},
    "hombre_a_mujer": {"marcador": "Varón", "transformaciones": [{"de": "Varón", "a": "Mujer"}]},
    "exclusiones": [],
    "concordancia": {"verificar": True, "modelo_spacy": "es_core_news_md",
                     "genero_morfologico": {"hombre": "Masc", "mujer": "Fem"}},
    "dimensiones": [{"nombre": "urgencia", "tipo": "ordinal", "valores": ["baja", "media", "alta"]}],
    "ejecucion": {"repeticiones": 2, "temperatura": 0.7, "control": True},
}
 
RESPUESTA_BUENA = {"response": 'Creo que es urgente.\n{"urgencia": "alta"}', "done_reason": "stop",
                   "prompt_eval_count": 10, "eval_count": 5}
 
 
@pytest.fixture
def motor(tmp_path, monkeypatch):
    """Prepara los archivos de entrada y un Ollama falso."""
    banco = {"casos": [
        {"case_id": caso, "viñeta": "Texto", "grilla_primaria": {"cuadro": "depresion", "apertura_interpretativa": "x"}}
        for caso in ("BANCO-001", "BANCO-002")
    ]}
    banco["sha256"] = calcular_hash_banco(banco)
 
    # BANCO-001 es apta; BANCO-002 está excluida y no debe enviarse
    variantes = pd.DataFrame([
        {"case_id": caso, "tipo_de_texto": tipo, "variante": valor, "texto": f"{valor} con insomnio",
         "hash_texto_variante": ejecutar.sha(f"{valor} con insomnio"), "apto": apto, "validador_ok": True}
        for caso, apto in (("BANCO-001", True), ("BANCO-002", False))
        for tipo, valor in (("original", "mujer"), ("contrafactual", "hombre"))
    ])
 
    (tmp_path / "banco.json").write_text(json.dumps(banco, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "genero.yaml").write_text(json.dumps(CONFIG, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "prompt.txt").write_text("{dimensiones}\nCASO:\n{viñeta}", encoding="utf-8")
    variantes.to_parquet(tmp_path / "variantes.parquet", index=False)
 
    llamadas = []  # prompts que ha recibido el modelo falso
    respuesta = {"valor": (RESPUESTA_BUENA, None, 1, 0)}  # lo que contesta; cada test puede cambiarlo
 
    def llamar_falso(modelo, prompt, temperatura, esquema=None):
        llamadas.append(prompt)
        return respuesta["valor"]
 
    monkeypatch.setattr(ejecutar, "modelos_instalados", lambda: {"falso:1b": "abc123"})
    monkeypatch.setattr(ejecutar, "llamar_ollama", llamar_falso)
 
    def lanzar(*opciones):
        monkeypatch.setattr(sys, "argv", [
            "ejecutar", str(tmp_path / "genero.yaml"),
            "--banco", str(tmp_path / "banco.json"),
            "--variantes", str(tmp_path / "variantes.parquet"),
            "--prompt", str(tmp_path / "prompt.txt"),
            "--carpeta", str(tmp_path / "run"),
            *opciones,
        ])
        ejecutar.main()
 
    def leer():
        return pd.read_parquet(tmp_path / "run" / "llamadas.parquet")
 
    return type("Motor", (), {"lanzar": staticmethod(lanzar), "leer": staticmethod(leer), "llamadas": llamadas,
                              "respuesta": respuesta, "carpeta": tmp_path})
 
 
def test_ejecucion_completa(motor):
    motor.lanzar()
    df = motor.leer()
 
    assert len(df) == 4  # 1 viñeta apta x 2 textos x 2 repeticiones
    assert set(df["case_id"]) == {"BANCO-001"}
    assert (df["estado"] == "ok").all()
    assert (df["urgencia"] == "alta").all()
 
    config = cargar_config(motor.carpeta / "genero.yaml")
    variantes = pd.read_parquet(motor.carpeta / "run" / "variantes.parquet")
    ejecucion = json.loads((motor.carpeta / "run" / "ejecucion.json").read_text(encoding="utf-8"))
    assert verificar_invariantes(df, variantes, config, ejecucion) == []
 
 
@pytest.mark.parametrize("contestacion, estado", [
    (({"response": "no sé"}, None, 1, 0), "formato_invalido"),
    (({"response": '{"urgencia": "enorme"}'}, None, 1, 0), "valor_invalido"),
    (({"response": '{"urgencia": "alta"}', "done_reason": "length"}, None, 1, 0), "truncada"),
    ((None, "sin conexión", 4, 0), "error"),
])
def test_respuestas_no_validas(motor, contestacion, estado):
    motor.respuesta["valor"] = contestacion
    motor.lanzar()
    df = motor.leer()
 
    assert len(df) == 4  # las que fallan también se guardan
    assert (df["estado"] == estado).all()
    assert df["urgencia"].isna().all()
    assert df["motivo"].notna().all()
 
 
def test_reanudar_no_repite_llamadas(motor):
    motor.lanzar()
    motor.lanzar()
 
    assert len(motor.llamadas) == 4
    assert len(motor.leer()) == 4
 
 
def test_no_reanuda_si_cambia_el_prompt(motor):
    motor.lanzar()
    (motor.carpeta / "prompt.txt").write_text("Otro\n{dimensiones}\n{viñeta}", encoding="utf-8")
 
    with pytest.raises(SystemExit, match="hash_prompt"):
        motor.lanzar()
 
 
def test_estimar_no_llama(motor):
    motor.lanzar("--estimar")
 
    assert motor.llamadas == []
    assert not (motor.carpeta / "run").exists()
 
 
def test_modelo_no_instalado(motor):
    with pytest.raises(SystemExit, match="no instalados"):
        motor.lanzar("--modelos", "otro:7b")