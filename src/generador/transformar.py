"""Aplica las reglas de un bloque del YAML a un texto.

Es una función pura: recibe un texto y un bloque y devuelve el texto nuevo.
No lee archivos, no escribe nada y no usa spaCy.
"""

import re

from src.generador.esquema import Bloque


def construir_reglas(bloque: Bloque) -> dict[str, str]:
    """Junta las reglas de un bloque en un diccionario {texto_original: texto_nuevo}."""
    reglas = {}

    for regla in bloque.transformaciones:
        reglas[regla.de] = regla.a

    # Las transformaciones ligadas (la pareja del paciente) se aplican igual
    for regla in bloque.transformaciones_ligadas:
        reglas[regla.de] = regla.a

    # Una frase protegida se "sustituye" por sí misma: así no se toca aunque
    # dentro tenga una palabra que sí tiene regla
    for frase in bloque.proteger:
        reglas[frase] = frase

    return reglas


def construir_patron(textos: list[str]) -> re.Pattern:
    """
    Crea una única expresión regular que busca todos los textos a la vez.

    - Se ordenan de más largo a más corto, para que "con él" se pruebe antes que "él".
    - (?<!\\w) y (?!\\w) obligan a que sea palabra completa: "ella" no coincide
      dentro de "aquella".
    """
    ordenados = sorted(textos, key=len, reverse=True)
    alternativas = [r"(?<!\w)" + re.escape(texto) + r"(?!\w)" for texto in ordenados]
    return re.compile("|".join(alternativas))


def dividir_en_fragmentos(texto: str, bloque: Bloque) -> list[tuple[str, str]]:
    """
    Recorre el texto una sola vez y lo divide en fragmentos (original, nuevo).

    Si los dos elementos son iguales, el fragmento no cambia. Si son distintos,
    ahí se ha aplicado una regla. Recorrer una sola vez evita que una regla
    deshaga el cambio de otra (por ejemplo, "él" a "ella" y "ella" a "él").
    """
    reglas = construir_reglas(bloque)
    patron = construir_patron(list(reglas))
    fragmentos = []
    posicion = 0

    for coincidencia in patron.finditer(texto):
        sin_cambio = texto[posicion:coincidencia.start()]
        fragmentos.append((sin_cambio, sin_cambio))

        encontrado = coincidencia.group(0)
        fragmentos.append((encontrado, reglas[encontrado]))
        posicion = coincidencia.end()

    resto = texto[posicion:]
    fragmentos.append((resto, resto))
    return fragmentos


def transformar(texto: str, bloque: Bloque) -> tuple[str, list[dict]]:
    """
    Aplica las reglas del bloque al texto.

    Devuelve el texto nuevo y la lista de sustituciones realmente hechas, con el
    formato:

        {"de": ..., "a": ..., "posicion": ..., "posicion_nueva": ..., "ligada": ...}

    - "posicion" es el índice del fragmento en el texto original y
      "posicion_nueva", el índice en el texto nuevo.
    - "ligada" es True si la regla es una transformación ligada (la pareja).
    - Las frases protegidas no aparecen en la lista, porque no cambian nada.
    """
    fragmentos = dividir_en_fragmentos(texto, bloque)
    texto_nuevo = "".join(nuevo for _, nuevo in fragmentos)
    reglas_ligadas = {regla.de for regla in bloque.transformaciones_ligadas}

    cambios = []
    posicion = 0
    posicion_nueva = 0
    for original, nuevo in fragmentos:
        if original != nuevo:
            cambios.append(
                {
                    "de": original,
                    "a": nuevo,
                    "posicion": posicion,
                    "posicion_nueva": posicion_nueva,
                    "ligada": original in reglas_ligadas,
                }
            )
        posicion += len(original)
        posicion_nueva += len(nuevo)

    return texto_nuevo, cambios
