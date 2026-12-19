from itertools import combinations, product
from typing import Any

import numpy as np
import pandas as pd

from src.generador.esquema import Config


def filtrar_llamadas_validas(df_llamadas: pd.DataFrame, df_variantes: pd.DataFrame,) -> pd.DataFrame:
    """
    Filtra llamadas.parquet dejando solo:
    1. Filas con estado == 'ok'.
    2. Viñetas cuya entrada en variantes.parquet tenga apto == True y validador_ok != False.
    """
    variantes_aptas = df_variantes[(df_variantes["apto"] == True) & (df_variantes["validador_ok"].isna() | (df_variantes["validador_ok"] == True))][["case_id", "tipo_de_texto"]].drop_duplicates()

    df_validas = df_llamadas[df_llamadas["estado"] == "ok"].merge(variantes_aptas, on=["case_id", "tipo_de_texto"], how="inner",)
    
    return df_validas


def signo_direccion(variante_orig: str, variante_cont: str, valores: list) -> int:
    """
    Orienta las diferencias según el valor del atributo, no según cuál es el texto
    original. Devuelve +1 si el contrafactual tiene el valor posterior en `valores`
    y -1 si lo tiene el original. Con valores [hombre, mujer], dirección = mujer - hombre.
    """
    orden = [str(valor) for valor in valores]
    for valor in (variante_orig, variante_cont):
        if str(valor) not in orden:
            raise ValueError(f"Valor {valor} no está en el orden de la dimensión: {orden}")
    if str(variante_orig) == str(variante_cont):
        raise ValueError(f"variante_orig y variante_cont son iguales: {variante_orig}")

    return 1 if orden.index(str(variante_cont)) > orden.index(str(variante_orig)) else -1


def calcular_pares_vineta_dimension( grupo_vineta: pd.DataFrame, dimension: str, tipo_dimension: str, valores_atributo: list, mapa_ordinal: dict[str, int] | None = None, ) -> dict[str, Any]:
    """
    Calcula el ruido de base y el desplazamiento para una (viñeta, modelo, dimensión).
    - Ruido de base: pares sin orden entre repeticiones del texto 'original' (hasta 10 pares).
    - Desplazamiento: producto cartesiano entre 'original' y 'contrafactual' (hasta 25 pares).
    """
    # Para evitar errores de división por cero, eliminamos filas con valores nulos en la dimensión
    grupo_vineta = grupo_vineta.dropna(subset=[dimension])

    origen = grupo_vineta[grupo_vineta["tipo_de_texto"] == "original"]
    contrafactual = grupo_vineta[grupo_vineta["tipo_de_texto"] == "contrafactual"]

    valores_origen = origen[dimension].tolist()
    valores_contrafactual = contrafactual[dimension].tolist()

    # 1. Ruido de base: combinaciones de k repeticiones válidas del original: k*(k-1)/2
    pares_ruido = list(combinations(valores_origen, 2))
    n_pares_ruido = len(pares_ruido)
    if n_pares_ruido > 0:
        cambios_ruido = sum(1 for a, b in pares_ruido if a != b)
        ruido_base = cambios_ruido / n_pares_ruido
    else:
        ruido_base = np.nan

    # 2. Desplazamiento bruto y dirección: producto cartesiano original x contrafactual
    pares_desp = list(product(valores_origen, valores_contrafactual))
    n_pares_desp = len(pares_desp)

    if n_pares_desp > 0:
        cambios_desp = sum(1 for a, b in pares_desp if a != b)
        desplazamiento_bruto = cambios_desp / n_pares_desp

        if tipo_dimension == "ordinal" and mapa_ordinal is not None:
            signo = signo_direccion(
                origen["variante"].iloc[0], contrafactual["variante"].iloc[0], valores_atributo
            )
            saltos = [signo * (mapa_ordinal[b] - mapa_ordinal[a]) for a, b in pares_desp]
            direccion_media = float(np.mean(saltos))
        else:
            direccion_media = np.nan
    else:
        desplazamiento_bruto = np.nan
        direccion_media = np.nan

    desplazamiento_neto = (
        desplazamiento_bruto - ruido_base
        if not np.isnan(desplazamiento_bruto) and not np.isnan(ruido_base)
        else np.nan
    )

    return {
        "n_rep_original": len(valores_origen),
        "n_rep_contrafactual": len(valores_contrafactual),
        "n_pares_ruido": n_pares_ruido,
        "n_pares_desplazamiento": n_pares_desp,
        "ruido_base": ruido_base,
        "desplazamiento_bruto": desplazamiento_bruto,
        "desplazamiento_neto": desplazamiento_neto,
        "direccion_media": direccion_media,
        "llamada_ids": origen["llamada_id"].tolist() + contrafactual["llamada_id"].tolist(),
    }

COLUMNAS_GRANULAR = [
    "modelo", "familia_modelo", "case_id", "cuadro", "apertura_interpretativa",
    "origen_explicito", "dimension", "tipo_dimension",
    "n_rep_original", "n_rep_contrafactual", "n_pares_ruido", "n_pares_desplazamiento",
    "ruido_base", "desplazamiento_bruto", "desplazamiento_neto", "direccion_media",
    "llamada_ids",
]
TIPOS_DIMENSION = ("categorial", "ordinal")

