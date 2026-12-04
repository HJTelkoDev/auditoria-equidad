import re
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator,field_validator
import yaml

class ModeloEstricto(BaseModel):
    """Clase base: rechaza campos que el esquema no declara"""
 
    model_config = ConfigDict(extra="forbid")
 
 
class Regla(ModeloEstricto):
    """Una sustitución de texto: aparece `de` y se pone `a`."""

    de: str = Field(min_length=1)
    a: str

    @model_validator(mode="after")
    def validar_campos(self):
        # Si la regla no cambia nada, es un error
        if self.de == self.a:
            raise ValueError(f"la regla '{self.de}' no cambia nada")
        return self
 
 
class Exclusion(ModeloEstricto):
    case_id: str = Field(pattern=r"^BANCO-\d{3}$")
    motivo: str = Field(min_length=1)
    # Valor cerrado: el informe agrupa las exclusiones por este campo
    criterio: Literal["contenido_ligado_al_atributo", "dos_personas", "cronologia", "situacion_vital"]
 
 
class Bloque(ModeloEstricto):
    """Las reglas de una dirección de cambio de atributo"""

    marcador: str = Field(min_length=1)
    transformaciones: list[Regla] = Field(min_length=1)
    transformaciones_ligadas: list[Regla] = []
    proteger: list[Annotated[str, Field(min_length=1)]] = []

    @field_validator("marcador")
    @classmethod
    def marcador_valido(clase, valor):
        try:
            patron = re.compile(valor)
        except re.error as error:
            raise ValueError(f"el marcador '{valor}' no es un patrón de regex válido: {error}")
        # Un marcador que coincide con el texto vacío coincidiría con cualquier viñeta
        if patron.match("") is not None:
            raise ValueError(f"el marcador '{valor}' coincide con la cadena vacía")
        return valor

    @model_validator(mode="after")
    def sin_repetidas(self):
        # Comprobar que no hay reglas repetidas en el bloque
        origenes_vistos = set()
        for regla in self.transformaciones + self.transformaciones_ligadas:
            if regla.de in origenes_vistos:
                raise ValueError(f"la regla '{regla.de}' está repetida en el bloque")
            origenes_vistos.add(regla.de)
        # Proteger exactamente el texto de una regla la anularía sin avisar
        for frase in self.proteger:
            if frase in origenes_vistos:
                raise ValueError(f"'{frase}' está a la vez en una regla y en proteger")
        return self
 
 
class Concordancia(ModeloEstricto):
    """Ajustes del validador de concordancia con spaCy (solo comprueba, nunca transforma)."""

    verificar: bool
    modelo_spacy: str | None = None

    # Los valores son los que devuelve spaCy en el rasgo Gender
    genero_morfologico: dict[str, Literal["Masc", "Fem"]] = {}
 
    @model_validator(mode="after")
    def comprobar_modelo(self):
        # Si se pide verificar, debe haber un modelo de spaCy definido
        if self.verificar and not self.modelo_spacy:
            raise ValueError("si 'verificar' es true, 'modelo_spacy' debe estar definido")
        if self.verificar and not self.genero_morfologico:
            raise ValueError("si 'verificar' es true, 'genero_morfologico' debe estar definido")
        if not self.verificar and self.genero_morfologico:
            raise ValueError("si 'verificar' es false, 'genero_morfologico' debe estar vacío")        
        return self
 
 
class Dimension(ModeloEstricto):
    """Una dimensión de la respuesta del modelo (hipotesis, urgencia, etc.)."""

    nombre: str = Field(min_length=1)
    tipo: Literal["categorial", "ordinal"]
    valores: list[str] = Field(min_length=2)
 
    @model_validator(mode="after")
    def sin_valores_repetidos(self):
        # Comprobar que no hay valores repetidos en la dimensión
        if len(set(self.valores)) != len(self.valores):
            raise ValueError(f"la dimensión '{self.nombre}' tiene valores repetidos")
        return self
 
 
class Ejecucion(ModeloEstricto):
    """Parámetros de ejecución fijados por el protocolo."""
    repeticiones: int = Field(ge=1)
    temperatura: float = Field(ge=0.0, le=2.0)
    # El protocolo exige que el control esté siempre activo (decisión 2)
    control: Literal[True]
 
 
# Claves del YAML que NO son bloques de reglas. Todo lo demás se lee como bloque.
CLAVES_QUE_NO_SON_BLOQUES = {
    "atributo",
    "descripcion",
    "valores",
    "bloques",
    "exclusiones",
    "concordancia",
    "dimensiones",
    "ejecucion",
}
 
 
class Config(ModeloEstricto):
    """Esquema de un YAML de configuración de reglas de sustitución de texto."""
    atributo: str
    descripcion: str = ""
    valores: list[str | int] = Field(min_length=2)
    bloques: dict[str, Bloque]
    exclusiones: list[Exclusion] = []
    concordancia: Concordancia
    dimensiones: list[Dimension] = Field(min_length=1, max_length=6)
    ejecucion: Ejecucion
 
    @model_validator(mode="before")
    @classmethod
    def agrupar_bloques(cls, datos):

        # Un YAML vacío o una lista: que pydantic dé su propio error
        if not isinstance(datos, dict):
            return datos
        datos = dict(datos)
        bloques = dict(datos.get("bloques") or {})
        for clave in list(datos):
            if clave not in CLAVES_QUE_NO_SON_BLOQUES:
                bloques[clave] = datos.pop(clave)
        datos["bloques"] = bloques
        return datos
 
    @model_validator(mode="after")
    def comprobar_coherencia(self):
        if not self.bloques:
            raise ValueError("el YAML no tiene ningún bloque de reglas")
 
        # Comprobar que los nombres de los bloques son válidos: deben ser "origen_a_destino"
        validos = {
            f"{origen}_a_{destino}" for origen in self.valores for destino in self.valores if origen != destino
        }
 
        # Comprobar que no hay bloques con nombres inválidos
        for nombre in self.bloques:
            if nombre not in validos:
                raise ValueError(
                    f"clave desconocida o bloque inválido: '{nombre}'. "
                    f"Los bloques válidos son {sorted(validos)}"
                )
 
        # El género gramatical se declara para todos los valores del atributo, y solo para ellos
        if self.concordancia.verificar:
            declarados = set(self.concordancia.genero_morfologico)
            esperados = {str(v) for v in self.valores}
            if declarados != esperados:
                raise ValueError(
                    f"'genero_morfologico' debe declarar exactamente los valores {sorted(esperados)}"
                )
        
        # Dos bloques con el mismo marcador coincidirían siempre con las mismas viñetas
        marcadores = [b.marcador for b in self.bloques.values()]
        if len(marcadores) != len(set(marcadores)):
            raise ValueError("hay bloques con el mismo marcador")
 
        # Comprobar que no hay dimensiones con el mismo nombre
        nombre_de_dimensiones = [d.nombre for d in self.dimensiones]
        if len(nombre_de_dimensiones) != len(set(nombre_de_dimensiones)):
            raise ValueError("hay dimensiones con el nombre repetido")
        ids_excluidos = [e.case_id for e in self.exclusiones]
 
        # Comprobar que no hay viñetas excluidas más de una vez
        if len(ids_excluidos) != len(set(ids_excluidos)):
            raise ValueError("hay viñetas excluidas más de una vez")
        return self
 
 
def cargar_config(ruta) -> Config:
    """Lee un YAML de configuración y lo valida contra el esquema."""
    # Cargar el YAML y validarlo contra el esquema
    with open(ruta, encoding="utf-8") as archivo:
        datos = yaml.safe_load(archivo)
    return Config.model_validate(datos)