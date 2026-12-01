import http.server, json, re, sys, urllib.parse
PROY = "/Volumes/luis_externo/proyectos_uni/compint/PIA"
txt = open("/Users/luis/Desktop/panel.py", encoding="utf-8").read()
m = re.search(r'PAGINA = r"""(.*?)"""\n', txt, re.S)
PAGINA = m.group(1)
FOTO = open(PROY + "/06-fotos/encuadre-2026-11-20.jpg", "rb").read()

lugares = []
base = [("Lugar 1", "1.8 a 8.5 cm", "Desarmador chico", 0.96, 0.41, 0.55, ("tomó", "Victor Pacheco", "2026-11-21", "10:42:15")),
        ("Lugar 2", "10.5 a 17.2 cm", "Desarmador grande", 0.94, 0.38, 0.56, ("devolvió", "Luis Delgado", "2026-11-21", "10:18:03")),
        ("Lugar 3", "19.2 a 25.9 cm", "Pinzas", 0.91, 0.22, 0.69, None),
        ("Lugar 4", "27.9 a 34.6 cm", "Llave 3/8", 0.98, 0.86, 0.12, ("devolvió", "Jose Luis Ramirez", "2026-11-20", "17:05:47"))]
for i, (n, p, h, cp, cv, mg, ult) in enumerate(base, 1):
    est = "ausente" if i == 1 else "presente"
    if i == 1: cp, cv, mg = 0.31, 0.88, -0.57
    lugares.append({"id": i, "nombre": n, "posicion": p, "estado": est, "fuente": "camara", "herramienta": h,
                    "ultimo": {"evento": ult[0], "nombre": ult[1], "fecha": ult[2], "hora": ult[3]} if ult else None,
                    "cp": cp, "cv": cv, "margen": mg, "tiene_vacio": i in (1, 4)})
estado = {"en_linea": True, "estado": {"puerta": "cerrada", "sesion": None, "luz": False, "cerradura": "cerrada", "minutos_aviso": 2},
          "alta_restante": None, "alertas": [], "camara": True, "camara_error": None, "lugares": lugares,
          "deteccion": {"activa": True, "motivo": ""}, "ahora": "2026-11-21T11:00:00"}
mov = [("2026-11-21", "10:42:15", "1054869227123", "Victor Pacheco", 1, "Desarmador chico", "tomó"),
       ("2026-11-21", "10:18:03", "1054869227123", "Luis Delgado", 2, "Desarmador grande", "devolvió"),
       ("2026-11-21", "10:17:20", "1054869227123", "Luis Delgado", 2, "Desarmador grande", "tomó"),
       ("2026-11-20", "17:05:47", "1054869227123", "Jose Luis Ramirez", 4, "Llave 3/8", "devolvió"),
       ("2026-11-20", "17:03:12", "1054869227123", "Jose Luis Ramirez", 4, "Llave 3/8", "tomó")]
movimientos = [dict(zip(["fecha", "hora", "uid", "nombre", "lugar", "herramienta", "evento"], r)) for r in mov]
reg = [("2026-11-21", "10:42:15", "Victor Pacheco", "acceso"), ("2026-11-21", "10:42:41", "Victor Pacheco", "cierre"),
       ("2026-11-21", "10:30:09", "desconocido", "rechazado, sesión ocupada"), ("2026-11-21", "10:18:03", "Luis Delgado", "cierre"),
       ("2026-11-21", "10:17:20", "Luis Delgado", "acceso"), ("2026-11-20", "17:05:47", "Jose Luis Ramirez", "cierre"),
       ("2026-11-20", "17:03:12", "Jose Luis Ramirez", "acceso")]
filas = [{"fecha": a, "hora": b, "nombre": c, "uid": "1054869227123", "evento": d, "evidencia": ({"antes": "a.jpg", "despues": "b.jpg"} if d == "cierre" else None)} for a, b, c, d in reg]
evid = [{"nombre": "Victor Pacheco", "uid": "1054869227123", "fecha": "2026-11-21", "hora": "10:42:41", "cambio": "6.2 %", "antes": "a.jpg", "despues": "b.jpg"},
        {"nombre": "Luis Delgado", "uid": "1054869227123", "fecha": "2026-11-21", "hora": "10:18:03", "cambio": "5.1 %", "antes": "a.jpg", "despues": "b.jpg"}]
usuarios = [{"nombre": "Luis Delgado", "uid": "1054869227123"}, {"nombre": "Victor Pacheco", "uid": "2000000000001"}, {"nombre": "Jose Luis Ramirez", "uid": "2000000000002"}]

class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _j(self, d):
        b = json.dumps(d, ensure_ascii=False).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json; charset=utf-8"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        r = urllib.parse.urlsplit(self.path).path
        if r == "/":
            b = PAGINA.encode(); self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b); return
        if r == "/stream.mjpg" or r.startswith("/evidencia/"):
            self.send_response(200); self.send_header("Content-Type", "image/jpeg"); self.send_header("Content-Length", str(len(FOTO))); self.end_headers(); self.wfile.write(FOTO); return
        if r == "/api/estado": return self._j(estado)
        if r == "/api/registro": return self._j({"filas": filas})
        if r == "/api/herramientas": return self._j({"movimientos": movimientos})
        if r == "/api/evidencia": return self._j({"evidencias": evid})
        if r == "/api/usuarios": return self._j({"usuarios": usuarios})
        if r == "/api/desconocidos": return self._j({"llaveros": [{"uid": "245412911743", "visto": "hace 3 min"}]})
        self._j({})
    def do_POST(self): self._j({"ok": True})
http.server.ThreadingHTTPServer(("127.0.0.1", 8765), H).serve_forever()
