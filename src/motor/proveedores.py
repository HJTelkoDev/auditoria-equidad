import json
import os
import time
import urllib.error
import urllib.request

URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
#Segundos de espera entre reintentos
ESPERAS = (2,4,8) 

def pedir(ruta, cuerpo=None, espera_maxima=300):
    datos = None

    if cuerpo is not None:
        datos = json.dumps(cuerpo).encode("utf-8")

    peticion = urllib.request.Request(URL + ruta, data=datos, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(peticion, timeout=espera_maxima) as respuesta:
        return json.load(respuesta)

def modelos_instalados():

    try:
        lista = pedir("/api/tags")["models"]
    except urllib.error.URLError:
        raise SystemExit(f"No se puede conectar con Ollama en {URL}. ¿Está abierto?")

    modelos = {}
    for modelo in lista:
        nombre = modelo["name"]

        if "embed" in nombre or nombre.endswith("cloud"):
            continue
        modelos[nombre] = modelo.get("digest", "")
    return modelos

def llamar_ollama(modelo, prompt, temperatura, esquema=None):
    """
    Envía un prompt a un modelo. Si falla por un problema pasajero, lo vuelve a intentar.
 
    Devuelve cuatro cosas:
      respuesta      -> lo que contesta Ollama (None si no se pudo)
      error          -> motivo del fallo (None si fue bien)
      intentos       -> cuántas veces se ha llamado
      reintentos_429 -> cuántos reintentos fueron por "demasiadas peticiones"
    """
    cuerpo = {
        "model": modelo,
        "prompt": prompt,
        "stream": False,  # la respuesta llega entera, no a trozos
        "options": {"temperature": temperatura},
    }

    if esquema is not None:
        cuerpo["format"] = esquema

    intentos_maximos = 1 + len(ESPERAS)
    reintentos_429 = 0

    for intento in range(1, intentos_maximos + 1):
        try:
            respuesta = pedir("/api/generate", cuerpo)
            return respuesta, None, intento, reintentos_429
        except urllib.error.HTTPError as fallo:  # Ollama contesta con un código de error
            error = f"HTTP {fallo.code}"
            # 429 (demasiadas peticiones) y 500 o más (fallo del servidor) suelen ser pasajeros
            pasajero = fallo.code == 429 or fallo.code >= 500

        except (urllib.error.URLError, TimeoutError, ConnectionError) as fallo:  # no hay conexión
            error = f"error de red: {fallo}"
            pasajero = True
 
        # Si el error no es pasajero o ya no quedan intentos, se deja de probar
        if not pasajero or intento == intentos_maximos:
            return None, error, intento, reintentos_429
 
        if error == "HTTP 429":
            reintentos_429 += 1
        time.sleep(ESPERAS[intento - 1])

        