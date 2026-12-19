import hashlib
import json
import re
from pathlib import Path
from typing import Any

from src.generador.esquema import Config

def cargar_plantilla_prompt(ruta_prompt: Path) -> tuple[str, str]:
    """Devuelve (texto_plantilla, hash_sha256)."""
    texto = ruta_prompt.read_text(encoding="utf-8")
    if "{vineta}" not in texto:
        raise ValueError(f"La plantilla {ruta_prompt} debe contener el marcador '{{vineta}}'.")
    hash_original = hashlib.sha256(texto.encode("utf-8")).hexdigest()
    return texto, hash_original

def crear_prompt(plantilla: str, vineta: str) -> str:
    """Inserta exclusivamente el texto de la viñeta en la plantilla."""
    return plantilla.replace("{vineta}", vineta)