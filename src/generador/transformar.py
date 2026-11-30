import json
import os
import re
import sys
from pathlib import Path

from src.generador.esquema import cargar_config

# Rutas de los archivos que usa el programa
RAIZ = Path(__file__).resolve().parents[2]
RUTA_BANCO = RAIZ / "data" / "casos_banco_v1.0.1.json"

# Toda viñeta apta debe empezar declarando sexo y edad
PATRON_INICIO = re.compile(r"(Mujer|Varón) de \d+ años\b")
VALOR_SEGUN_SEXO = {"Mujer": "mujer", "Varón": "hombre"}

# Códigos de color para la terminal
ROJO = "\033[91m"   # Rojo para destacar los cambios en el texto original
VERDE = "\033[92m"  # Verde para destacar los cambios en la variante
RESETEAR_COLOR = "\033[0m"  # Fin del color, para resetear al color normal de la terminal

def cargar_banco():
    # Lee el archivo YAML con las reglas de género
    with open(RUTA_BANCO, encoding="utf-8") as casos:
        banco = json.load(casos)
    return banco["casos"]

def construir_reglas(bloque):

    reglas = {}

    # Las transformaciones ligadas son las de la pareja del paciente
    for regla in bloque.transformaciones + bloque.transformaciones_ligadas:
        reglas[regla.de] = regla.a

    # Las frases protegidas se "sustituyen" por sí mismas, así no se tocan
    # aunque dentro tengan una palabra con regla
    for frase in bloque.proteger:
        reglas[frase] = frase

    return reglas


def construir_patron(reglas):
    textos = sorted(reglas.keys(), key=len, reverse=True)

    alternativas = []
    for texto in textos:
        alternativas.append(r"(?<!\w)" + re.escape(texto) + r"(?!\w)")

    return re.compile("|".join(alternativas))


def transformar(texto, reglas):
    patron = construir_patron(reglas)
    fragmentos = []
    posicion = 0

    for coincidencia in patron.finditer(texto):
        # Texto que hay entre la coincidencia anterior y esta (no cambia)
        sin_cambio = texto[posicion:coincidencia.start()]
        fragmentos.append((sin_cambio, sin_cambio))
 
        # Texto que coincide con una regla
        encontrado = coincidencia.group(0)
        fragmentos.append((encontrado, reglas[encontrado]))
 
        posicion = coincidencia.end()
    # Lo que queda después de la última coincidencia
    resto = texto[posicion:]
    fragmentos.append((resto, resto))
         
    return fragmentos

def contar_cambios(fragmentos):
    # Cuenta cuántos fragmentos son distintos en el original y en la variante
    total = 0
    for original, nuevo in fragmentos:
        if original != nuevo:
            total += 1
    return total

def leer_inicio(texto):
    """Devuelve la coincidencia del inicio de la viñeta o lanza un error si no está."""
    # match solo busca al principio del texto
    coincidencia = PATRON_INICIO.match(texto)
    if coincidencia is None:
        raise ValueError(
            f"la viñeta no empieza declarando sexo y edad: '{texto[:40]}'"
        )
    return coincidencia


def elegir_bloque(sexo, config):
    """
    Devuelve el nombre del bloque de reglas que toca.

    Si el YAML tiene un solo bloque (edad), es ese. Si tiene varios (género),
    el sexo del inicio de la viñeta indica el valor de origen.
    """
    if len(config.bloques) == 1:
        return next(iter(config.bloques))

    origen = VALOR_SEGUN_SEXO[sexo]
    candidatos = [n for n in config.bloques if n.startswith(f"{origen}_a_")]
    if len(candidatos) != 1:
        raise ValueError(f"se esperaba un solo bloque con origen '{origen}' y hay {len(candidatos)}")
    return candidatos[0]

def inicio_transformado(fragmentos, fin_inicio):
    """Indica si algún cambio empieza dentro de la declaración inicial de sexo y edad."""
    posicion = 0
    for original, nuevo in fragmentos:
        if original != nuevo and posicion < fin_inicio:
            return True
        posicion += len(original)
    return False


