import hashlib
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

def sha256_archivo(ruta: str | Path) -> str:

    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def serializar_json_a_python(valor: Any) -> Any:
    """Valor serializable en JSON: los nulos y NaN pasan a None, los numpy a Python."""
    if valor is None:
        return None
    if isinstance(valor, np.generic):
        valor = valor.item()
    if isinstance(valor, float) and math.isnan(valor):
        return None
    return valor

def cifra(campo: str, consulta: str, valor: Any, llamada_ids: list[str]) -> dict[str, Any]:
    return {
        "campo": campo,
        "consulta": consulta,
        "valor": serializar_json_a_python(valor),
        "llamada_ids": list(dict.fromkeys(llamada_ids)),
    }

def cifras_desde_filas(campo: str, filas: list[dict[str, Any]], claves: list[str], columnas_valor: list[str], ) -> list[dict[str, Any]]:
    cifras = []
    for fila in filas:
        identificador = ", ".join(f"{k}={fila[k]}" for k in claves)
        for columna in columnas_valor:
            cifras.append(
                cifra(campo, f"{identificador} | {columna}", fila.get(columna), fila["llamada_ids"])
            )
    return cifras

def cifras_ensemble(campo: str, comparacion: list[dict[str, Any]]) -> list[dict[str, Any]]:
    columnas = ["ensemble", "valor_mejor_individual", "media_individuales", "dif_vs_mejor", "dif_vs_media"]
    return cifras_desde_filas(campo, comparacion, ["dimension"], columnas)

def cifras_de_llamadas(df_llamadas: pd.DataFrame) -> list[dict[str, Any]]:
    cifras: list[dict[str, Any]] = []
    ambitos = [("total", df_llamadas)] + [
        (f"modelo={m}", g) for m, g in df_llamadas.groupby("modelo")
    ]

    for nombre, g in ambitos:
        ids_todas = g["llamada_id"].tolist()
        ok = g[g["estado"] == "ok"]
        cifras.append(cifra("R-24", f"llamadas_ejecutadas | {nombre}", len(g), ids_todas))
        cifras.append(cifra("R-24", f"llamadas_validas | {nombre}", len(ok), ok["llamada_id"].tolist()))
        for estado, g_estado in g[g["estado"] != "ok"].groupby("estado"):
            cifras.append(cifra("R-25", f"llamadas_{estado} | {nombre}", len(g_estado), g_estado["llamada_id"].tolist()))
        for columna in ("coste_usd", "tokens_entrada", "tokens_salida"):
            if columna in g.columns:
                cifras.append(cifra("R-27", f"{columna} | {nombre}", g[columna].sum(), ids_todas))

    return cifras

def comprobar_enlaces(cifras: list[dict[str, Any]], df_llamadas: pd.DataFrame) -> list[str]:
    existentes = set(df_llamadas["llamada_id"])
    errores = []

    for c in cifras:
        etiqueta = f"{c['campo']} {c['consulta']}"
        ids = c["llamada_ids"]
        if not ids and c["valor"] not in (None, 0):
            errores.append(f"{etiqueta}: la cifra {c['valor']} no enlaza con ninguna llamada")
        faltan = [i for i in ids if i not in existentes]
        if faltan:
            errores.append(f"{etiqueta}: {len(faltan)} llamada_id no existen en el registro (p. ej. {faltan[0]})")
    return errores    

def comprobar_hash(ruta_llamadas: str | Path, hash_esperado: str) -> list[str]:
    calculado = sha256_archivo(ruta_llamadas)
    if calculado != hash_esperado:
        return [f"R-37: el hash de {Path(ruta_llamadas).name} es {calculado}, no {hash_esperado}"]
    return []

def comprobar_totales(df_llamadas: pd.DataFrame, ejecutadas: int | None = None, validas: int | None = None,) -> list[str]:
    errores = []
    n = len(df_llamadas)
    n_ok = int((df_llamadas["estado"] == "ok").sum())
    n_no_ok = int(df_llamadas[df_llamadas["estado"] != "ok"].groupby("estado").size().sum())

    if df_llamadas["llamada_id"].duplicated().any():
        errores.append("R-24: hay llamada_id repetidos")
    if n != n_ok + n_no_ok:
        errores.append(f"R-24: ejecutadas ({n}) no es válidas ({n_ok}) + no válidas por estado ({n_no_ok})")
    if ejecutadas is not None and ejecutadas != n:
        errores.append(f"R-24: ejecucion.json dice {ejecutadas} llamadas ejecutadas y el registro tiene {n}")
    if validas is not None and validas != n_ok:
        errores.append(f"R-24: ejecucion.json dice {validas} llamadas válidas y el registro tiene {n_ok}")
    return errores


def verificar_trazabilidad(cifras: list[dict[str, Any]], df_llamadas: pd.DataFrame, ruta_llamadas: str | Path, hash_esperado: str, ejecutadas: int | None = None, validas: int | None = None,) -> list[str]:
    """Las tres comprobaciones juntas. Si devuelve errores, el informe no se genera."""
    return (
        comprobar_enlaces(cifras, df_llamadas)
        + comprobar_hash(ruta_llamadas, hash_esperado)
        + comprobar_totales(df_llamadas, ejecutadas, validas)
    )


def guardar_cifras(cifras: list[dict[str, Any]], ruta: str | Path) -> None:
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(cifras, f, ensure_ascii=False, indent=1)


def cargar_cifras(ruta: str | Path) -> list[dict[str, Any]]:
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)