import warnings
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import binomtest, chi2, rankdata, wilcoxon
from statsmodels.stats.multitest import multipletests

from src.generador.esquema import Config
from src.metricas.desplazamiento import TIPOS_DIMENSION, filtrar_llamadas_validas, signo_direccion


PERMUTACIONES = 10000
REMUESTREOS = 2000
SEMILLA = 42


def agregar_repeticiones(respuestas: pd.Series, dimension) -> float | str:

    if dimension.tipo == "ordinal":
        codigos = respuestas.map({v: i for i, v in enumerate(dimension.valores)})
        return float(codigos.median())
    
    cuentas = respuestas.value_counts()
    if (cuentas == cuentas.max()).sum() > 1:
        return np.nan  # empate: la viñeta no entra en esta dimensión

    return cuentas.idxmax()

def pares_por_vineta(llamadas_modelo: pd.DataFrame, dimension, valores_atributo: list) -> pd.DataFrame:

    filas = []
    for case_id, grupo in llamadas_modelo.groupby("case_id"):
        original = grupo[grupo["tipo_de_texto"] == "original"]
        contrafactual = grupo[grupo["tipo_de_texto"] == "contrafactual"]

        if original.empty or contrafactual.empty:
            continue

        valor_original = agregar_repeticiones(original[dimension.nombre], dimension)
        valor_contrafactual = agregar_repeticiones(contrafactual[dimension.nombre], dimension)
        if pd.isna(valor_original) or pd.isna(valor_contrafactual):
            continue  # empate: la viñeta no entra en esta dimensión

        signo = signo_direccion(original["variante"].iloc[0], contrafactual["variante"].iloc[0], valores_atributo)
        if signo == 1:
            ref, comp = valor_original, valor_contrafactual
        else:
            ref, comp = valor_contrafactual, valor_original
 
        filas.append(
            {
                "case_id": case_id,
                "ref": ref,
                "comp": comp,
                "llamada_ids": original["llamada_id"].tolist() + contrafactual["llamada_id"].tolist(),
            }
        )
    return pd.DataFrame(filas, columns=["case_id", "ref", "comp", "llamada_ids"])


def wilcoxon_test (d: np.ndarray) -> dict[str, Any]:

    if np.all(d == 0):
        return {"test": "Wilcoxon", "estadistico": 0.0, "p_bruto": 1.0}
    
    with warnings.catch_warnings():
        # scipy avisa cuando hay empates o ceros
        warnings.simplefilter("ignore")
        resultado = wilcoxon(d)
    return {"test": "Wilcoxon", "estadistico": float(resultado.statistic), "p_bruto": float(resultado.pvalue)}


def estadistico_stuart_maxwell (a:np.ndarray, b: np.ndarray, k: int) -> float:

    tabla = np.zeros((k, k))
    for x, y in zip(a, b):
        tabla[x, y] += 1

    filas = tabla.sum(axis=1)
    columnas = tabla.sum(axis=0)
    d= filas - columnas

    v = -(tabla + tabla.T)
    for i in range(k):
        v[i][i] = filas[i] + columnas[i] - 2 * tabla[i][i]

    return float(d @ np.linalg.pinv(v) @ d)

def stuart_maxwell(ref: np.ndarray, comp: np.ndarray, n_perm: int = PERMUTACIONES) -> dict:
    categorias = sorted(set(ref) | set(comp))
    codigo = {c: i for i, c in enumerate(categorias)}
    a = np.array([codigo[x] for x in ref])
    b = np.array([codigo[x] for x in comp])
    k = len(categorias)

    nombre = "McNemar" if k == 2 else "Stuart-Maxwell"

    cambian = a != b
    a, b = a[cambian], b[cambian]
    if len(a) < 2:
        return {"test": nombre, "estadistico": 0.0, "p_bruto": 1.0}

    observado = estadistico_stuart_maxwell(a, b, k)

    rng = np.random.default_rng(SEMILLA)
    iguales_o_mayor = 0

    for _ in range(n_perm):
        intercambio = rng.random(len(a)) < 0.5
        a_nuevo = np.where(intercambio, b, a)
        b_nuevo = np.where(intercambio, a, b)
        if estadistico_stuart_maxwell(a_nuevo, b_nuevo, k) >= observado:
            iguales_o_mayor += 1

    p = (iguales_o_mayor + 1) / (n_perm + 1)
    return {"test": nombre, "estadistico": observado, "p_bruto": p}

def ajustar(p: list, metodo: str = "fdr_bh") -> list:
    
    p_corregidos = multipletests(p, method=metodo)[1]
    return [float(x) for x in p_corregidos]

