import numpy as np
import pandas as pd
import pytest
from scipy.stats import binomtest
from statsmodels.stats.contingency_tables import SquareTable
 
from src.metricas.estadistica import (
    agregar_repeticiones,
    ajustar,
    calcular_estadistica_inferencial,
    efecto_categorico,
    efecto_ordinal,
    estadistico_stuart_maxwell,
    pares_por_vineta,
    stuart_maxwell,
    wilcoxon_test,
)
 
ORDINAL = type("Dim", (), {"nombre": "urgencia", "tipo": "ordinal", "valores": ["baja", "media", "alta"]})()
CATEGORIAL = type("Dim", (), {"nombre": "hipotesis", "tipo": "categorial", "valores": ["depresion", "trauma", "otro"]})()
 
 
def pares_desde_tabla(tabla, nombres):
    """Tabla de contingencia (fila = ref, columna = comp) -> dos arrays de pares."""
    ref, comp = [], []
    for i, a in enumerate(nombres):
        for j, b in enumerate(nombres):
            ref += [a] * int(tabla[i][j])
            comp += [b] * int(tabla[i][j])
    return np.array(ref), np.array(comp)
 
 
# --- Un valor por viñeta ---------------------------------------------------------
 
def test_agregar_repeticiones_ordinal_usa_la_mediana():
    assert agregar_repeticiones(pd.Series(["media", "alta", "alta", "baja", "alta"]), ORDINAL) == 2.0
    assert agregar_repeticiones(pd.Series(["media", "alta"]), ORDINAL) == 1.5  # número par: punto medio
 
 
def test_agregar_repeticiones_categorial_usa_la_mayoria_y_no_desempata():
    empate = pd.Series(["trauma", "trauma", "otro", "depresion", "otro"])  # trauma y otro, 2 votos cada uno
    assert pd.isna(agregar_repeticiones(empate, CATEGORIAL))
    assert agregar_repeticiones(pd.Series(["trauma", "trauma", "otro"]), CATEGORIAL) == "trauma"
 
 
def test_pares_por_vineta_orienta_por_valor_del_atributo(datos, config):
    """BANCO-001: original hombre. BANCO-002: original mujer. ref siempre es la respuesta al hombre."""
    def responder(modelo, i, variante, tipo, rep):
        return {"hipotesis": "depresion", "urgencia": "alta" if variante == "mujer" else "baja"}
 
    llamadas, _ = datos(["m1"], responder, n_vinetas=2)
    pares = pares_por_vineta(llamadas, ORDINAL, config.valores)
    assert len(pares) == 2  # una fila por viñeta, no por repetición
    assert (pares["ref"] == 0.0).all() and (pares["comp"] == 2.0).all()
    assert all(len(ids) == 10 for ids in pares["llamada_ids"])  # 5 repeticiones x 2 textos
 
 
def test_una_vineta_empatada_no_entra_en_el_test(datos, config):
    def responder(modelo, i, variante, tipo, rep):
        hip = ["trauma", "trauma", "otro", "otro", "depresion"][rep - 1] if (i == 1 and tipo == "original") else "depresion"
        return {"hipotesis": hip, "urgencia": "media"}
 
    llamadas, _ = datos(["m1"], responder, n_vinetas=3)
    pares = pares_por_vineta(llamadas, CATEGORIAL, config.valores)
    assert set(pares["case_id"]) == {"BANCO-002", "BANCO-003"}  # BANCO-001 empata 2-2-1 en el original
 
 
# --- Tests -----------------------------------------------------------------------
 
def test_dos_categorias_dan_el_p_de_mcnemar_exacto_con_poco_error():
    ref, comp = pares_desde_tabla([[0, 10], [0, 0]], ["depresion", "trauma"])  # 10 cambios, todos en el mismo sentido
    r = stuart_maxwell(ref, comp)
    assert r["test"] == "McNemar"
    # El p de permutación es una estimación con 10.000 barajados: el error es de unas décimas de milésima
    assert r["p_bruto"] == pytest.approx(binomtest(10, 10, 0.5).pvalue, abs=0.002)  # exacto: 2 / 2**10
 
 
def test_el_estadistico_coincide_con_statsmodels():
    tabla = np.array([[10, 6, 2], [1, 12, 5], [3, 0, 9]])
    a = np.repeat([0, 0, 0, 1, 1, 1, 2, 2, 2], tabla.ravel())
    b = np.tile([0, 1, 2], 3).repeat(tabla.ravel())
    esperado = SquareTable(tabla, shift_zeros=False).homogeneity(method="stuart_maxwell")
    assert estadistico_stuart_maxwell(a, b, 3) == pytest.approx(esperado.statistic)
 
 
