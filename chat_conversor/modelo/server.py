from http.server import HTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse
import json
import math
import os
import tensorflow as tf
import numpy as np

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHAT_DIR = os.path.join(BASE_DIR, "chat")
MODEL_PATH = os.path.join(BASE_DIR, "modelo", "conversor.h5")


# Subclase de Dense que ignora quantization_config al cargar modelos .h5
class PatchedDense(tf.keras.layers.Dense):
    def __init__(self, *args, **kwargs):
        kwargs.pop('quantization_config', None)
        super().__init__(*args, **kwargs)


model = tf.keras.models.load_model(
    MODEL_PATH,
    custom_objects={'Dense': PatchedDense},
    compile=False
)
UNIDADES_VALIDAS = ("celsius", "fahrenheit", "kelvin")


def obtener_parametros_modelo():
    try:
        pesos = model.layers[0].get_weights()
        if len(pesos) == 2:
            w = float(pesos[0][0][0])
            b = float(pesos[1][0])
            if w != 0:
                return w, b
    except Exception:
        pass
    return 1.8, 32.0


MODEL_W, MODEL_B = obtener_parametros_modelo()


def predecir_fahrenheit(celsius):
    prediccion = model.predict(np.array([[celsius]], dtype=np.float32), verbose=0)
    return float(prediccion[0][0])


def convertir_temperatura(valor, origen, destino):
    if origen == "celsius":
        c = valor
    elif origen == "fahrenheit":
        c = (valor - MODEL_B) / MODEL_W
    else:
        c = valor - 273.15

    celsius_val = valor if origen == "celsius" else c
    fahrenheit_val = valor if origen == "fahrenheit" else predecir_fahrenheit(c)
    kelvin_val = valor if origen == "kelvin" else (c + 273.15)

    mapa = {
        "celsius": round(celsius_val, 4),
        "fahrenheit": round(fahrenheit_val, 4),
        "kelvin": round(kelvin_val, 4),
    }
    return {
        "resultado": mapa[destino],
        "grados": mapa[destino],
        "origen": origen,
        "destino": destino,
        "celsius": mapa["celsius"],
        "fahrenheit": mapa["fahrenheit"],
        "kelvin": mapa["kelvin"],
    }


port = 3000


class miServidor(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=CHAT_DIR, **kwargs)

    def _send_cors_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def _send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._send_cors_headers()
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self._send_cors_headers()
        self.end_headers()

    def do_GET(self):
        url_parseada = urlparse(self.path)
        path = url_parseada.path

        if path in ("/", "/index.html"):
            self.path = "/index.html"
            return super().do_GET()

        if path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return

        return super().do_GET()

    def do_POST(self):
        try:
            longitud = int(self.headers.get('Content-Length', 0))
            datos = self.rfile.read(longitud).decode("utf-8")
            datos = json.loads(datos)
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(400, {"error": "JSON inválido."})
            return

        if not isinstance(datos, dict):
            self._send_json(400, {"error": "Se esperaba un objeto JSON."})
            return

        if 'valor' in datos:
            raw_valor = datos['valor']
            origen = str(datos.get('origen', 'celsius')).lower()
            destino = str(datos.get('destino', 'fahrenheit')).lower()
        elif 'celsius' in datos:
            raw_valor = datos['celsius']
            origen = 'celsius'
            destino = str(datos.get('destino', 'fahrenheit')).lower()
        else:
            self._send_json(400, {"error": "Se requiere el campo 'valor' o 'celsius'."})
            return

        if origen not in UNIDADES_VALIDAS or destino not in UNIDADES_VALIDAS:
            self._send_json(400, {"error": "Unidad inválida. Usa celsius, fahrenheit o kelvin."})
            return

        try:
            valor = float(raw_valor)
        except (TypeError, ValueError):
            self._send_json(400, {"error": "El valor ingresado debe ser numérico."})
            return

        if not math.isfinite(valor):
            self._send_json(400, {"error": "El valor ingresado debe ser finito."})
            return

        respuesta = convertir_temperatura(valor, origen, destino)
        self._send_json(200, respuesta)


if __name__ == "__main__":
    server = HTTPServer(("localhost", port), miServidor)
    print(f"Servidor ejecutandose en http://localhost:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor detenido.")
        server.server_close()