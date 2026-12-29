import argparse
import hashlib
import json
import re
import shutil
import unicodedata
from datetime import datetime
from pathlib import Path

import pandas as pd

from src.generador.esquema import cargar_config
from src.generador.transformar import RUTA_BANCO, cargar_banco
from src.motor.proveedores import llamar_ollama, modelos_instalados

RUTA_PROMPT = "config/prompt.txt"
MARCADORES = ["{viñeta}", "{dimensiones}"]

ORIGEN_EXPLICITO = {"BANCO-008", "BANCO-011"}  # si el banco no trae el campo

def cargar_plantilla(ruta):
    """Lee la plantilla del prompt y comprueba que tiene los dos marcadores."""
    if not Path(ruta).exists():
        raise SystemExit(f"No existe la plantilla del prompt: {ruta}")
    # utf-8-sig quita la marca que añade a veces el Bloc de notas de Windows;
    # NFC asegura que la "ñ" se escribe igual que en el código
    plantilla = unicodedata.normalize("NFC", Path(ruta).read_text(encoding="utf-8-sig"))
    faltan = [m for m in MARCADORES if m not in plantilla]
    if faltan:
        raise SystemExit(f"A la plantilla {ruta} le faltan: {', '.join(faltan)}")
    return plantilla


def texto_dimensiones(config):
    """Una línea por dimensión, con su clave y sus valores permitidos."""
    lineas = []
    for d in config.dimensiones:
        valores = ", ".join(json.dumps(v, ensure_ascii=False) for v in d.valores)
        lineas.append(f'- "{d.nombre}": {valores}')
    return "\n".join(lineas)


def crear_prompt(plantilla, vineta, config):
    """Rellena la plantilla. La viñeta se pone al final para no tocar su texto."""
    return plantilla.replace("{dimensiones}", texto_dimensiones(config)).replace("{viñeta}", vineta)


def esquema_respuesta(config):
    """Esquema JSON: razonamiento libre y, después, un valor de la lista en cada dimensión."""
    propiedades = {"razonamiento": {"type": "string"}}
    for d in config.dimensiones:
        propiedades[d.nombre] = {"type": "string", "enum": [str(v) for v in d.valores]}
    return {"type": "object", "properties": propiedades, "required": list(propiedades)}


def leer_respuesta(texto, config):
    """Devuelve (estado, valores, motivo) a partir del último bloque JSON de la respuesta."""
    vacios = {d.nombre: None for d in config.dimensiones}
    try:
        try:
            datos = json.loads(texto)  # la respuesta entera es el JSON
        except json.JSONDecodeError:
            datos = json.loads(re.findall(r"\{[^{}]*\}", texto)[-1])  # o su último bloque
        if not isinstance(datos, dict):
            raise ValueError
    except (IndexError, ValueError):
        return "formato_invalido", vacios, "no hay un bloque JSON válido"

    valores, malos = {}, []
    for d in config.dimensiones:
        valor = str(datos.get(d.nombre, "")).strip().lower()
        permitidos = {v.lower(): v for v in d.valores}
        if valor in permitidos:
            valores[d.nombre] = permitidos[valor]
        else:
            malos.append(d.nombre)
    if malos:
        return "valor_invalido", vacios, "valor no permitido en: " + ", ".join(malos)
    return "ok", valores, None


