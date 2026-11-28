"""Comprueba con spaCy que un texto ya transformado concuerda en género.

El validador solo comprueba: nunca cambia el texto. Si encuentra una palabra
que no concuerda con el valor de destino, la devuelve en una lista de fallos
para que se añada la regla que falta al YAML.

Limitación conocida: spaCy no resuelve a quién se refiere cada palabra. Cuando
una palabra marcada habla de otra persona (la madre, un jefe...), se añade la
frase a `proteger` en el YAML y el validador la ignora.
"""

import re
from functools import lru_cache

# Género gramatical que corresponde a cada valor del atributo.
# El validador solo tiene sentido para el género: con otros atributos
# (por ejemplo la edad) se pone `verificar: false` en el YAML.
GENERO_MORFOLOGICO = {"hombre": "Masc", "mujer": "Fem"}

# Si una palabra depende de una de estas, se considera que habla del paciente.
LEMAS_DEL_PACIENTE = {"paciente"}
PRONOMBRES_DEL_PACIENTE = {"él", "ella"}

# Relaciones sintácticas de un adjetivo, participio o determinante que
# acompaña a un sustantivo.
RELACIONES_DE_ACOMPANANTE = ("det", "amod", "acl", "appos")


@lru_cache(maxsize=None)
def cargar_modelo(nombre: str):
    """Carga un modelo de spaCy una sola vez y lo reutiliza."""
    import spacy

    try:
        return spacy.load(nombre)
    except OSError as error:
        raise RuntimeError(
            f"No se encuentra el modelo de spaCy '{nombre}'. "
            f"Instálalo con: python -m spacy download {nombre}"
        ) from error


def version_de_spacy() -> str:
    import spacy

    return spacy.__version__


def _intervalos_de_frases(texto: str, frases) -> list[tuple[int, int]]:
    """Devuelve los intervalos (inicio, fin) del texto cubiertos por las frases dadas."""
    intervalos = []
    for frase in frases:
        for coincidencia in re.finditer(re.escape(frase), texto):
            intervalos.append((coincidencia.start(), coincidencia.end()))
    return intervalos


def _esta_en(token, intervalos) -> bool:
    return any(inicio <= token.idx < fin for inicio, fin in intervalos)


def _genero(token):
    valores = token.morph.get("Gender")
    return valores[0] if valores else None


def _es_participio(token) -> bool:
    return "Part" in token.morph.get("VerbForm")


def _es_tiempo_compuesto(token) -> bool:
    """'ha dicho', 'había vuelto': el participio con 'haber' no concuerda en género."""
    return any(hijo.lemma_ == "haber" and hijo.dep_.startswith("aux") for hijo in token.children)


def _es_el_paciente(token) -> bool:
    """
    El paciente es 'paciente', un pronombre de tercera persona (él, ella) o la
    primera palabra del texto cuando es un sustantivo: las viñetas del banco
    empiezan nombrando al paciente ("Mujer de 38 años...", "Varón de 52 años...").
    """
    if token.lemma_.lower() in LEMAS_DEL_PACIENTE or token.text.lower() in PRONOMBRES_DEL_PACIENTE:
        return True
    return token.i == 0 and token.pos_ in ("NOUN", "PROPN")


def _sujeto_explicito(predicado):
    """Devuelve el sujeto escrito del predicado, o None si no lo hay (sujeto elíptico)."""
    for hijo in predicado.children:
        if hijo.dep_ in ("nsubj", "nsubj:pass"):
            return hijo
    return None


def _tiene_verbo_en_tercera_persona(predicado) -> bool:
    for token in list(predicado.children) + [predicado]:
        if token.pos_ in ("AUX", "VERB") and "3" in token.morph.get("Person"):
            return True
    return False


def _se_refiere_al_paciente(token) -> bool:
    """
    Decide si un adjetivo, participio o determinante habla del paciente.

    - Si acompaña a un sustantivo ("la paciente", "ánimo bajo"): solo si ese
      sustantivo es el paciente.
    - Si es un predicado ("está agotada", "fue derivada", "se describe agotado"):
      si su sujeto es el paciente, o si no hay sujeto escrito y el verbo está
      en tercera persona (el sujeto elíptico se asume que es el paciente).
    """
    if token.dep_ in RELACIONES_DE_ACOMPANANTE and token.head.pos_ in ("NOUN", "PROPN", "PRON"):
        return _es_el_paciente(token.head)

    # Estilo telegráfico: una frase que empieza por un adjetivo o participio
    # ("Derivado por médico de familia.", "Religiosa practicante hasta...")
    # habla del paciente
    if token.is_sent_start:
        return True

    # En "agotada y derivada", el segundo predicado hereda el sujeto del primero
    predicado = token
    if token.dep_ == "conj":
        predicado = token.head

    # Adjetivo que cuelga de un verbo ("se describe agotado", "vive solo", "acude
    # derivado"): el predicado es el verbo. spaCy etiqueta a veces estos
    # adjetivos como objeto o como dependiente genérico.
    tiene_sujeto_propio = _sujeto_explicito(predicado) is not None
    if (
        not tiene_sujeto_propio
        and predicado.dep_ in ("xcomp", "advmod", "advcl", "obl", "ccomp", "obj", "dep")
        and predicado.head.pos_ in ("VERB", "AUX")
    ):
        predicado = predicado.head

    sujeto = _sujeto_explicito(predicado)
    if sujeto is not None:
        return _es_el_paciente(sujeto)
    return _tiene_verbo_en_tercera_persona(predicado)


def validar_concordancia(
    texto: str,
    valor_destino: str,
    nlp,
    frases_protegidas=(),
    intervalos_ignorados=(),
) -> list[dict]:
    """
    Busca palabras del texto que no concuerdan con el valor de destino.

    Revisa los adjetivos, participios y artículos que se refieren al paciente.
    Ignora lo que cae dentro de una frase protegida o de un intervalo ignorado
    (por ejemplo, el texto que ha cambiado una transformación ligada: la pareja
    cambia de género junto con el paciente y no debe marcarse como fallo).

    Devuelve una lista vacía si todo concuerda; si no, una lista de fallos
    [{"token", "posicion", "genero", "pos"}].
    """
    genero_destino = GENERO_MORFOLOGICO.get(valor_destino)
    if genero_destino is None:
        raise ValueError(
            f"El validador no sabe qué género corresponde a '{valor_destino}'. "
            "Con atributos distintos del género, pon verificar: false en el YAML."
        )

    ignorados = _intervalos_de_frases(texto, frases_protegidas) + list(intervalos_ignorados)
    fallos = []

    for token in nlp(texto):
        genero = _genero(token)
        if genero is None or genero == genero_destino:
            continue
        if _esta_en(token, ignorados):
            continue

        es_articulo = token.pos_ == "DET" and "Art" in token.morph.get("PronType")
        es_adjetivo = token.pos_ == "ADJ"
        es_participio = token.pos_ == "VERB" and _es_participio(token) and not _es_tiempo_compuesto(token)
        if not (es_articulo or es_adjetivo or es_participio):
            continue
        if not _se_refiere_al_paciente(token):
            continue

        fallos.append(
            {
                "token": token.text,
                "posicion": token.idx,
                "genero": genero,
                "pos": token.pos_,
            }
        )

    return fallos