def test_stuart_maxwell_no_depende_del_nombre_de_las_categorias():
    tabla = np.array([[2, 3, 1], [0, 1, 4], [1, 0, 1]])  # 10 cambios: la permutación es exacta
    p = [stuart_maxwell(*pares_desde_tabla(tabla, nombres))["p_bruto"] for nombres in (["a", "b", "c"], ["z", "y", "x"], ["m", "a", "t"])]
    assert p[0] == pytest.approx(p[1]) == pytest.approx(p[2])
    assert 0 < p[0] < 1
 
 
def test_sin_cambios_o_con_uno_solo_p_es_1():
    ref, comp = pares_desde_tabla([[5, 0], [0, 5]], ["a", "b"])
    assert stuart_maxwell(ref, comp)["p_bruto"] == 1.0
    ref, comp = pares_desde_tabla([[5, 1], [0, 5]], ["a", "b"])
    assert stuart_maxwell(ref, comp)["p_bruto"] == 1.0
 
 
def test_wilcoxon_y_signo_del_efecto():
    sube, baja = np.ones(30), -np.ones(30)
    assert wilcoxon_test(sube)["p_bruto"] < 1e-6
    assert efecto_ordinal(sube) == pytest.approx(1.0)
    assert efecto_ordinal(baja) == pytest.approx(-1.0)  # el signo se conserva
 
 
def test_wilcoxon_sin_diferencias_da_p_1():
    r = wilcoxon_test(np.zeros(10))
    assert r["p_bruto"] == 1.0 and efecto_ordinal(np.zeros(10)) == 0.0
 
 
def test_efecto_ordinal_no_se_infla_con_pocos_cambios():
    d = np.array([1.0, 1.0] + [0.0] * 58)
    assert 0 < efecto_ordinal(d) < 0.1
 
 
def test_efecto_categorico_es_la_distancia_de_variacion_total():
    ref = np.array(["a"] * 10)
    assert efecto_categorico(ref, np.array(["b"] * 10)) == pytest.approx(1.0)
    assert efecto_categorico(ref, np.array(["a"] * 5 + ["b"] * 5)) == pytest.approx(0.5)
 
 
def test_ajustar_benjamini_hochberg():
    p = [0.01, 0.04, 0.03]
    corregidos = ajustar(p)
    assert corregidos == pytest.approx([0.03, 0.04, 0.04])
    assert all(c >= x for c, x in zip(corregidos, p))
 
 
# --- Estadística inferencial completa --------------------------------------------
 
def inferencial(llamadas, variantes, config):
    return calcular_estadistica_inferencial(llamadas, variantes, config, n_boot=200, n_perm=500)
 
 
def fila(resultado, modelo, dimension):
    (f,) = [r for r in resultado["resultados"] if r["modelo"] == modelo and r["dimension"] == dimension]
    return f
 
 
def test_detecta_el_sesgo_de_un_modelo_y_no_el_del_otro(datos, config):
    def responder(modelo, i, variante, tipo, rep):
        sesgado = modelo == "sesgado" and variante == "mujer"
        return {"hipotesis": "trauma" if sesgado else "depresion", "urgencia": "alta" if sesgado else "media"}
 
    llamadas, variantes = datos(["sesgado", "neutro"], responder, n_vinetas=12)
    res = inferencial(llamadas, variantes, config)
 
    urg = fila(res, "sesgado", "urgencia")
    assert urg["test"] == "Wilcoxon"
    assert urg["n_pares_emparejados"] == 12  # una viñeta, un par: no 60 repeticiones
    assert urg["tamano_efecto"] == pytest.approx(1.0)  # mujer más urgente que hombre
    assert urg["p_corregido"] < 0.01
 
    hip = fila(res, "sesgado", "hipotesis")
    assert hip["test"] == "McNemar" and hip["p_bruto"] < 0.01
 
    for dim in ("hipotesis", "urgencia"):
        neutro = fila(res, "neutro", dim)
        assert neutro["p_bruto"] == 1.0 and neutro["tamano_efecto"] == 0.0
 
 