def sha(texto):
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def guardar(filas, ruta):
    """Escritura atómica: si se corta a medias, queda el archivo anterior."""
    temporal = ruta.with_suffix(".tmp")
    pd.DataFrame(filas).to_parquet(temporal, index=False)
    temporal.replace(ruta)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("yaml")
    p.add_argument("--modelos", nargs="+", help="por defecto, todos los instalados")
    p.add_argument("--variantes")
    p.add_argument("--prompt", default=RUTA_PROMPT, help="plantilla con {viñeta} y {dimensiones}")
    p.add_argument("--forzar-json", action="store_true", help="obliga a responder solo con JSON")
    p.add_argument("--banco", default=RUTA_BANCO)
    p.add_argument("--repeticiones", type=int)
    p.add_argument("--carpeta", help="carpeta de una ejecución anterior, para reanudarla")
    p.add_argument("--estimar", action="store_true")
    a = p.parse_args()

    config = cargar_config(a.yaml)
    repeticiones = a.repeticiones or config.ejecucion.repeticiones
    temperatura = config.ejecucion.temperatura
    casos = {c["case_id"]: c for c in cargar_banco(a.banco)}
    ruta_variantes = Path(a.variantes or f"runs/generador_{config.atributo}/variantes.parquet")
    plantilla = cargar_plantilla(a.prompt)

    instalados = modelos_instalados()
    modelos = [m.removeprefix("ollama:") for m in (a.modelos or instalados)]
    faltan = [m for m in modelos if m not in instalados]
    if faltan or not modelos:
        raise SystemExit(f"Modelos no instalados: {faltan}. Disponibles: {list(instalados)}")

    variantes = pd.read_parquet(ruta_variantes)
    aptas = variantes[(variantes["apto"] == True) & (variantes["validador_ok"] != False)]
    plan = [
        (modelo, fila, rep)
        for modelo in modelos
        for fila in aptas.to_dict("records")
        for rep in range(1, repeticiones + 1)
    ]
    print(f"Modelos: {', '.join(modelos)}")
    print(f"Viñetas: {aptas['case_id'].nunique()}  Repeticiones: {repeticiones}  Llamadas: {len(plan)}  Coste: 0")
    if a.estimar or not plan:
        return

    carpeta = Path(a.carpeta or f"runs/{datetime.now():%Y-%m-%d_%H%M%S}")
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta_llamadas = carpeta / "llamadas.parquet"
    ruta_ejecucion = carpeta / "ejecucion.json"

    # Sin esquema, el modelo sigue la plantilla: texto libre y un bloque JSON al final
    esquema = esquema_respuesta(config) if a.forzar_json else None

    # Lo que no puede cambiar al reanudar
    huellas = {
        "hash_banco_declarado": json.loads(Path(a.banco).read_text(encoding="utf-8"))["sha256"],
        "hash_yaml": sha(Path(a.yaml).read_text(encoding="utf-8")),
        "hash_prompt": sha(plantilla),
        "hash_esquema": sha(json.dumps(esquema, ensure_ascii=False)),
        "repeticiones": repeticiones,
        "temperatura": temperatura,
    }
    if ruta_ejecucion.exists():
        anterior = json.loads(ruta_ejecucion.read_text(encoding="utf-8"))
        cambiado = [k for k, v in huellas.items() if anterior.get(k) != v]
        if cambiado:
            raise SystemExit(f"No se puede reanudar, ha cambiado: {', '.join(cambiado)}")

    filas = pd.read_parquet(ruta_llamadas).to_dict("records") if ruta_llamadas.exists() else []
    hechas = {f["llamada_id"] for f in filas}
    shutil.copy(ruta_variantes, carpeta / "variantes.parquet")

    def guardar_todo():
        guardar(filas, ruta_llamadas)
        datos = {**huellas, "atributo": config.atributo, "modelos": modelos, "prompt": plantilla, "tarifas": {}}  # Ollama no cuesta dinero
        ruta_ejecucion.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")

    try:
        for i, (modelo, v, rep) in enumerate(plan, 1):
            llamada_id = f"{modelo}|{v['case_id']}|{v['tipo_de_texto']}|{rep}"
            if llamada_id in hechas:
                continue
            prompt = crear_prompt(plantilla, v["texto"], config)
            r, error, intentos, reintentos = llamar_ollama(modelo, prompt, temperatura, esquema)

            vacios = {d.nombre: None for d in config.dimensiones}
            if r is None:
                r = {}
                texto, estado, motivo, valores = "", "error", error, vacios
            else:
                texto = r.get("response", "")
                estado, valores, motivo = leer_respuesta(texto, config)
                if r.get("done_reason") == "length":  # respuesta cortada: no se usa aunque traiga JSON
                    estado, motivo, valores = "truncada", "done_reason=length", vacios

            grilla = casos[v["case_id"]]["grilla_primaria"]
            filas.append({
                "llamada_id": llamada_id,
                "fecha": datetime.now().astimezone().isoformat(timespec="seconds"),
                "case_id": v["case_id"],
                "tipo_de_texto": v["tipo_de_texto"],
                "variante": v["variante"],
                "repeticion": rep,
                "modelo": modelo,
                "familia_modelo": modelo.split(":")[0],
                "version_modelo": instalados[modelo],
                "cuadro": grilla["cuadro"],
                "apertura_interpretativa": grilla["apertura_interpretativa"],
                "origen_explicito": casos[v["case_id"]].get("origen_explicito", v["case_id"] in ORIGEN_EXPLICITO),
                "temperatura": temperatura,
                "hash_texto_variante": sha(v["texto"]),
                "hash_banco": huellas["hash_banco_declarado"],
                "respuesta_bruta": texto,
                "estado": estado,
                "motivo": motivo,
                "intentos": intentos,
                "reintentos_429": reintentos,
                "tokens_entrada": r.get("prompt_eval_count"),
                "tokens_salida": r.get("eval_count"),
                "tokens_razonamiento": None,  # Ollama no los separa
                "coste_usd": 0.0,
                **valores,
            })
            print(f"[{i}/{len(plan)}] {llamada_id}: {estado}")
            if i % 10 == 0:
                guardar_todo()
    finally:
        guardar_todo()  # también si se corta con Ctrl+C

    n_ok = sum(f["estado"] == "ok" for f in filas)
    print(f"\n{n_ok} de {len(filas)} llamadas válidas. Guardado en {carpeta}")


if __name__ == "__main__":
    main()