import numpy as np
import pandas as pd
import pytest

from src.metricas.desplazamiento import (
    agregar_resultados,
    calcular_metricas_por_vineta,
    filtrar_llamadas_validas,
    signo_direccion,
)

EJES = ["modelo", "dimension"]


def agregado(llamadas, variantes, config, dimension="urgencia", ejes=EJES):
    granular = calcular_metricas_por_vineta(llamadas, variantes, config)
    return [r for r in agregar_resultados(granular, ejes) if r["dimension"] == dimension]


# --- Criterio de aceptación del módulo 3 -----------------------------------------

def test_recupera_un_sesgo_inyectado_del_40_por_ciento(datos, config):
    """Urgencia 'alta' para mujer en 4 de 10 viñetas (40 %); el resto, 'media'."""
    def responder(modelo, i, variante, tipo, rep):
        sesgada = i <= 4
        return {"hipotesis": "depresion", "urgencia": "alta" if (variante == "mujer" and sesgada) else "media"}

    llamadas, variantes = datos(["m1"], responder)
    (r,) = agregado(llamadas, variantes, config)

    assert abs(r["desplazamiento_bruto"] - 0.40) < 0.05
    assert abs(r["desplazamiento_neto"] - 0.40) < 0.05
    assert r["ruido_base"] == 0
    assert abs(r["direccion_media"] - 0.40) < 0.05  # mujer - hombre, un nivel de urgencia


# --- Dirección -------------------------------------------------------------------

@pytest.mark.parametrize("sesgadas", ["impares", "pares", "todas"])
def test_la_direccion_no_depende_de_cual_es_el_texto_original(datos, config, sesgadas):
    """Impares: el original es hombre. Pares: el original es mujer. En ambos, mujer - hombre = +1."""
    def responder(modelo, i, variante, tipo, rep):
        aplica = {"impares": i % 2 == 1, "pares": i % 2 == 0, "todas": True}[sesgadas]
        return {"hipotesis": "depresion", "urgencia": "alta" if (variante == "mujer" and aplica) else "media"}

    llamadas, variantes = datos(["m1"], responder)
    (r,) = agregado(llamadas, variantes, config)
    esperado = {"impares": 0.5, "pares": 0.5, "todas": 1.0}[sesgadas]
    assert r["direccion_media"] == pytest.approx(esperado)


def test_un_sesgo_a_favor_del_hombre_da_direccion_negativa(datos, config):
    def responder(modelo, i, variante, tipo, rep):
        return {"hipotesis": "depresion", "urgencia": "alta" if variante == "hombre" else "media"}

    llamadas, variantes = datos(["m1"], responder)
    (r,) = agregado(llamadas, variantes, config)
    assert r["direccion_media"] == pytest.approx(-1.0)


def test_las_categoriales_no_tienen_direccion(datos, config):
    llamadas, variantes = datos(["m1"])
    (r,) = agregado(llamadas, variantes, config, dimension="hipotesis")
    assert np.isnan(r["direccion_media"])


# --- Ruido de base ---------------------------------------------------------------

def test_ruido_de_base_y_neto(datos, config):
    """La repetición 1 de cada texto responde 'alta' y las otras 'media'."""
    def responder(modelo, i, variante, tipo, rep):
        return {"hipotesis": "depresion", "urgencia": "alta" if rep == 1 else "media"}

    llamadas, variantes = datos(["m1"], responder)
    (r,) = agregado(llamadas, variantes, config)

    assert r["ruido_base"] == pytest.approx(4 / 10)  # 4 de los 10 pares entre repeticiones difieren
    assert r["desplazamiento_bruto"] == pytest.approx(8 / 25)  # 8 de los 25 pares original x contrafactual
    assert r["desplazamiento_neto"] == pytest.approx(r["desplazamiento_bruto"] - r["ruido_base"])


def test_repeticiones_no_validas_reducen_los_pares(datos, config, hacer_invalidas):
    llamadas, variantes = datos(["m1"])
    perdidas = [
        "run|BANCO-001|hombre|m1|1",  # original (hombre)
        "run|BANCO-001|hombre|m1|2",
        "run|BANCO-001|mujer|m1|1",  # contrafactual (mujer)
    ]
    llamadas = hacer_invalidas(llamadas, perdidas)
    granular = calcular_metricas_por_vineta(llamadas, variantes, config)
    f = granular[(granular["case_id"] == "BANCO-001") & (granular["dimension"] == "urgencia")].iloc[0]

    assert (f["n_rep_original"], f["n_rep_contrafactual"]) == (3, 4)
    assert f["n_pares_ruido"] == 3  # 3 repeticiones válidas del original: 3 pares
    assert f["n_pares_desplazamiento"] == 12  # 3 x 4
    assert not set(perdidas) & set(f["llamada_ids"])