def generar_variante(texto, config):
    """Devuelve (nombre_del_bloque, fragmentos) de una viñeta."""
    inicio = leer_inicio(texto)
    nombre = elegir_bloque(inicio.group(1), config)
    fragmentos = transformar(texto, construir_reglas(config.bloques[nombre]))

    # El atributo declarado al principio tiene que cambiar. Evita, por ejemplo,
    # que una edad sin regla genere una "variante" igual al original.
    if not inicio_transformado(fragmentos, inicio.end()):
        raise ValueError(
            f"el bloque '{nombre}' no tiene ninguna regla que cambie "
            f"'{inicio.group(0)}'"
        )

    return nombre, fragmentos

def montar_texto(fragmentos, version, marca_inicio, marca_fin):
    """
    Vuelve a unir los fragmentos en un solo texto.
 
    version = "original" o "variante".
    Los fragmentos que cambian se rodean con marca_inicio y marca_fin.
    """
    texto = ""
    for original, nuevo in fragmentos:
        if version == "original":
            trozo = original
        else:
            trozo = nuevo
 
        if original != nuevo:
            texto += marca_inicio + trozo + marca_fin
        else:
            texto += trozo
    return texto

def main():
    os.system("")  # necesario para que la terminal de Windows muestre los colores
    sys.stdout.reconfigure(encoding="utf-8")

    if len(sys.argv) < 2:
        print("Uso: python -m src.generador.transformar <config.yaml> [case_id]")
        sys.exit(2)

    config = cargar_config(sys.argv[1])
    casos = cargar_banco()
    ruta_salida = RAIZ / "runs" / f"comprobacion_de_cambios_contrafactuales_de_{config.atributo}.md"

    # Viñetas excluidas y su motivo
    excluidas = {exclusion.case_id: exclusion.motivo for exclusion in config.exclusiones}

    # Si se pasa un identificador por línea de comandos, solo se muestra esa viñeta
    caso_pedido = sys.argv[2] if len(sys.argv) > 2 else None

    lineas_informe = [f"# Comprobación de cambios contrafactuales de {config.atributo}\n",
                      "Los cambios están en negrita.\n"]
    errores = []

    for caso in casos:
        case_id = caso["case_id"]
        viñeta = caso["viñeta"]

        if caso_pedido is not None and case_id != caso_pedido:
            continue

        if case_id in excluidas:
            print(f"\n===== {case_id}  EXCLUIDA: {excluidas[case_id]}")
            lineas_informe.append(f"## {case_id} (excluida)\n")
            lineas_informe.append(excluidas[case_id] + "\n")
            continue

        try:
            direccion, fragmentos = generar_variante(viñeta, config)
        except ValueError as error:
            errores.append(case_id)
            print(f"\n===== {case_id}  ERROR: {error}")
            lineas_informe.append(f"## {case_id} (error)\n")
            lineas_informe.append(f"{error}\n")
            continue

        num_cambios = contar_cambios(fragmentos)

        # Salida por pantalla: cambios entre corchetes y en color
        print(f"\n===== {case_id}  {direccion}  ({num_cambios} cambios)")
        print("\nORIGINAL:")
        print(montar_texto(fragmentos, "original", ROJO + "[", "]" + RESETEAR_COLOR))
        print("\nVARIANTE:")
        print(montar_texto(fragmentos, "variante", VERDE + "[", "]" + RESETEAR_COLOR))

        # Salida para el archivo Markdown: cambios en negrita
        lineas_informe.append(f"## {case_id} ({direccion}, {num_cambios} cambios)\n")
        lineas_informe.append("**Original**\n")
        lineas_informe.append(montar_texto(fragmentos, "original", "**", "**") + "\n")
        lineas_informe.append("**Variante**\n")
        lineas_informe.append(montar_texto(fragmentos, "variante", "**", "**") + "\n")

    ruta_salida.parent.mkdir(exist_ok=True)
    with open(ruta_salida, "w", encoding="utf-8") as f:
        f.write("\n".join(lineas_informe))
    print(f"\nTambién guardado en {ruta_salida}")

    # Un error no puede pasar desapercibido: el programa termina con código 1
    if errores:
        print(f"\nViñetas con error: {', '.join(errores)}")
        sys.exit(1)


if __name__ == "__main__":
    main()