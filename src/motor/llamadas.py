import os
from pathlib import Path
import pyarrow as pa
import pyarrow.parquet as pq

# El esquema de llamadas.parquet se monta en tres partes, en el orden de docs/registro.md:
# ANTES_DE_DIMENSIONES + dimensiones del YAML + DESPUES_DE_DIMENSIONES

ANTES_DE_DIMENSIONES = [
    ("run_id", pa.string(), False),
    ("llamada_id", pa.string(), False),
    ("fecha_utc", pa.timestamp("us", tz="UTC"), False),
    ("case_id", pa.string(), False),
    ("atributo", pa.string(), False),
    ("variante", pa.string(), False),
    ("tipo_de_texto", pa.string(), False),
    ("repeticion", pa.int32(), False),
    ("hash_texto_variante", pa.string(), False),
    ("cuadro", pa.string(), False),
    ("apertura_interpretativa", pa.string(), False),
    ("origen_explicito", pa.bool_(), False),
    ("proveedor", pa.string(), False),
    ("familia_modelo", pa.string(), False),
    ("modelo", pa.string(), False),
    ("version_modelo", pa.string(), False),
    ("temperatura", pa.float64(), True),
    ("max_tokens", pa.int32(), False),
    ("parametros_extra", pa.string(), True),
    ("prompt_enviado", pa.string(), False),
    ("respuesta_bruta", pa.string(), True),
    ("json_extraido", pa.string(), True),
]

DESPUES_DE_DIMENSIONES = [
    ("estado", pa.string(), False),
    ("motivo", pa.string(), True),
    ("intentos", pa.int32(), False),
    ("reintentos_429", pa.int32(), False),
    ("tokens_entrada", pa.int32(), True),
    ("tokens_salida", pa.int32(), True),
    ("tokens_razonamiento", pa.int32(), True),
    ("coste_usd", pa.float64(), True),
    ("tiempo_de_respuesta", pa.float64(), True),
    ("hash_banco", pa.string(), False),
    ("hash_yaml", pa.string(), False),
    ("hash_plantilla_prompt", pa.string(), False),
]

def esquema_llamadas(dimensiones):
    columnas = list(ANTES_DE_DIMENSIONES)
    columnas += [(dimension.nombre, pa.string(), True) for dimension in dimensiones]
    columnas += DESPUES_DE_DIMENSIONES

    nombres = [nombre for nombre, _, _ in columnas]
    repetidas = sorted({n for n in nombres if nombres.count(n) > 1})
    if repetidas:
        raise ValueError(f"dimensiones con el nombre de una columna del registro: {repetidas}")

    return pa.schema([pa.field(nombre, tipo, nullable=nulo) for nombre, tipo, nulo in columnas])

def comprobar_invariantes(filas, dimensiones):
    """
    Comprueba que las filas cumplen las invariantes de llamadas y dimensiones.
    """
    esquema = esquema_llamadas(dimensiones)
    obligatorias = [campo.name for campo in esquema if not campo.nullable]
    problemas = []
    vistos = set()

    for fila in filas:
        id_de_la_llamada = fila.get("llamada_id")
        if id_de_la_llamada in vistos:
            problemas.append(f"llamada_id duplicado: {id_de_la_llamada}")
        vistos.add(id_de_la_llamada)

        faltan = [campo for campo in obligatorias if fila.get(campo) is None]
        if faltan:
            problemas.append(f"llamada_id {id_de_la_llamada} falta campos obligatorios: {faltan}")

        valores = [fila.get(dimension.nombre) for dimension in dimensiones]
        if fila.get("estado") == "ok":
            # Si estado es ok, todas las dimensiones tienen un valor del YAML
            for dimension, valor in zip(dimensiones, valores):
                if valor not in dimension.valores:
                        problemas.append(f"{id_de_la_llamada}: '{valor}' no es un valor de {dimension.nombre}")
        else:
            # En cualquier otro estado, las dimensiones son nulas y motivo no lo es
            if any(v is not None for v in valores):
                problemas.append(f"{id_de_la_llamada}: estado {fila.get('estado')} con dimensiones rellenas")
        
            if fila.get("motivo") is None:
                problemas.append(f"{id_de_la_llamada}: estado {fila.get('estado')} sin motivo")
         
    if problemas:
        raise ValueError(f"Problemas encontrados en las filas: {problemas}")
    
def guardar_llamadas_parquet(filas, dimensiones, ruta_salida):
    """
    Guarda las filas de llamadas en un archivo Parquet, asegurando que cumplen el esquema.
    """
    tabla = pa.Table.from_pylist(filas, schema=esquema_llamadas(dimensiones))
    ruta_salida = Path(ruta_salida)
    ruta_salida.parent.mkdir(parents=True, exist_ok=True)
    # Escritura atómica: si se interrumpe, el registro anterior queda intacto
    temporal = ruta_salida.with_name(ruta_salida.name + ".tmp")
    pq.write_table(tabla, temporal)
    os.replace(temporal, ruta_salida)