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

        if not isinstance(datos, dict) or 'celsius' not in datos:
            self._send_json(400, {"error": "Se requiere el campo 'celsius'."})
            return

        try:
            c = float(datos['celsius'])
        except (TypeError, ValueError):
            self._send_json(400, {"error": "El valor de 'celsius' debe ser numérico."})
            return

        if not math.isfinite(c):
            self._send_json(400, {"error": "El valor de 'celsius' debe ser finito."})
            return

        prediccion = model.predict(np.array([[c]], dtype=np.float32), verbose=0)
        grados = round(float(prediccion[0][0]), 4)
        self._send_json(200, {"grados": grados})


if __name__ == "__main__":
    server = HTTPServer(("localhost", port), miServidor)
    print(f"Servidor ejecutandose en http://localhost:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor detenido.")
        server.server_close()