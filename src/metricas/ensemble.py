from typing import Any

import numpy as np
import pandas as pd

from src.generador.esquema import Config
from src.metricas.desplazamiento import (agregar_resultados, calcular_metricas_por_vineta, filtrar_llamadas_validas,)

MODELO_ENSEMBLE = "ensemble"
MIN_MODELOS = 2
METRICA = "desplazamiento_neto"  # descuenta el ruido de base, que un ensemble reduce al promediar
CLAVE_CELDA = ["case_id", "tipo_de_texto", "repeticion"]
COLUMNAS_BASE = [
    "llamada_id", "case_id", "tipo_de_texto", "variante", "repeticion", "modelo",
    "familia_modelo", "cuadro", "apertura_interpretativa", "origen_explicito", "estado",
]

def ganador(respuestas: pd.Series) -> Any:
    cuentas = respuestas.value_counts()
    primeros = cuentas[cuentas == cuentas.max()]
    return primeros.index[0] if len(primeros) == 1 else np.nan

def votar( df_validas: pd.DataFrame, config: Config, n_modelos: int,) -> tuple[pd.DataFrame, dict[str, list[str]], dict[str, int]]:
    min_votantes = n_modelos

    nombres_dim = [d.nombre for d in config.dimensiones]
    filas: list[dict[str, Any]] = []
    origen: dict[str, list[str]] = {}
    n_celdas = n_pocos = 0

    for (case_id, tipo, repeticion), celda in df_validas.groupby(CLAVE_CELDA):
        n_celdas += 1
        if len(celda) < min_votantes:
            n_pocos += 1
            continue

        if celda["variante"].nunique() != 1:
            raise ValueError(f"{case_id} {tipo}: los modelos recibieron valores distintos del atributo")

        llamada_id = f"{MODELO_ENSEMBLE}|{case_id}|{tipo}|{repeticion}"
        fila = {
            "llamada_id": llamada_id,
            "case_id": case_id,
            "tipo_de_texto": tipo,
            "variante": celda["variante"].iloc[0],
            "repeticion": repeticion,
            "modelo": MODELO_ENSEMBLE,
            "familia_modelo": MODELO_ENSEMBLE,
            "cuadro": celda["cuadro"].iloc[0],
            "apertura_interpretativa": celda["apertura_interpretativa"].iloc[0],
            "origen_explicito": celda["origen_explicito"].iloc[0],
            "estado": "ok",
        }

        for nombre in nombres_dim:
            fila[nombre] = ganador(celda[nombre])
        filas.append(fila)
        origen[llamada_id] = celda["llamada_id"].tolist()

    df_ens = pd.DataFrame(filas, columns=COLUMNAS_BASE + nombres_dim)
    return df_ens, origen, {"celdas_totales": n_celdas, "celdas_pocos_votantes": n_pocos}
    
def calcular_ensemble(df_llamadas: pd.DataFrame, df_variantes: pd.DataFrame, config: Config,) -> dict[str, Any]:
    n_modelos = int(df_llamadas["modelo"].nunique())
    if n_modelos < MIN_MODELOS:
        raise ValueError(f"El ensemble necesita al menos {MIN_MODELOS} modelos; hay {n_modelos}")

    df_validas = filtrar_llamadas_validas(df_llamadas, df_variantes)
    df_ens, origen, recuento = votar(df_validas, config, n_modelos)

    ejes = ["modelo", "dimension"]
    individuales = agregar_resultados(calcular_metricas_por_vineta(df_llamadas, df_variantes, config), ejes)
    del_ensemble = agregar_resultados(calcular_metricas_por_vineta(df_ens, df_variantes, config), ejes)

    comparacion: list[dict[str,Any]] = []
    for dim in config.dimensiones:
        r_ens = next((r for r in del_ensemble if r["dimension"] == dim.nombre), None)
        r_ind = [r for r in individuales if r["dimension"] == dim.nombre]
        valores = {r["modelo"]: r[METRICA] for r in r_ind if not np.isnan(r[METRICA])}

        valor_ens = r_ens[METRICA] if r_ens else np.nan
        if valores:
            mejor = min(sorted(valores), key=valores.get)
            valor_mejor = valores[mejor]
            media = float(np.mean(list(valores.values())))

        # Trazabilidad: las llamadas que votaron y las de los individuales usados
        ids_votantes = [lid for eid in (r_ens["llamada_ids"] if r_ens else []) for lid in origen[eid]]
        ids_individuales = [lid for r in r_ind for lid in r["llamada_ids"]]

        comparacion.append(
            {
                "dimension": dim.nombre,
                "tipo_dimension": dim.tipo,
                "metrica": METRICA,
                "n_modelos": n_modelos,
                "ensemble": valor_ens,
                "mejor_individual": mejor,
                "valor_mejor_individual": valor_mejor,
                "media_individuales": media,
                "dif_vs_mejor": valor_ens - valor_mejor,
                "dif_vs_media": valor_ens - media,
                "ensemble_direccion_media": r_ens["direccion_media"] if r_ens else np.nan,
                "ensemble_n_vinetas": r_ens["n_vinetas_validas"] if r_ens else 0,
                "ensemble_n_pares_desplazamiento": r_ens["n_pares_desplazamiento_total"] if r_ens else 0,
                "n_empates": int(df_ens[dim.nombre].isna().sum()),
                "llamada_ids": list(dict.fromkeys(ids_votantes + ids_individuales)),
            }
        )    

    return {
        "n_modelos": n_modelos,
        "min_votantes": n_modelos,
        "celdas_totales": recuento["celdas_totales"],
        "celdas_pocos_votantes": recuento["celdas_pocos_votantes"],
        "comparacion": comparacion,
        "llamadas_ensemble": df_ens,
        "origen": origen,
    }