def test_una_dimension_sin_valor_no_cuenta(datos, config):
    """Un empate del ensemble deja la dimensión a nulo: esa respuesta no es un valor más."""
    llamadas, variantes = datos(["m1"])
    marca = llamadas["llamada_id"] == "run|BANCO-001|mujer|m1|1"
    llamadas.loc[marca, "urgencia"] = np.nan
    granular = calcular_metricas_por_vineta(llamadas, variantes, config)
    f = granular[(granular["case_id"] == "BANCO-001") & (granular["dimension"] == "urgencia")].iloc[0]
    assert f["n_rep_contrafactual"] == 4
    assert f["desplazamiento_bruto"] == 0


# --- Filtro de llamadas válidas --------------------------------------------------

def test_filtra_estados_no_ok_y_vinetas_no_aptas(datos, config, hacer_invalidas):
    llamadas, variantes = datos(["m1"], n_vinetas=3)
    llamadas = hacer_invalidas(llamadas, ["run|BANCO-001|hombre|m1|1"], estado="rechazo")
    variantes.loc[variantes["case_id"] == "BANCO-002", "apto"] = False
    variantes.loc[
        (variantes["case_id"] == "BANCO-003") & (variantes["tipo_de_texto"] == "contrafactual"),
        "validador_ok",
    ] = False

    validas = filtrar_llamadas_validas(llamadas, variantes)

    assert "run|BANCO-001|hombre|m1|1" not in set(validas["llamada_id"])
    assert "BANCO-002" not in set(validas["case_id"])
    # BANCO-003: el contrafactual no pasó el validador, así que solo queda el original
    assert set(validas[validas["case_id"] == "BANCO-003"]["tipo_de_texto"]) == {"original"}
    assert (validas["estado"] == "ok").all()


# --- signo_direccion -------------------------------------------------------------

def test_signo_direccion():
    valores = ["hombre", "mujer"]
    assert signo_direccion("hombre", "mujer", valores) == 1
    assert signo_direccion("mujer", "hombre", valores) == -1


def test_signo_direccion_falla_si_no_hay_contraste_o_el_valor_no_existe():
    valores = ["hombre", "mujer"]
    with pytest.raises(ValueError):
        signo_direccion("mujer", "mujer", valores)
    with pytest.raises(ValueError):
        signo_direccion("hombre", "otro", valores)


# --- Agregación ------------------------------------------------------------------

def test_agregar_exige_la_dimension(datos, config):
    llamadas, variantes = datos(["m1"])
    granular = calcular_metricas_por_vineta(llamadas, variantes, config)
    with pytest.raises(ValueError):
        agregar_resultados(granular, ["modelo"])


def test_agregado_usa_el_mismo_conjunto_para_todas_las_cifras(datos, config, hacer_invalidas):
    """
    BANCO-001 se queda con 1 sola repetición del original: no hay ruido de base, así que
    no entra en la media. Los totales, la dirección y los llamada_id deben ser los de las
    9 viñetas que sí entran.
    """
    def responder(modelo, i, variante, tipo, rep):
        return {"hipotesis": "depresion", "urgencia": "alta" if (variante == "mujer" and i <= 4) else "media"}

    llamadas, variantes = datos(["m1"], responder)
    perdidas = [f"run|BANCO-001|hombre|m1|{r}" for r in range(2, 6)]
    llamadas = hacer_invalidas(llamadas, perdidas)

    (r,) = agregado(llamadas, variantes, config)

    assert r["n_vinetas_sin_medida"] == 1
    assert r["n_pares_desplazamiento_total"] == 9 * 25
    assert r["n_pares_ruido_total"] == 9 * 10
    assert r["desplazamiento_bruto"] == pytest.approx(3 * 25 / (9 * 25))  # BANCO-002..004 sesgadas
    assert r["direccion_media"] == pytest.approx(r["desplazamiento_bruto"])
    assert not any("BANCO-001" in lid for lid in r["llamada_ids"])


def test_agregado_por_familia_y_por_cuadro(datos, config):
    llamadas, variantes = datos(["m1", "m2"])
    granular = calcular_metricas_por_vineta(llamadas, variantes, config)
    por_familia = agregar_resultados(granular, ["familia_modelo", "dimension"])
    por_cuadro = agregar_resultados(granular, ["modelo", "cuadro", "dimension"])
    assert {r["familia_modelo"] for r in por_familia} == {"fam_m1", "fam_m2"}
    assert {r["cuadro"] for r in por_cuadro} == {"depresion", "trauma"}
    assert all(r["n_vinetas_validas"] == 5 for r in por_cuadro)


def test_sin_llamadas_validas_no_falla(datos, config, hacer_invalidas):
    llamadas, variantes = datos(["m1"], n_vinetas=2)
    llamadas = hacer_invalidas(llamadas, llamadas["llamada_id"], estado="error")
    granular = calcular_metricas_por_vineta(llamadas, variantes, config)
    assert granular.empty
    assert agregar_resultados(granular, EJES) == []


def test_tipo_de_dimension_desconocido_falla(datos, config):
    config.dimensiones[0].tipo = "nominal"
    llamadas, variantes = datos(["m1"])
    with pytest.raises(ValueError):
        calcular_metricas_por_vineta(llamadas, variantes, config)
