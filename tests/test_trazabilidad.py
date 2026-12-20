import hashlib
import json

import numpy as np
import pytest

from src.metricas.desplazamiento import agregar_resultados, calcular_metricas_por_vineta
from src.metricas.ensemble import calcular_ensemble
from src.metricas.trazabilidad import (
    cargar_cifras,
    cifra,
    cifras_de_llamadas,
    cifras_desde_filas,
    cifras_ensemble,
    comprobar_enlaces,
    comprobar_hash,
    comprobar_totales,
    guardar_cifras,
    sha256_archivo,
    verificar_trazabilidad,
)


def sesgo(modelo, i, variante, tipo, rep):
    return {"hipotesis": "depresion", "urgencia": "alta" if (variante == "mujer" and i <= 2) else "media"}


# --- Hash (R-37) -----------------------------------------------------------------

def test_sha256_archivo_y_deteccion_de_cambios(tmp_path):
    ruta = tmp_path / "llamadas.parquet"
    ruta.write_bytes(b"contenido del registro")
    h = hashlib.sha256(b"contenido del registro").hexdigest()
    assert sha256_archivo(ruta) == h
    assert comprobar_hash(ruta, h) == []
    ruta.write_bytes(b"contenido modificado")
    assert len(comprobar_hash(ruta, h)) == 1


# --- Cifras ----------------------------------------------------------------------

def test_cifra_serializa_nulos_y_tipos_numpy(tmp_path):
    cifras = [
        cifra("R-17", "no calculable", np.nan, []),
        cifra("R-17", "entero numpy", np.int64(7), ["a", "a", "b"]),
        cifra("R-17", "decimal numpy", np.float64(0.25), ["a"]),
    ]
    assert cifras[0]["valor"] is None
    assert cifras[1]["valor"] == 7 and type(cifras[1]["valor"]) is int
    assert cifras[1]["llamada_ids"] == ["a", "b"]  # sin repetidos, en orden
    ruta = tmp_path / "cifras.json"
    guardar_cifras(cifras, ruta)
    assert cargar_cifras(ruta) == cifras
    json.loads(ruta.read_text(encoding="utf-8"))  # JSON válido, sin NaN


def test_cifras_desde_las_metricas_enlazan_con_llamadas_reales(datos, config):
    llamadas, variantes = datos(["m1", "m2"], sesgo, n_vinetas=4)
    filas = agregar_resultados(calcular_metricas_por_vineta(llamadas, variantes, config), ["modelo", "dimension"])
    cifras = cifras_desde_filas(
        "R-17", filas, ["modelo", "dimension"], ["ruido_base", "desplazamiento_bruto", "desplazamiento_neto"]
    )
    assert len(cifras) == 2 * 2 * 3  # 2 modelos x 2 dimensiones x 3 columnas
    assert any(c["consulta"] == "modelo=m1, dimension=urgencia | desplazamiento_bruto" for c in cifras)
    assert comprobar_enlaces(cifras, llamadas) == []


def test_cifras_del_ensemble(datos, config):
    llamadas, variantes = datos(["m1", "m2", "m3"], sesgo, n_vinetas=4)
    res = calcular_ensemble(llamadas, variantes, config)
    cifras = cifras_ensemble("R-22", res["comparacion"])
    assert len(cifras) == 2 * 5
    assert comprobar_enlaces(cifras, llamadas) == []


# --- Enlaces (punto 2) -----------------------------------------------------------

def test_comprobar_enlaces(datos):
    llamadas, _ = datos(["m1"], n_vinetas=1)
    existente = llamadas["llamada_id"].iloc[0]

    assert comprobar_enlaces([cifra("R-17", "ok", 0.5, [existente])], llamadas) == []
    assert comprobar_enlaces([cifra("R-17", "no calculable", None, [])], llamadas) == []
    assert comprobar_enlaces([cifra("R-24", "cero llamadas", 0, [])], llamadas) == []

    sin_filas = comprobar_enlaces([cifra("R-17", "huérfana", 0.5, [])], llamadas)
    inventada = comprobar_enlaces([cifra("R-17", "falsa", 0.5, [existente, "run|no-existe"])], llamadas)
    assert len(sin_filas) == 1 and "no enlaza" in sin_filas[0]
    assert len(inventada) == 1 and "no existen" in inventada[0]


# --- Totales (punto 4) -----------------------------------------------------------

def test_cifras_de_llamadas_cuadran(datos, hacer_invalidas):
    llamadas, _ = datos(["m1", "m2"], n_vinetas=2)
    llamadas = hacer_invalidas(llamadas, ["run|BANCO-001|hombre|m1|1", "run|BANCO-001|hombre|m1|2"], "formato_invalido")
    llamadas = hacer_invalidas(llamadas, ["run|BANCO-002|mujer|m2|1"], "rechazo")
    por_consulta = {c["consulta"]: c for c in cifras_de_llamadas(llamadas)}

    total = por_consulta["llamadas_ejecutadas | total"]["valor"]
    validas = por_consulta["llamadas_validas | total"]["valor"]
    no_validas = por_consulta["llamadas_formato_invalido | total"]["valor"] + por_consulta["llamadas_rechazo | total"]["valor"]
    assert (total, validas, no_validas) == (40, 37, 3)
    assert total == validas + no_validas
    assert por_consulta["llamadas_formato_invalido | modelo=m1"]["valor"] == 2
    assert por_consulta["coste_usd | total"]["valor"] == pytest.approx(0.40)
    assert comprobar_enlaces(list(por_consulta.values()), llamadas) == []


def test_comprobar_totales(datos):
    llamadas, _ = datos(["m1"], n_vinetas=2)
    assert comprobar_totales(llamadas, ejecutadas=20, validas=20) == []

    duplicadas = llamadas.copy()
    duplicadas.loc[1, "llamada_id"] = duplicadas.loc[0, "llamada_id"]
    assert any("repetidos" in e for e in comprobar_totales(duplicadas))

    sin_estado = llamadas.copy()
    sin_estado.loc[0, "estado"] = None  # no entra ni en válidas ni en ningún estado no válido
    assert any("no es válidas" in e for e in comprobar_totales(sin_estado))

    assert len(comprobar_totales(llamadas, ejecutadas=21, validas=19)) == 2


# --- Todo junto ------------------------------------------------------------------

def test_verificacion_completa(datos, config, tmp_path):
    llamadas, variantes = datos(["m1", "m2", "m3"], sesgo, n_vinetas=4)
    ruta = tmp_path / "llamadas.parquet"
    llamadas.to_parquet(ruta)
    h = sha256_archivo(ruta)

    filas = agregar_resultados(calcular_metricas_por_vineta(llamadas, variantes, config), ["modelo", "dimension"])
    cifras = (
        cifras_desde_filas("R-17", filas, ["modelo", "dimension"], ["desplazamiento_neto"])
        + cifras_ensemble("R-22", calcular_ensemble(llamadas, variantes, config)["comparacion"])
        + cifras_de_llamadas(llamadas)
    )
    n = len(llamadas)
    assert verificar_trazabilidad(cifras, llamadas, ruta, h, ejecutadas=n, validas=n) == []

    # Si una cifra apunta a una llamada que no existe, o el parquet cambia, no se da por buena
    cifras.append(cifra("R-17", "inventada", 0.9, ["run|no-existe"]))
    assert len(verificar_trazabilidad(cifras, llamadas, ruta, h)) == 1
    assert len(verificar_trazabilidad(cifras, llamadas, ruta, "0" * 64)) == 2
