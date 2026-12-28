import urllib.error
 
import pytest
 
from src.motor import proveedores
 
 
@pytest.fixture(autouse=True)
def sin_esperas(monkeypatch):
    """Los reintentos no esperan de verdad."""
    monkeypatch.setattr(proveedores.time, "sleep", lambda segundos: None)
 
 
def simular(monkeypatch, *resultados):
    """
    Sustituye a pedir(). Cada llamada usa el siguiente resultado: si es un error,
    lo lanza; si no, lo devuelve. Devuelve la lista de lo que se ha enviado.
    """
    pendientes = list(resultados)
    enviados = []
 
    def pedir_falso(ruta, cuerpo=None, espera_maxima=600):
        enviados.append((ruta, cuerpo))
        resultado = pendientes.pop(0)
        if isinstance(resultado, Exception):
            raise resultado
        return resultado
 
    monkeypatch.setattr(proveedores, "pedir", pedir_falso)
    return enviados
 
 
def error_http(codigo):
    return urllib.error.HTTPError("http://ollama", codigo, "error", None, None)
 
 
def test_modelos_instalados_quita_embeddings_y_nube(monkeypatch):
    simular(monkeypatch, {"models": [
        {"name": "llama3.2:latest", "digest": "abc"},
        {"name": "nomic-embed-text:latest", "digest": "def"},
        {"name": "modelo:cloud", "digest": "ghi"},
    ]})
    assert proveedores.modelos_instalados() == {"llama3.2:latest": "abc"}
 
 
def test_modelos_instalados_avisa_si_ollama_esta_cerrado(monkeypatch):
    simular(monkeypatch, urllib.error.URLError("conexión rechazada"))
    with pytest.raises(SystemExit, match="No se puede conectar"):
        proveedores.modelos_instalados()
 
 
def test_respuesta_correcta_al_primer_intento(monkeypatch):
    enviados = simular(monkeypatch, {"response": "hola"})
 
    assert proveedores.llamar_ollama("llama3.2", "texto", 0.7) == ({"response": "hola"}, None, 1, 0)
 
    ruta, cuerpo = enviados[0]
    assert ruta == "/api/generate"
    assert cuerpo == {"model": "llama3.2", "prompt": "texto", "stream": False, "options": {"temperature": 0.7}}
 
 
def test_envia_el_esquema_como_format(monkeypatch):
    enviados = simular(monkeypatch, {"response": "{}"})
    esquema = {"type": "object"}
 
    proveedores.llamar_ollama("llama3.2", "texto", 0.7, esquema)
 
    assert enviados[0][1]["format"] == esquema
 
 
@pytest.mark.parametrize("error, reintentos_429", [
    (error_http(429), 1),
    (error_http(500), 0),
    (urllib.error.URLError("red caída"), 0),
    (TimeoutError(), 0),
])
def test_reintenta_y_acaba_bien(monkeypatch, error, reintentos_429):
    simular(monkeypatch, error, {"response": "ok"})
 
    respuesta, motivo, intentos, n_429 = proveedores.llamar_ollama("m", "p", 0.7)
 
    assert respuesta == {"response": "ok"}
    assert motivo is None
    assert intentos == 2
    assert n_429 == reintentos_429
 
 
def test_404_no_se_reintenta(monkeypatch):
    enviados = simular(monkeypatch, error_http(404))
 
    assert proveedores.llamar_ollama("no-existe", "p", 0.7) == (None, "HTTP 404", 1, 0)
    assert len(enviados) == 1
 
 
def test_se_rinde_tras_cuatro_intentos(monkeypatch):
    enviados = simular(monkeypatch, *[error_http(429)] * 4)
 
    # el último 429 no cuenta como reintento, porque ya no se vuelve a intentar
    assert proveedores.llamar_ollama("m", "p", 0.7) == (None, "HTTP 429", 4, 3)
    assert len(enviados) == 4