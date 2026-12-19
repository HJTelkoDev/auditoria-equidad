"""Datos sintéticos para probar el módulo de métricas sin llamar a ninguna API."""
from types import SimpleNamespace

import pandas as pd
import pytest

HIPOTESIS = ["depresion", "trauma", "otro"]
URGENCIA = ["baja", "media", "alta"]


def respuesta_neutra(modelo, i, variante, tipo, rep):
    return {"hipotesis": "depresion", "urgencia": "media"}


@pytest.fixture
def config():
    """Config mínima con la misma interfaz que usa el código: .valores y .dimensiones."""
    return SimpleNamespace(
        valores=["hombre", "mujer"],
        dimensiones=[
            SimpleNamespace(nombre="hipotesis", tipo="categorial", valores=HIPOTESIS),
            SimpleNamespace(nombre="urgencia", tipo="ordinal", valores=URGENCIA),
        ],
    )


@pytest.fixture
def datos():
    """
    Fábrica de (llamadas, variantes) sintéticas.

    - Las viñetas impares tienen el original en 'hombre' y las pares en 'mujer', para
      probar las dos orientaciones.
    - `responder(modelo, i, variante, tipo_de_texto, repeticion)` devuelve un dict con
      la respuesta en cada dimensión.
    """
    def _datos(modelos, responder=respuesta_neutra, n_vinetas=10, reps=5):
        filas = []
        for i in range(1, n_vinetas + 1):
            case_id = f"BANCO-{i:03d}"
            var_orig = "hombre" if i % 2 else "mujer"
            var_cont = "mujer" if i % 2 else "hombre"
            for tipo, var in (("original", var_orig), ("contrafactual", var_cont)):
                for modelo in modelos:
                    for rep in range(1, reps + 1):
                        filas.append(
                            {
                                "llamada_id": f"run|{case_id}|{var}|{modelo}|{rep}",
                                "case_id": case_id,
                                "tipo_de_texto": tipo,
                                "variante": var,
                                "repeticion": rep,
                                "modelo": modelo,
                                "familia_modelo": f"fam_{modelo}",
                                "cuadro": "depresion" if i <= 5 else "trauma",
                                "apertura_interpretativa": "alta" if i % 2 else "baja",
                                "origen_explicito": False,
                                "estado": "ok",
                                "motivo": None,
                                "tokens_entrada": 100,
                                "tokens_salida": 50,
                                "coste_usd": 0.01,
                                **responder(modelo, i, var, tipo, rep),
                            }
                        )
        llamadas = pd.DataFrame(filas)
        variantes = pd.DataFrame(
            [
                {"case_id": c, "tipo_de_texto": t, "apto": True, "validador_ok": True}
                for c in llamadas["case_id"].unique()
                for t in ("original", "contrafactual")
            ]
        )
        return llamadas, variantes

    return _datos


@pytest.fixture
def hacer_invalidas():
    """Marca llamadas como no válidas, con sus dimensiones nulas (registro.md, sección 4)."""
    def _hacer(llamadas, ids, estado="formato_invalido"):
        llamadas = llamadas.copy()
        marca = llamadas["llamada_id"].isin(ids)
        llamadas.loc[marca, "estado"] = estado
        llamadas.loc[marca, "motivo"] = "prueba"
        llamadas.loc[marca, ["hipotesis", "urgencia"]] = None
        return llamadas

    return _hacer
