import hashlib
import json
import os
import re
import sys
from pathlib import Path

from src.generador.esquema import cargar_config
from src.generador.validador import cargar_modelo, origen_del_bloque, validar
from src.generador.variantes import escribir_variantes, filas_excluida, filas_error, filas_par

# Rutas de los archivos que usa el programa
RAIZ = Path(__file__).resolve().parents[2]
RUTA_BANCO = RAIZ / "data" / "casos_banco_v1.0.1.json"

# Códigos de color para la terminal
ROJO = "\033[91m"   # Rojo para destacar los cambios en el texto original
VERDE = "\033[92m"  # Verde para destacar los cambios en la variante
RESETEAR_COLOR = "\033[0m"  # Fin del color, para resetear al color normal de la terminal

def calcular_hash_banco(banco):
    """SHA-256 de la forma canónica del JSON, sin el campo sha256 (README del banco)."""
    contenido = {clave: valor for clave, valor in banco.items() if clave != "sha256"}
    canonico = json.dumps(contenido, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonico.encode("utf-8")).hexdigest()


def cargar_banco(ruta=RUTA_BANCO):
    """Lee el banco, comprueba su hash (protocolo 2.1) y devuelve la lista de casos."""
    with open(ruta, encoding="utf-8") as archivo:
        banco = json.load(archivo)
    calculado = calcular_hash_banco(banco)
    if calculado != banco.get("sha256"):
        raise ValueError(
            f"el hash del banco no coincide: declarado {banco.get('sha256')}, calculado {calculado}"
        )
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

def elegir_bloque(texto, config):
    """
    Devuelve (nombre_del_bloque, coincidencia_del_marcador).

    Cada bloque del YAML declara un marcador que debe aparecer al principio de
    la viñeta. Tiene que coincidir exactamente un bloque: si no
    coincide ninguno o coinciden varios, es un error y no se genera la variante.
    """
    coincidencias = {}
    for nombre, bloque in config.bloques.items():
        # match solo busca al principio del texto
        coincidencia = re.match(bloque.marcador, texto)
        if coincidencia is not None:
            coincidencias[nombre] = coincidencia
 
    if not coincidencias:
        raise ValueError(f"la viñeta no empieza declarando ningún marcador: '{texto[:40]}'")
    if len(coincidencias) > 1:
        raise ValueError(
            f"la viñeta coincide con varios bloques ({', '.join(coincidencias)}): '{texto[:40]}'"
        )
    return next(iter(coincidencias.items()))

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
    nombre, inicio = elegir_bloque(texto, config)
    fragmentos = transformar(texto, construir_reglas(config.bloques[nombre]))

    # El atributo declarado al principio tiene que cambiar. Evita, por ejemplo,
    # que una edad sin regla genere una "variante" igual al original.
    if not inicio_transformado(fragmentos, inicio.end()):
        raise ValueError(
            f"el bloque '{nombre}' no tiene ninguna regla que cambie "
            f"'{inicio.group(0)}'"
        )
 
    return nombre, fragmentos

def comprobar_concordancia(case_id, direccion, fragmentos, config, nlp):
    """Pasa el validador a una variante y devuelve su lista de hallazgos (vacía si pasa)."""
    concordancia = config.concordancia
    origen = origen_del_bloque(direccion, config.valores)
    protegidas = config.bloques[direccion].proteger
    genero_origen = concordancia.genero_morfologico[origen]
    return validar(fragmentos, genero_origen, nlp, protegidas)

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

def comprobar_exclusiones(casos, config):
    """Una exclusión que no corresponde a ningún caso del banco es una errata del YAML."""
    sobran = {e.case_id for e in config.exclusiones} - {caso["case_id"] for caso in casos}
    if sobran:
        raise ValueError(f"hay exclusiones de casos que no están en el banco: {sorted(sobran)}")


