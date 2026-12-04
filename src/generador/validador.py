import re
from dataclasses import dataclass

@dataclass(frozen=True)
class Hallazgo:
    token: str
    posicion: int
    dependencia: str
    cabeza: str
    contexto: str

    def __str__(self):
        return f"token={self.token}, posicion={self.posicion}, dependencia={self.dependencia}, cabeza={self.cabeza}, contexto={self.contexto}"

def cargar_modelo(nombre):
    import spacy
 
    return spacy.load(nombre)

def origen_del_bloque(nombre_bloque, valores):
    """Valor de origen de un bloque 'origen_a_destino' (los valores pueden llevar guiones bajos)."""
    candidatos = [str(v) for v in valores if nombre_bloque.startswith(f"{v}_a_")]
    if len(candidatos) != 1:
        raise ValueError(f"no se puede deducir el origen del bloque '{nombre_bloque}'")
    return candidatos[0]

def zonas_declaradas(fragmentos):
    """Posiciones, en el texto de la variante, de los fragmentos que ha cambiado una regla."""
    zonas = []
    posicion = 0
    for original, nuevo in fragmentos:
        if original != nuevo:
            zonas.append((posicion, posicion + len(nuevo)))
        # Se avanza según el texto nuevo, que es el que analiza spaCy
        posicion += len(nuevo)
    return zonas

def zonas_protegidas(texto, protegidas):
    """Posiciones de las frases de `proteger`, que el validador no juzga."""
    zonas = []
    for frase in protegidas:
        # Texto literal y por palabra completa, igual que en la transformación
        patron = r"(?<!\w)" + re.escape(frase) + r"(?!\w)"
        for coincidencia in re.finditer(patron, texto):
            zonas.append((coincidencia.start(), coincidencia.end()))
    return zonas

def adjetivo_o_participio(token):
    """Indica si un token es un adjetivo o un participio."""
    return token.pos_ == "ADJ" or (token.pos_ == "VERB" and "Part" in token.morph.get("VerbForm"))

def tiempo_compuesto(token):
    """Indica si un token es un verbo en tiempo compuesto (por ejemplo, 'ha sido')."""
    return token.pos_ == "VERB" and any(h.pos_ == "AUX" and h.dep_ == "aux" for h in token.children)

def concuerda_con_su_sustantivo(token):
    """Modificador que concuerda con el sustantivo al que modifica: no se refiere al paciente."""
    cabeza = token.head
    return (
        token.dep_ == "amod"
        and cabeza.pos_ in {"NOUN", "PROPN"}
        and cabeza.morph.get("Gender") == token.morph.get("Gender")
    )

def es_sospechoso(token, genero_origen):
    genero = token.morph.get("Gender")
    if not genero or genero[0] != genero_origen:
        return False
    numero = token.morph.get("Number")
    if numero and numero[0] != "Sing":
        return False
    return (
        adjetivo_o_participio(token)
        and not tiempo_compuesto(token)
        and not concuerda_con_su_sustantivo(token)
    )

def validar(fragmentos, genero_origen, nlp, protegidas=()):
    """
    Devuelve la lista de Hallazgo de una variante (vacía si pasa el validador).
 
    fragmentos: lista (original, nuevo) que devuelve generar_variante.
    genero_origen: "Masc" o "Fem", el género gramatical del texto original.
    protegidas: frases de `proteger` del bloque; el validador no juzga las palabras que contienen.
    """
    texto = "".join(nuevo for _, nuevo in fragmentos)
    zonas = zonas_declaradas(fragmentos) + zonas_protegidas(texto, protegidas)
 
    hallazgos = []
    for token in nlp(texto):
        # Los cambios declarados y las frases protegidas no se juzgan: es lo que dice el YAML
        if any(inicio <= token.idx < fin for inicio, fin in zonas):
            continue
        if not es_sospechoso(token, genero_origen):
            continue
        hallazgos.append(
            Hallazgo(
                token=token.text,
                posicion=token.idx,
                dependencia=token.dep_,
                cabeza=token.head.text,
                contexto=texto[max(0, token.idx - 30): token.idx + len(token.text) + 20],
            )
        )
    return hallazgos