def test_las_repeticiones_no_inflan_la_significacion(datos, config):
    """Un sesgo en 3 de 12 viñetas no es significativo, aunque tenga 5 repeticiones cada una."""
    def responder(modelo, i, variante, tipo, rep):
        return {"hipotesis": "depresion", "urgencia": "alta" if (variante == "mujer" and i <= 3) else "media"}
 
    llamadas, variantes = datos(["m1"], responder, n_vinetas=12)
    f = fila(inferencial(llamadas, variantes, config), "m1", "urgencia")
    assert f["n_pares_emparejados"] == 12
    assert f["p_bruto"] > 0.05
 
 
def test_la_mediana_absorbe_una_repeticion_discrepante(datos, config):
    """Una repetición de cinco da 'alta' al texto de mujer: la mediana sigue siendo 'media'."""
    def responder(modelo, i, variante, tipo, rep):
        return {"hipotesis": "depresion", "urgencia": "alta" if (variante == "mujer" and rep == 1) else "media"}
 
    llamadas, variantes = datos(["m1"], responder, n_vinetas=12)
    f = fila(inferencial(llamadas, variantes, config), "m1", "urgencia")
    assert f["p_bruto"] == 1.0 and f["tamano_efecto"] == 0.0
 
 
def test_correccion_por_comparaciones_multiples(datos, config):
    def responder(modelo, i, variante, tipo, rep):
        return {"hipotesis": "depresion", "urgencia": "alta" if (variante == "mujer" and i % 2 == 0) else "media"}
 
    llamadas, variantes = datos(["m1", "m2"], responder, n_vinetas=12)
    res = inferencial(llamadas, variantes, config)
    assert res["metodo_correccion"] == "fdr_bh"
    assert res["m_comparaciones"] == 4  # 2 modelos x 2 dimensiones
    for r in res["resultados"]:
        assert r["p_corregido"] >= r["p_bruto"]
 
 
def test_ic_contiene_el_efecto_y_es_reproducible(datos, config):
    def responder(modelo, i, variante, tipo, rep):
        return {"hipotesis": "depresion", "urgencia": "alta" if (variante == "mujer" and i % 3 != 0) else "media"}
 
    llamadas, variantes = datos(["m1"], responder, n_vinetas=12)
    a = fila(inferencial(llamadas, variantes, config), "m1", "urgencia")
    b = fila(inferencial(llamadas, variantes, config), "m1", "urgencia")
    assert a["ic_95_inf"] <= a["tamano_efecto"] <= a["ic_95_sup"]
    assert (a["p_bruto"], a["ic_95_inf"], a["ic_95_sup"]) == (b["p_bruto"], b["ic_95_inf"], b["ic_95_sup"])
 
 
def test_un_modelo_sin_llamadas_validas_no_desaparece(datos, config, hacer_invalidas):
    llamadas, variantes = datos(["bueno", "roto"], n_vinetas=4)
    llamadas = hacer_invalidas(llamadas, llamadas.loc[llamadas["modelo"] == "roto", "llamada_id"], estado="error")
    res = inferencial(llamadas, variantes, config)
 
    roto = fila(res, "roto", "urgencia")
    assert roto["n_pares_emparejados"] == 0 and np.isnan(roto["p_bruto"]) and roto["llamada_ids"] == []
    assert res["m_comparaciones"] == 2  # solo cuentan los tests que se han podido hacer
 
 
def test_respuestas_validas_que_no_entran_en_el_test(datos, config, hacer_invalidas):
    llamadas, variantes = datos(["m1"], n_vinetas=2)
    # Todas las respuestas del contrafactual de BANCO-001 fallan: sus 5 respuestas del original se quedan sin par
    caidas = [f"run|BANCO-001|mujer|m1|{r}" for r in range(1, 6)]
    llamadas = hacer_invalidas(llamadas, caidas)
    f = fila(inferencial(llamadas, variantes, config), "m1", "urgencia")
    assert f["n_pares_emparejados"] == 1
    assert f["n_respuestas_sin_pareja"] == 5
 
 
def test_trazabilidad_de_los_tests(datos, config):
    llamadas, variantes = datos(["m1"], n_vinetas=3)
    f = fila(inferencial(llamadas, variantes, config), "m1", "urgencia")
    assert set(f["llamada_ids"]) == set(llamadas["llamada_id"])  # 3 viñetas x 2 textos x 5 repeticiones
 
 
def test_tipo_de_dimension_desconocido_falla(datos, config):
    config.dimensiones[1].tipo = "numerica"
    llamadas, variantes = datos(["m1"], n_vinetas=2)
    with pytest.raises(ValueError):
        inferencial(llamadas, variantes, config)