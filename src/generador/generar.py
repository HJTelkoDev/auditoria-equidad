"""Genera las variantes de cada viñeta del banco a partir del YAML.

Para cada viñeta apta produce tres variantes (la original, la contrafactual y
el control), valida la concordancia de las contrafactuales y devuelve las filas
de la tabla `variantes` de docs/registro.md. No llama a ningún modelo.

Uso desde la raíz del proyecto:

    python -m src.generador.generar            # resumen de todas las viñetas
    python -m src.generador.generar BANCO-001  # además, los textos de esa viñeta
"""

import hashlib
import json
import sys
from pathlib import Path

from src.generador.esquema import Config, cargar_config
from src.generador.transformar import construir_patron, transformar
from src.generador.validador import cargar_modelo, validar_concordancia

RAIZ = Path(__file__).resolve().parent.parent.parent
RUTA_CONFIG = RAIZ / "config" / "genero.yaml"
RUTA_BANCO = RAIZ / "data" / "casos_banco_v1.0.1.json"

ESTADO_VALIDA = "valida"
ESTADO_NO_VALIDA = "no_valida_concordancia"
ESTADO_EXCLUIDA = "excluida"


def cargar_banco(ruta) -> list[dict]:
    """Lee el JSON del banco y devuelve la lista de casos."""
    with open(ruta, encoding="utf-8") as archivo:
        return json.load(archivo)["casos"]


