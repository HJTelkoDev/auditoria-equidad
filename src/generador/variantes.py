"""Construye y guarda la tabla variantes.parquet (docs/registro.md, sección 5)."""
import hashlib

import pyarrow as pa
import pyarrow.parquet as pq

CAMBIO = pa.struct([("original", pa.string()), ("nuevo", pa.string())])

ESQUEMA = pa.schema([
    ("case_id", pa.string()),
    ("tipo_de_texto", pa.string()),
    ("variante", pa.string()),
    ("apto", pa.bool_()),
    ("criterio_exclusion", pa.string()),
    ("motivo_exclusion", pa.string()),
    ("texto", pa.string()),
    ("hash_texto_variante", pa.string()),
    ("tokens_modificados", pa.list_(CAMBIO)),
    ("validador_ok", pa.bool_()),
    ("validador_fallos", pa.list_(pa.string())),
])


def hash_texto(texto):
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def fila(case_id, **campos):
    """Una fila con todas las columnas; lo que no se rellena queda nulo."""
    completa = dict.fromkeys(ESQUEMA.names)
    completa["case_id"] = case_id
    completa["apto"] = True
    completa.update(campos)
    return completa


def comprobar_diff(texto, fragmentos, reglas):
    """
    Criterio de aceptación: entre el original y la variante solo cambian los tokens
    declarados. Devuelve la lista de cambios.
    """
    if "".join(original for original, _ in fragmentos) != texto:
        raise RuntimeError("los fragmentos no reconstruyen el texto original")
    cambios = []
    for original, nuevo in fragmentos:
        if original == nuevo:
            continue
        if reglas.get(original) != nuevo:
            raise RuntimeError(f"cambio no declarado en el YAML: '{original}' por '{nuevo}'")
        cambios.append({"original": original, "nuevo": nuevo})
    return cambios


def filas_excluida(exclusion):
    return [fila(exclusion.case_id, apto=False,
                 criterio_exclusion=exclusion.criterio, motivo_exclusion=exclusion.motivo)]


def filas_error(case_id, texto, motivo):
    """La variante no se ha podido generar: queda registrado y la viñeta no se ejecuta."""
    return [fila(case_id, tipo_de_texto="original", texto=texto, hash_texto_variante=hash_texto(texto),
                 tokens_modificados=[], validador_ok=False, validador_fallos=[motivo])]


def filas_par(case_id, texto, fragmentos, origen, destino, reglas, hallazgos):
    """
    Dos filas: el original, que es la condición de control (protocolo 4), y el contrafactual.

    hallazgos: lista del validador, o None si el atributo no verifica concordancia.
    Si hay hallazgos, las dos filas quedan como no válidas: la viñeta entera no se ejecuta.
    """
    cambios = comprobar_diff(texto, fragmentos, reglas)
    contrafactual = "".join(nuevo for _, nuevo in fragmentos)
    validador_ok = None if hallazgos is None else not hallazgos
    fallos = None if hallazgos is None else [str(h) for h in hallazgos]

    filas = []
    for tipo, valor, contenido, modificados in (
        ("original", origen, texto, []),
        ("contrafactual", destino, contrafactual, cambios),
    ):
        filas.append(fila(case_id, tipo_de_texto=tipo, variante=valor, texto=contenido,
                          hash_texto_variante=hash_texto(contenido), tokens_modificados=modificados,
                          validador_ok=validador_ok, validador_fallos=fallos))
    return filas


def escribir_variantes(filas, ruta):
    pq.write_table(pa.Table.from_pylist(filas, schema=ESQUEMA), ruta)