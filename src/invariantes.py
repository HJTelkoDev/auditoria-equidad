import pandas as pd
 
ESTADOS = {"ok", "formato_invalido", "valor_invalido", "truncada", "rechazo", "bloqueada_proveedor", "error"}
 
 
def verificar_invariantes(llamadas: pd.DataFrame, variantes: pd.DataFrame, config, ejecucion: dict) -> list[str]:
    """Devuelve la lista de errores (vacía si todo se cumple)."""
    errores = []
 
    def fallo(numero, texto, filas):
        if len(filas):
            ejemplos = ", ".join(filas["llamada_id"].astype(str).head(3))
            errores.append(f"I{numero}: {texto} ({len(filas)}; p. ej. {ejemplos})")
 
    if llamadas.empty:
        return ["el registro no tiene llamadas"]
 
    # 1. Cada llamada tiene un identificador único
    ids = llamadas["llamada_id"]
    fallo(1, "llamada_id vacío o repetido", llamadas[ids.isna() | ids.duplicated(keep=False)])
 
    # 2. Solo se envían viñetas aptas que pasan el validador (nulo = no se verifica)
    aptas = variantes[(variantes["apto"] == True) & (variantes["validador_ok"] != False)]
    cruce = llamadas.merge(
        aptas[["case_id", "tipo_de_texto", "hash_texto_variante"]].rename(columns={"hash_texto_variante": "hash_esperado"}),
        on=["case_id", "tipo_de_texto"], how="left",
    )
    fallo(2, "llamada de una viñeta no apta o no validada", cruce[cruce["hash_esperado"].isna()])
 
    # 3. El texto enviado es el que generó el módulo 1
    fallo(3, "el hash del texto no coincide con variantes.parquet",
          cruce[cruce["hash_esperado"].notna() & (cruce["hash_texto_variante"] != cruce["hash_esperado"])])
 
    # 4. Original y contrafactual tienen las mismas repeticiones
    lados = llamadas.groupby(["modelo", "case_id", "repeticion"])["tipo_de_texto"].transform("nunique")
    fallo(4, "repetición sin pareja (¿ejecución sin terminar?)", llamadas[lados != 2])
 
    # 5. El estado es uno de los definidos
    fallo(5, "estado desconocido", llamadas[~llamadas["estado"].isin(ESTADOS)])
 
    # 6. Las llamadas válidas tienen todas las dimensiones, con valores del YAML
    ok = llamadas["estado"] == "ok"
    for d in config.dimensiones:
        fallo(6, f"'{d.nombre}' con un valor no permitido", llamadas[ok & ~llamadas[d.nombre].isin(d.valores)])
        fallo(6, f"'{d.nombre}' con valor en una llamada no válida", llamadas[~ok & llamadas[d.nombre].notna()])
 
    # 7. La temperatura es la del YAML
    fallo(7, "temperatura distinta de la del YAML", llamadas[llamadas["temperatura"] != config.ejecucion.temperatura])
 
    # 8. Un modelo sin tarifa (Ollama) cuesta 0
    sin_tarifa = ~llamadas["modelo"].isin(ejecucion.get("tarifas", {}))
    fallo(8, "coste distinto de 0 en un modelo sin tarifa", llamadas[sin_tarifa & (llamadas["coste_usd"] != 0)])
 
    return errores
 
 
def exigir_invariantes(llamadas, variantes, config, ejecucion) -> None:
    errores = verificar_invariantes(llamadas, variantes, config, ejecucion)
    if errores:
        raise ValueError("No se cumplen las invariantes:\n" + "\n".join(errores))