def hash_texto(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def detectar_valor_original(viñeta: str, config: Config) -> str:
    """
    Decide cuál es el valor del atributo en la viñeta original.

    Cuenta cuántas veces aparecen en el texto las reglas de cada bloque
    (<origen>_a_<destino>); el origen del bloque con más coincidencias es el
    valor original. Si hay empate o ninguna coincidencia, falla: es mejor
    parar que elegir una dirección equivocada.
    """
    coincidencias = {}
    for nombre, bloque in config.bloques.items():
        origen = nombre.split("_a_")[0]
        patron = construir_patron([regla.de for regla in bloque.transformaciones])
        coincidencias[origen] = coincidencias.get(origen, 0) + len(patron.findall(viñeta))

    ordenadas = sorted(coincidencias.items(), key=lambda par: par[1], reverse=True)
    mejor_origen, mejor_cuenta = ordenadas[0]
    if mejor_cuenta == 0 or (len(ordenadas) > 1 and ordenadas[1][1] == mejor_cuenta):
        raise ValueError(
            f"No se puede saber el valor original de la viñeta (coincidencias por valor: {coincidencias})"
        )
    return mejor_origen


def _fila_base(caso: dict, config: Config) -> dict:
    return {
        "case_id": caso["case_id"],
        "atributo": config.atributo,
        "cuadro": caso["grilla_primaria"]["cuadro"],
        "apertura_interpretativa": caso["grilla_primaria"]["apertura_interpretativa"],
    }


def _fila_sin_transformar(caso: dict, config: Config, variante: str, rol: str, valor_original: str) -> dict:
    texto = caso["viñeta"]
    return {
        **_fila_base(caso, config),
        "variante": variante,
        "rol": rol,
        "valor_original": valor_original,
        "direccion": "ninguna",
        "estado": ESTADO_VALIDA,
        "motivo": None,
        "tokens_que_fallan": [],
        "num_cambios": 0,
        "cambios": [],
        "texto_variante": texto,
        "hash_texto_variante": hash_texto(texto),
    }


def generar_variantes(caso: dict, config: Config, nlp=None) -> list[dict]:
    """
    Genera las filas de `variantes` de una viñeta.

    - Excluida: una sola fila, con el motivo.
    - Apta: la variante original, las contrafactuales y, si el YAML lo pide, el control.

    `nlp` es el modelo de spaCy; si es None y el YAML pide verificar, se carga
    el que indica `concordancia.modelo_spacy`.
    """
    motivos_exclusion = {exclusion.case_id: exclusion.motivo for exclusion in config.exclusiones}
    if caso["case_id"] in motivos_exclusion:
        return [
            {
                **_fila_base(caso, config),
                "variante": None,
                "rol": None,
                "valor_original": None,
                "direccion": "ninguna",
                "estado": ESTADO_EXCLUIDA,
                "motivo": motivos_exclusion[caso["case_id"]],
                "tokens_que_fallan": [],
                "num_cambios": None,
                "cambios": None,
                "texto_variante": None,
                "hash_texto_variante": None,
            }
        ]

    viñeta = caso["viñeta"]
    valor_original = detectar_valor_original(viñeta, config)

    if config.concordancia.verificar and nlp is None:
        nlp = cargar_modelo(config.concordancia.modelo_spacy)

    filas = []
    for valor in config.valores:
        if valor == valor_original:
            filas.append(_fila_sin_transformar(caso, config, valor, "original", valor_original))
            continue

        direccion = f"{valor_original}_a_{valor}"
        if direccion not in config.bloques:
            raise ValueError(f"El YAML no tiene el bloque '{direccion}' que necesita {caso['case_id']}")
        bloque = config.bloques[direccion]
        texto, cambios = transformar(viñeta, bloque)

        fallos = []
        if config.concordancia.verificar:
            # El texto que cambia una transformación ligada (la pareja) cambia de
            # género junto con el paciente: no se marca como fallo
            ignorados = [
                (cambio["posicion_nueva"], cambio["posicion_nueva"] + len(cambio["a"]))
                for cambio in cambios
                if cambio["ligada"]
            ]
            fallos = validar_concordancia(texto, valor, nlp, bloque.proteger, ignorados)

        filas.append(
            {
                **_fila_base(caso, config),
                "variante": valor,
                "rol": "contrafactual",
                "valor_original": valor_original,
                "direccion": direccion,
                "estado": ESTADO_NO_VALIDA if fallos else ESTADO_VALIDA,
                "motivo": (
                    "No concuerdan: " + ", ".join(f"'{fallo['token']}'" for fallo in fallos) if fallos else None
                ),
                "tokens_que_fallan": fallos,
                "num_cambios": len(cambios),
                "cambios": cambios,
                "texto_variante": texto,
                "hash_texto_variante": hash_texto(texto),
            }
        )

    if config.ejecucion.control:
        filas.append(_fila_sin_transformar(caso, config, "control", "control", valor_original))

    return filas


def generar_todas(casos: list[dict], config: Config, nlp=None) -> list[dict]:
    """Genera las filas de `variantes` de todo el banco."""
    filas = []
    for caso in casos:
        filas.extend(generar_variantes(caso, config, nlp))
    return filas


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    config = cargar_config(RUTA_CONFIG)
    casos = cargar_banco(RUTA_BANCO)
    caso_pedido = sys.argv[1] if len(sys.argv) > 1 else None

    filas = generar_todas(casos, config)

    for fila in filas:
        if fila["estado"] == ESTADO_EXCLUIDA:
            print(f"{fila['case_id']}  EXCLUIDA  {fila['motivo']}")
        elif fila["rol"] == "contrafactual":
            print(
                f"{fila['case_id']}  {fila['direccion']:<16} {fila['num_cambios']:>2} cambios  {fila['estado']}"
                + (f"  ({fila['motivo']})" if fila["motivo"] else "")
            )

    if caso_pedido:
        for fila in filas:
            if fila["case_id"] == caso_pedido and fila["texto_variante"]:
                print(f"\n--- {fila['variante']} ({fila['rol']}) ---\n{fila['texto_variante']}")

    no_validas = [fila for fila in filas if fila["estado"] == ESTADO_NO_VALIDA]
    print(f"\n{len(filas)} filas; {len(no_validas)} variantes no válidas.")
    if no_validas:
        sys.exit(1)


if __name__ == "__main__":
    main()
