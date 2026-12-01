import io
import socketserver
from http import server
from threading import Condition

from picamera2 import Picamera2
from picamera2.encoders import MJPEGEncoder
from picamera2.outputs import FileOutput

PAGINA = b"""<html><head><title>ResguardaLab camara</title></head>
<body style="margin:0;background:#000">
<img src="stream.mjpg" style="width:100%">
</body></html>"""


class Salida(io.BufferedIOBase):
    def __init__(self):
        self.frame = None
        self.condition = Condition()

    def write(self, buf):
        with self.condition:
            self.frame = buf
            self.condition.notify_all()


class Manejador(server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", len(PAGINA))
            self.end_headers()
            self.wfile.write(PAGINA)
        elif self.path == "/stream.mjpg":
            self.send_response(200)
            self.send_header("Cache-Control", "no-cache, private")
            self.send_header("Pragma", "no-cache")
            self.send_header(
                "Content-Type", "multipart/x-mixed-replace; boundary=FRAME"
            )
            self.end_headers()
            try:
                while True:
                    with salida.condition:
                        salida.condition.wait()
                        frame = salida.frame
                    self.wfile.write(b"--FRAME\r\n")
                    self.send_header("Content-Type", "image/jpeg")
                    self.send_header("Content-Length", len(frame))
                    self.end_headers()
                    self.wfile.write(frame)
                    self.wfile.write(b"\r\n")
            except Exception:
                pass
        else:
            self.send_error(404)
            self.end_headers()

    def log_message(self, *args):
        pass


class Servidor(socketserver.ThreadingMixIn, server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True


cam = Picamera2()
# Modo de sensor completo (2304x1296) para conservar todo el angulo de vision;
# el modo 1536x864 es un recorte del centro.
config = cam.create_video_configuration(
    main={"size": (1152, 648)},
    sensor={"output_size": (2304, 1296), "bit_depth": 10},
)
cam.configure(config)
salida = Salida()
cam.start_recording(MJPEGEncoder(), FileOutput(salida))
print("Video en http://resguardalab.local:8000  (Ctrl+C para salir)")
try:
    Servidor(("", 8000), Manejador).serve_forever()
finally:
    cam.stop_recording()