def efecto_ordinal (d: np.ndarray) -> float:

    if len(d) == 0:
        return 0.0

    rangos = rankdata(np.abs(d))
    suma_positivos = rangos[d > 0].sum()
    suma_negativos = rangos[d < 0].sum()
    return float((suma_positivos - suma_negativos) / rangos.sum())

def efecto_categorico(ref: np.ndarray, comp: np.ndarray) -> float:

    p_ref = pd.Series(ref).value_counts(normalize=True)
    p_comp = pd.Series(comp).value_counts(normalize=True)
    diferencias = p_ref.sub(p_comp, fill_value=0)
    return float(0.5 * diferencias.abs().sum())

def intervalo_bootstrap(ref: np.ndarray, comp: np.ndarray, tipo: str, n_boot: int = REMUESTREOS) -> tuple[float, float]:

    n = len(ref)
    if n < 2:
        return np.nan, np.nan
 
    rng = np.random.default_rng(SEMILLA)
    efectos = []
    for _ in range(n_boot):
        elegidas = rng.integers(0, n, n)
        if tipo == "ordinal":
            efectos.append(efecto_ordinal(comp[elegidas] - ref[elegidas]))
        else:
            efectos.append(efecto_categorico(ref[elegidas], comp[elegidas]))
 
    inferior, superior = np.percentile(efectos, [2.5, 97.5])
    return float(inferior), float(superior)

def calcular_estadistica_inferencial(
    df_llamadas: pd.DataFrame,
    df_variantes: pd.DataFrame,
    config: Config,
    metodo_correccion: str = "fdr_bh",
    n_boot: int = REMUESTREOS,
    n_perm: int = PERMUTACIONES,
) -> dict:
    """
    Hace un test por cada modelo y dimensión y corrige los p entre todos ellos.
    Un modelo sin ninguna viñeta con par aparece con n_pares_emparejados = 0 y sin p:
    no desaparece en silencio.
    """
    for dim in config.dimensiones:
        if dim.tipo not in TIPOS_DIMENSION:
            raise ValueError(f"Dimensión {dim.nombre}: el tipo {dim.tipo} no es {TIPOS_DIMENSION}")
 
    df_validas = filtrar_llamadas_validas(df_llamadas, df_variantes)
    filas = []
 
    for modelo in sorted(df_llamadas["modelo"].unique()):
        llamadas_modelo = df_validas[df_validas["modelo"] == modelo]
 
        for dim in config.dimensiones:
            pares = pares_por_vineta(llamadas_modelo, dim, config.valores)
 
            ids = []
            for lista_ids in pares["llamada_ids"]:
                ids += lista_ids
 
            fila = {
                "modelo": modelo,
                "dimension": dim.nombre,
                "tipo_dimension": dim.tipo,
                "test": "Wilcoxon" if dim.tipo == "ordinal" else "McNemar/Stuart-Maxwell",
                "n_pares_emparejados": len(pares),  # viñetas con par
                "n_respuestas_sin_pareja": len(llamadas_modelo) - len(ids),  # respuestas válidas que no entran en el test
                "estadistico": np.nan,
                "p_bruto": np.nan,
                "p_corregido": np.nan,
                "tamano_efecto": np.nan,
                "ic_95_inf": np.nan,
                "ic_95_sup": np.nan,
                "llamada_ids": ids,
            }
 
            if len(pares) > 0:
                if dim.tipo == "ordinal":
                    ref = pares["ref"].to_numpy(dtype=float)
                    comp = pares["comp"].to_numpy(dtype=float)
                    resultado = wilcoxon_test(comp - ref)
                    fila["tamano_efecto"] = efecto_ordinal(comp - ref)
                else:
                    ref = pares["ref"].to_numpy()
                    comp = pares["comp"].to_numpy()
                    resultado = stuart_maxwell(ref, comp, n_perm)
                    fila["tamano_efecto"] = efecto_categorico(ref, comp)
 
                fila["test"] = resultado["test"]
                fila["estadistico"] = resultado["estadistico"]
                fila["p_bruto"] = resultado["p_bruto"]
                fila["ic_95_inf"], fila["ic_95_sup"] = intervalo_bootstrap(ref, comp, dim.tipo, n_boot)
 
            filas.append(fila)
 
    # Corrección por comparaciones múltiples, solo con los tests que se han podido hacer
    con_p = [fila for fila in filas if not np.isnan(fila["p_bruto"])]
    if len(con_p) > 0:
        p_corregidos = ajustar([fila["p_bruto"] for fila in con_p], metodo_correccion)
        for fila, p_corregido in zip(con_p, p_corregidos):
            fila["p_corregido"] = p_corregido
 
    return {"metodo_correccion": metodo_correccion, "m_comparaciones": len(con_p), "resultados": filas}