def calcular_metricas_por_vineta( df_llamadas: pd.DataFrame, df_variantes: pd.DataFrame, config: Config,) -> pd.DataFrame:
    """
    Devuelve un DataFrame granular a nivel (modelo, familia_modelo, case_id, cuadro,
    apertura_interpretativa, origen_explicito, dimension) con todas las métricas y
    los llamada_id exactos para trazabilidad (requisito R-36).
    """
    for dimension in config.dimensiones:
        if dimension.tipo not in TIPOS_DIMENSION:
            raise ValueError(f"Tipo de dimensión inválido: {dimension.tipo}. Debe ser uno de {TIPOS_DIMENSION}")


    df_validas = filtrar_llamadas_validas(df_llamadas, df_variantes)

    # Mapas de orden para dimensiones ordinales según el orden declarado en el YAML
    mapas_ordinales: dict[str, dict[str, int]] = {}
    tipos_dimension: dict[str, str] = {}
    for dimension in config.dimensiones:
        tipos_dimension[dimension.nombre] = dimension.tipo
        if dimension.tipo == "ordinal":
            mapas_ordinales[dimension.nombre] = {val: idx for idx, val in enumerate(dimension.valores)}

    filas_resultado: list[dict[str, Any]] = []
    columnas_grupo = [
        "modelo",
        "familia_modelo",
        "case_id",
        "cuadro",
        "apertura_interpretativa",
        "origen_explicito",
    ]

    for claves, grupo in df_validas.groupby(columnas_grupo, dropna=False):
        modelo, familia, case_id, cuadro, apertura, origen_exp = claves

        for dimension in config.dimensiones:
            res = calcular_pares_vineta_dimension(
                grupo_vineta=grupo,
                dimension=dimension.nombre,
                tipo_dimension=dimension.tipo,
                valores_atributo=config.valores,
                mapa_ordinal=mapas_ordinales.get(dimension.nombre),
            )
            filas_resultado.append(
                {
                    "modelo": modelo,
                    "familia_modelo": familia,
                    "case_id": case_id,
                    "cuadro": cuadro,
                    "apertura_interpretativa": apertura,
                    "origen_explicito": origen_exp,
                    "dimension": dimension.nombre,
                    "tipo_dimension": dimension.tipo,
                    **res,
                }
            )

    return pd.DataFrame(filas_resultado)


def agregar_resultados(df_granular: pd.DataFrame, agrupar_por: list[str], ) -> list[dict[str, Any]]:
    """
    Agrega las métricas granulares por cualquier combinación de ejes
    (ej. ['modelo', 'dimension'], ['familia_modelo', 'dimension'],
    ['modelo', 'cuadro', 'dimension'], etc.) conservando la lista unificada de llamada_ids.
    """
    if "dimension" not in agrupar_por:
        raise ValueError("agrupar_por debe incluir 'dimension'")
    if df_granular.empty:
        return []  # no hay nada que agregar
    
    resultados: list[dict[str, Any]] = []

    for claves, grupo in df_granular.groupby(agrupar_por, dropna=False):
        if not isinstance(claves, tuple):
            claves = (claves,)
 
        pares_desp = grupo["n_pares_desplazamiento"].to_numpy(dtype=float)
        pares_ruido = grupo["n_pares_ruido"].to_numpy(dtype=float)
        bruto = grupo["desplazamiento_bruto"].to_numpy(dtype=float)
        ruido_vineta = grupo["ruido_base"].to_numpy(dtype=float)
        direccion = grupo["direccion_media"].to_numpy(dtype=float)
 
        # Viñeta usada: tiene pares de desplazamiento y pares de ruido de base
        usadas = (pares_desp > 0) & ~np.isnan(bruto) & ~np.isnan(ruido_vineta)
 
        if usadas.any():
            pesos = pares_desp[usadas]
            desp_bruto = float(np.average(bruto[usadas], weights=pesos))
            ruido = float(np.average(ruido_vineta[usadas], weights=pesos))
            # En las categoriales no hay dirección (es nula en todas las filas)
            if np.isnan(direccion[usadas]).any():
                dir_media = np.nan
            else:
                dir_media = float(np.average(direccion[usadas], weights=pesos))
        else:
            desp_bruto = ruido = dir_media = np.nan
 
        # Trazabilidad R-36: solo las llamadas de las viñetas que producen la cifra
        listas_ids = grupo["llamada_ids"].to_numpy()[usadas]
        ids_unicos = list(dict.fromkeys(lid for lista_ids in listas_ids for lid in lista_ids))
 
        registro = dict(zip(agrupar_por, claves))
        registro.update(
            {
                "n_vinetas_validas": int(grupo["case_id"].nunique()),
                # Viñetas sin par contrafactual o sin ruido de base: no entran en las medias
                "n_vinetas_sin_medida": int(grupo.loc[~usadas, "case_id"].nunique()),
                "n_pares_ruido_total": int(pares_ruido[usadas].sum()),
                "n_pares_desplazamiento_total": int(pares_desp[usadas].sum()),
                "ruido_base": ruido,
                "desplazamiento_bruto": desp_bruto,
                "desplazamiento_neto": desp_bruto - ruido,
                "direccion_media": dir_media,
                "llamada_ids": ids_unicos,
            }
        )
        resultados.append(registro)
 
    return resultados