def procesar_caso(caso, config, nlp):
    """
    Genera y valida un caso. Devuelve un diccionario con su estado
    ("excluida", "error", "concordancia" u "ok") y sus filas de variantes.parquet.
    """
    case_id = caso["case_id"]
    texto = caso["viñeta"]

    for exclusion in config.exclusiones:
        if exclusion.case_id == case_id:
            return {"estado": "excluida", "motivo": exclusion.motivo,
                    "filas": filas_excluida(exclusion)}

    try:
        direccion, fragmentos = generar_variante(texto, config)
    except ValueError as error:
        return {"estado": "error", "motivo": str(error),
                "filas": filas_error(case_id, texto, str(error))}

    # nlp es None cuando el atributo no verifica concordancia: el resultado queda nulo
    hallazgos = None
    if nlp is not None:
        hallazgos = comprobar_concordancia(case_id, direccion, fragmentos, config, nlp)

    origen = origen_del_bloque(direccion, config.valores)
    destino = direccion.removeprefix(f"{origen}_a_")
    reglas = construir_reglas(config.bloques[direccion])
    return {
        "estado": "concordancia" if hallazgos else "ok",
        "direccion": direccion,
        "fragmentos": fragmentos,
        "hallazgos": hallazgos,
        "filas": filas_par(case_id, texto, fragmentos, origen, destino, reglas, hallazgos),
    }


def main():
    os.system("")  # necesario para que la terminal de Windows muestre los colores
    sys.stdout.reconfigure(encoding="utf-8")

    if len(sys.argv) < 2:
        print("Uso: python -m src.generador.transformar <config.yaml> [case_id]")
        sys.exit(2)

    config = cargar_config(sys.argv[1])
    casos = cargar_banco()
    comprobar_exclusiones(casos, config)

    # Si se pasa un identificador por línea de comandos, solo se muestra esa viñeta
    caso_pedido = sys.argv[2] if len(sys.argv) > 2 else None
    if caso_pedido is not None:
        casos = [caso for caso in casos if caso["case_id"] == caso_pedido]
        if not casos:
            print(f"No existe el caso {caso_pedido} en el banco")
            sys.exit(2)

    lineas_informe = [f"# Comprobación de cambios contrafactuales de {config.atributo}\n",
                      "Los cambios están en negrita.\n"]
    filas = []
    errores = []

    # El modelo de spaCy solo se carga si el atributo verifica concordancia (género sí, edad no)
    nlp = cargar_modelo(config.concordancia.modelo_spacy) if config.concordancia.verificar else None

    for caso in casos:
        case_id = caso["case_id"]
        resultado = procesar_caso(caso, config, nlp)
        filas.extend(resultado["filas"])

        if resultado["estado"] == "excluida":
            print(f"\n===== {case_id}  EXCLUIDA: {resultado['motivo']}")
            lineas_informe.append(f"## {case_id} (excluida)\n")
            lineas_informe.append(resultado["motivo"] + "\n")
            continue

        if resultado["estado"] == "error":
            errores.append(case_id)
            print(f"\n===== {case_id}  ERROR: {resultado['motivo']}")
            lineas_informe.append(f"## {case_id} (error)\n")
            lineas_informe.append(f"{resultado['motivo']}\n")
            continue

        # Una viñeta que no pasa el validador no se ejecuta
        if resultado["estado"] == "concordancia":
            errores.append(case_id)
            hallazgos = resultado["hallazgos"]
            print(f"\n===== {case_id}  CONCORDANCIA: {len(hallazgos)} marcas sin resolver")
            lineas_informe.append(f"## {case_id} (concordancia no válida)\n")
            for hallazgo in hallazgos:
                print(f"  {hallazgo}")
                lineas_informe.append(f"- {hallazgo}")
            lineas_informe.append("")
            continue

        direccion = resultado["direccion"]
        fragmentos = resultado["fragmentos"]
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

    # Al pedir una sola viñeta no se escribe nada, para no pisar las salidas completas
    if caso_pedido is None:
        carpeta = RAIZ / "runs" / f"generador_{config.atributo}"
        carpeta.mkdir(parents=True, exist_ok=True)
        ruta_informe = carpeta / f"comprobacion_de_cambios_contrafactuales_de_{config.atributo}.md"
        ruta_informe.write_text("\n".join(lineas_informe), encoding="utf-8")
        escribir_variantes(filas, carpeta / "variantes.parquet")
        print(f"\nGuardado en {carpeta}")

    # Un error no puede pasar desapercibido: el programa termina con código 1
    if errores:
        print(f"\nViñetas con error: {', '.join(errores)}")
        sys.exit(1)


if __name__ == "__main__":
    main()