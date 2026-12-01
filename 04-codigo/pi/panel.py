# ResguardaLab - Equipo 6 - Cómputo Integrado (FIME-UANL)
# panel.py: panel web del gabinete (estado en vivo, video, registro, llaveros,
# lugares de herramientas y botones). Solo usa la biblioteca estándar de Python
# y picamera2 para el video (ya instalado con python3-picamera2).
#
# Arquitectura: este proceso NO toca los pines. resguardalab.py es el único que
# los controla. Se hablan por archivos en /home/equipo6_n5:
#   estado.json   lo escribe resguardalab.py y lo lee el panel
#   comandos.txt  el panel escribe las órdenes (abrir, luz); resguardalab.py las ejecuta
# La cámara sí la controla este proceso: no correr video.py al mismo tiempo.
#
# Uso:
#   python3 panel.py --crear-clave   (una vez: pide la contraseña y guarda solo su huella)
#   python3 panel.py                 (arranca en el puerto 8000)

import csv
import getpass
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import sys
import time
import urllib.parse
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
from threading import Condition, Lock
import rl_db   # base de datos SQLite compartida con resguardalab.py

HOGAR = "/home/equipo6_n5"
USUARIOS = HOGAR + "/usuarios.csv"
REGISTRO = HOGAR + "/registro.csv"
ESTADO = HOGAR + "/estado.json"
COMANDOS = HOGAR + "/comandos.txt"
LUGARES = HOGAR + "/lugares.json"
CLAVE = HOGAR + "/panel_clave.json"
PUERTO = 8000
ITERACIONES = 200000
SEGUNDOS_SIN_LATIDO = 15     # si resguardalab.py no escribe en este tiempo, se considera apagado
MAX_SEGUNDOS_ABRIR = 8
LUGARES_BASE = [             # distancias desde la pared izquierda, en cm
    ("Lugar 1", "1.8 a 8.5 cm"),
    ("Lugar 2", "10.5 a 17.2 cm"),
    ("Lugar 3", "19.2 a 25.9 cm"),
    ("Lugar 4", "27.9 a 34.6 cm"),
]

EVIDENCIA = HOGAR + "/evidencia"
EVIDENCIA_CSV = EVIDENCIA + "/evidencia.csv"
SEGUNDOS_ESTABILIZAR = 1.0   # espera mínima tras pasar el llavero (la luz se acaba de encender); la foto 'antes' se renueva hasta que abren la puerta
UMBRAL_PIXEL = 30            # diferencia de brillo (0 a 255) para considerar que un píxel cambió
UMBRAL_CAMBIO = 0.03         # fracción de la zona que debe cambiar para guardar evidencia
ZONA = (0.12, 0.18, 0.99, 0.87)  # x0, y0, x1, y1 de la zona de herramientas (fracciones); evita el reflejo (arriba), el cable (abajo) y la sombra izquierda
LENS_POSITION = 6.0          # enfoque manual en dioptrias (1 / metros). 6.0 = ~17 cm; subir para enfocar mas cerca, bajar para mas lejos
MAX_EVIDENCIAS = 1500        # se borran las más viejas al pasar de aquí
UMBRAL_DESCONOCIDO = 0.75    # un lugar dudoso donde nada se parece a la herramienta ni al lugar vacío (ambos por debajo) es un objeto desconocido

try:
    import numpy as np
except ImportError:
    np = None

bloqueo_usuarios = Lock()
bloqueo_lugares = Lock()
bloqueo_evidencia = Lock()
SESIONES_ARCHIVO = HOGAR + "/panel_sesiones.json"   # solo huellas (sha256) de tokens al azar, nunca la contrasena
SEGUNDOS_SESION = 43200      # 12 horas
sesiones = {}                # huella del token -> hora (epoch) en que vence


class PeticionInvalida(Exception):
    pass


def huella_token(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()

def cargar_sesiones():
    try:
        with open(SESIONES_ARCHIVO, encoding="utf-8") as f:
            datos = json.load(f)
        ahora = time.time()
        sesiones.update({h: float(v) for h, v in datos.items() if float(v) > ahora})
    except (OSError, ValueError, AttributeError):
        pass

def guardar_sesiones():
    ahora = time.time()
    for h in [h for h, v in sesiones.items() if v <= ahora]:
        sesiones.pop(h, None)
    try:
        escribir_json(SESIONES_ARCHIVO, dict(sesiones))
        os.chmod(SESIONES_ARCHIVO, 0o600)
    except OSError as e:
        print("No se pudo guardar las sesiones:", e)

# ---------- Contraseña (solo se guarda su huella) ----------
def escribir_json(ruta, datos):
    temporal = ruta + ".tmp"
    with open(temporal, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temporal, ruta)

def crear_clave():
    clave = getpass.getpass("Contraseña nueva del panel (no se muestra): ")
    if len(clave) < 6:
        print("Usen al menos 6 caracteres.")
        sys.exit(1)
    if getpass.getpass("Repítanla: ") != clave:
        print("No coinciden.")
        sys.exit(1)
    sal = secrets.token_bytes(16)
    huella = hashlib.pbkdf2_hmac("sha256", clave.encode("utf-8"), sal, ITERACIONES)
    escribir_json(CLAVE, {"sal": sal.hex(), "huella": huella.hex(), "iteraciones": ITERACIONES})
    os.chmod(CLAVE, 0o600)
    print("Listo. Se guardó solo la huella de la contraseña.")

def verificar_clave(texto):
    try:
        with open(CLAVE, encoding="utf-8") as f:
            datos = json.load(f)
        huella = hashlib.pbkdf2_hmac("sha256", texto.encode("utf-8"),
                                     bytes.fromhex(datos["sal"]), int(datos["iteraciones"]))
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return hmac.compare_digest(huella.hex(), datos["huella"])


# ---------- Estado del gabinete (lo escribe resguardalab.py) ----------
def minutos_desde(iso):
    try:
        return (datetime.now() - datetime.fromisoformat(iso)).total_seconds() / 60
    except (TypeError, ValueError):
        return None

def leer_estado():
    try:
        with open(ESTADO, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}

def en_linea(est):
    minutos = minutos_desde(est.get("actualizado"))
    return minutos is not None and minutos * 60 <= SEGUNDOS_SIN_LATIDO

def alertas(est, linea):
    if not linea:
        return ["resguardalab.py no responde. Revisen el servicio o el programa principal."]
    lista = []
    aviso = est.get("minutos_aviso", 2)
    ses = est.get("sesion")
    if ses:
        minutos = minutos_desde(ses.get("desde"))
        if minutos is not None and minutos > aviso:
            lista.append("La sesión de " + str(ses.get("nombre")) + " lleva " + str(int(minutos))
                         + " min (pasó el aviso de " + str(aviso) + " min).")
    ret = est.get("retenida")
    if ret:
        lista.append("Sesión retenida de " + str(ret.get("nombre")) + ": pieza equivocada o mal colocada en el lugar " + str(ret.get("lugar"))
                     + ". Esa persona puede abrir con su llavero para corregirla, o se libera desde aquí.")
    if est.get("alarma_activa"):
        lista.append("ALARMA: la puerta se abrió sin llavero (apertura sin autorización). Cierren la puerta para apagarla.")
    if est.get("puerta") == "abierta":
        minutos = minutos_desde(est.get("puerta_abierta_desde"))
        if minutos is not None and minutos > aviso:
            lista.append("La puerta lleva abierta " + str(int(minutos)) + " min.")
    return lista

def enviar_comando(accion, valor):
    est = leer_estado()
    if not en_linea(est):
        raise PeticionInvalida("resguardalab.py no responde; no se envió la orden.")
    if accion == "abrir":
        if est.get("sesion"):
            raise PeticionInvalida("Hay una sesión activa; no se abre desde el panel.")
        if not valor.isdigit() or not 1 <= int(valor) <= MAX_SEGUNDOS_ABRIR:
            raise PeticionInvalida("Segundos no válidos (de 1 a 8).")
        linea = "%.3f abrir %s" % (time.time(), valor)
    elif accion == "luz" and valor in ("on", "off"):
        linea = "%.3f luz %s" % (time.time(), valor)
    elif accion == "alta":
        if est.get("sesion"):
            raise PeticionInvalida("Hay una sesión activa; no se da de alta ahora.")
        if not valor.isdigit() or not 5 <= int(valor) <= 60:
            raise PeticionInvalida("Segundos no válidos (de 5 a 60).")
        linea = "%.3f alta %s" % (time.time(), valor)
    elif accion == "alta_cancelar":
        linea = "%.3f alta_cancelar" % time.time()
    elif accion == "liberar":
        linea = "%.3f liberar" % time.time()
    else:
        raise PeticionInvalida("Orden no válida.")
    with open(COMANDOS, "a", encoding="utf-8") as f:
        f.write(linea + "\n")


# ---------- Registro de accesos (lo escribe resguardalab.py) ----------
def leer_registro():
    if not os.path.exists(REGISTRO):
        return []
    with open(REGISTRO, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))

def vincular_evidencia(filas):
    # Cada "acceso" busca la evidencia de su sesión (mismo UID, inicio con ±2 s de diferencia).
    # Cada "cierre" o "no abrió" usa el "acceso" anterior del mismo UID.
    evidencias = leer_evidencia_csv()
    ultimo_acceso = {}
    for fila in filas:
        fila["evidencia"] = None
        uid = fila.get("uid") or ""
        try:
            momento = datetime.strptime(fila["fecha"] + " " + fila["hora"], "%Y-%m-%d %H:%M:%S")
        except (KeyError, ValueError, TypeError):
            continue
        if fila.get("evento") == "acceso":
            ultimo_acceso[uid] = momento
        elif fila.get("evento") in ("cierre", "no abrió"):
            momento = ultimo_acceso.get(uid)
        else:
            continue
        if momento is None:
            continue
        for ev in evidencias:
            try:
                inicio = datetime.fromisoformat(ev.get("sesion_inicio") or "")
            except ValueError:
                continue
            if ev.get("uid") == uid and abs((inicio - momento).total_seconds()) <= 2:
                fila["evidencia"] = {"antes": ev["antes"], "despues": ev["despues"], "cambio": ev["cambio"],
                                     "fecha": ev["fecha"], "hora": ev["hora"]}
                break
    return filas

def filtrar_registro(q, fecha, limite):
    q = q.strip().lower()
    todas = vincular_evidencia(leer_registro())   # orden cronológico, para vincular sesiones
    filas = []
    for fila in todas:
        if fecha and fila.get("fecha") != fecha:
            continue
        if q and q not in (fila.get("nombre") or "").lower() and q not in (fila.get("uid") or ""):
            continue
        filas.append(fila)
    filas.reverse()          # lo más reciente primero
    return filas[:limite]

def llaveros_desconocidos():
    conocidos = {str(u["uid"]) for u in leer_usuarios()}
    vistos = {}
    for fila in leer_registro():
        uid = fila.get("uid") or ""
        if fila.get("nombre") == "desconocido" and uid not in conocidos:
            vistos.pop(uid, None)
            vistos[uid] = (fila.get("fecha") or "") + " " + (fila.get("hora") or "")
    items = list(vistos.items())
    items.reverse()
    return [{"uid": u, "visto": v} for u, v in items[:10]]


# ---------- Llaveros (usuarios.csv: columnas uid y nombre) ----------
def leer_usuarios():
    lista = []
    if os.path.exists(USUARIOS):
        with open(USUARIOS, newline="", encoding="utf-8") as f:
            for fila in csv.DictReader(f):
                try:
                    lista.append({"uid": int(fila["uid"]), "nombre": fila["nombre"]})
                except (KeyError, ValueError, TypeError):
                    pass
    return lista

def escribir_usuarios(lista):
    temporal = USUARIOS + ".tmp"
    with open(temporal, "w", newline="", encoding="utf-8") as f:
        hoja = csv.writer(f)
        hoja.writerow(["uid", "nombre"])
        for u in lista:
            hoja.writerow([u["uid"], u["nombre"]])
        f.flush()
        os.fsync(f.fileno())
    os.replace(temporal, USUARIOS)   # reemplazo completo: resguardalab.py nunca lee un archivo a medias

def alta(uid_txt, nombre):
    if not (uid_txt.isdigit() and 1 <= len(uid_txt) <= 20):
        raise PeticionInvalida("El UID debe tener de 1 a 20 dígitos.")
    nombre = " ".join(nombre.split())
    if not 1 <= len(nombre) <= 40:
        raise PeticionInvalida("El nombre debe tener de 1 a 40 caracteres.")
    uid = int(uid_txt)
    with bloqueo_usuarios:
        lista = leer_usuarios()
        for u in lista:
            if u["uid"] == uid:
                raise PeticionInvalida("Ese llavero ya está a nombre de " + u["nombre"] + ".")
        lista.append({"uid": uid, "nombre": nombre})
        escribir_usuarios(lista)

def baja(uid_txt):
    if not uid_txt.isdigit():
        raise PeticionInvalida("UID no válido.")
    uid = int(uid_txt)
    with bloqueo_usuarios:
        lista = leer_usuarios()
        nueva = [u for u in lista if u["uid"] != uid]
        if len(nueva) == len(lista):
            raise PeticionInvalida("Ese UID no está en la lista.")
        escribir_usuarios(nueva)


# ---------- Lugares de herramientas (marcador manual; OpenCV después) ----------
# ---------- Reconocimiento de lugares (OpenCV; sin OpenCV usa numpy) ----------
try:
    import cv2
except ImportError:
    cv2 = None

REFERENCIAS = HOGAR + "/referencias.npz"   # lo crea: python3 panel.py --calibrar
UMBRAL_PRESENTE = 0.6        # correlacion (de -1 a 1) con la foto de referencia para dar "presente" cuando no hay foto del lugar vacio (pared vacia da -0.1 a 0.3, herramienta puesta 0.8 a 1.0)
MARGEN_VACIO = 0.05          # con foto del lugar vacio: diferencia minima entre "se parece a puesta" y "se parece a vacio"; menos que eso = dudoso
UMBRAL_ALTO = 0.80           # sin foto vacia: desde aqui es "presente"
UMBRAL_BAJO = 0.50           # sin foto vacia: hasta aqui es "ausente"; en medio es dudoso
LECTURAS_PARA_CAMBIAR = 3    # lecturas seguidas iguales (1 por segundo) para cambiar el estado en vivo
UMBRAL_BRILLO = 30           # brillo medio (0 a 255) minimo; con la luz apagada la imagen queda negra (~2) y no se detecta
# Zona de cada herramienta en la imagen (x0, y0, x1, y1 en fracciones). Solo el cuerpo de la
# herramienta: las tiras de tela se quedan aunque falte la herramienta.
ROIS = {1: (0.21, 0.24, 0.35, 0.50),   # y llega solo hasta donde empieza la tira de tela (~0.51)
        2: (0.40, 0.10, 0.56, 0.50),
        3: (0.62, 0.30, 0.76, 0.50),
        4: (0.86, 0.28, 0.95, 0.54)}   # varilla de la llave, arriba de la primera tira (~0.55)
_refs = {"mtime": None, "datos": None}
_deteccion = {"t": 0.0, "res": None, "info": {}, "estado": {}, "racha": {}, "motivo": "Esperando la primera lectura"}

def recorte(gris, caja):
    h, w = gris.shape
    return gris[int(caja[1] * h):int(caja[3] * h), int(caja[0] * w):int(caja[2] * w)]

def correlacion(a, b):
    # Correlacion normalizada: casi no cambia si sube o baja la luz.
    if a.shape != b.shape or a.size == 0:
        return 0.0
    if cv2 is not None:
        a = cv2.GaussianBlur(a, (3, 3), 0)
        b = cv2.GaussianBlur(b, (3, 3), 0)
        valor = float(cv2.matchTemplate(a, b, cv2.TM_CCOEFF_NORMED)[0][0])
        return valor if valor == valor and abs(valor) <= 1.5 else 0.0
    x = a.astype(np.float32) - a.mean()
    y = b.astype(np.float32) - b.mean()
    den = float(np.sqrt((x * x).sum() * (y * y).sum()))
    return float((x * y).sum() / den) if den > 1e-6 else 0.0

def cargar_referencias():
    try:
        marca = os.path.getmtime(REFERENCIAS)
    except OSError:
        return None
    if _refs["mtime"] != marca:
        with np.load(REFERENCIAS) as f:
            _refs["datos"] = {i: f["r%d" % i] for i in ROIS}
        _refs["mtime"] = marca
    return _refs["datos"]

def correlacion_zona(gris, caja, ref, dx=8, dy=5):
    # Como correlacion(), pero busca la referencia un poco movida (hasta dx, dy pixeles):
    # una herramienta devuelta a mano nunca queda exactamente igual.
    alto, ancho = gris.shape
    x0, y0 = int(caja[0] * ancho), int(caja[1] * alto)
    h, w = ref.shape
    if cv2 is None:
        return correlacion(gris[y0:y0 + h, x0:x0 + w], ref)
    a, b = max(0, x0 - dx), max(0, y0 - dy)
    region = gris[b:y0 + h + dy, a:x0 + w + dx]
    if region.shape[0] < h or region.shape[1] < w:
        return 0.0
    r = cv2.matchTemplate(cv2.GaussianBlur(region, (3, 3), 0), cv2.GaussianBlur(ref, (3, 3), 0), cv2.TM_CCOEFF_NORMED)
    valor = float(r.max())
    return valor if valor == valor else 0.0

def correlaciones(gris, refs):
    return {i: correlacion_zona(gris, ROIS[i], refs[i]) for i in ROIS}

VACIOS = HOGAR + "/vacios.npz"             # foto del lugar SIN herramienta; lo crea: python3 panel.py --calibrar-vacio N
_vacios = {"mtime": None, "datos": {}}

def cargar_vacios():
    try:
        marca = os.path.getmtime(VACIOS)
    except OSError:
        return {}
    if _vacios["mtime"] != marca:
        with np.load(VACIOS) as f:
            _vacios["datos"] = {i: f["e%d" % i] for i in ROIS if ("e%d" % i) in f.files}
        _vacios["mtime"] = marca
    return _vacios["datos"]

FONDOS = HOGAR + "/fondos.npz"             # "pared vacía" de los lugares 1 y 4 y sus umbrales; lo crea: python3 entrenar_fondo.py
FONDO_ZONAS = {1: (0.15, 0.10, 0.40, 0.80), 2: (0.37, 0.10, 0.60, 0.80), 3: (0.58, 0.12, 0.82, 0.80),
               4: (0.78, 0.10, 0.99, 0.52)}   # 1 a 3 tres estados (vacío, herramienta, pieza ajena): entrenar_zonas.py; 4: entrenar_fondo.py   # zona ancha: la herramienta se mueve y se ladea
FONDO_BUSQUEDA = {4: (6, 4)}               # lugar: corrimiento máximo (dx, dy) en px de la imagen de 320x180 que se busca al comparar con el fondo vacío
_fondos = {"mtime": None, "datos": {}}

def normalizar_zona(gris, caja):
    # Media 0 y desviación 1 de la zona: casi no cambia si sube o baja la luz.
    c = cv2.GaussianBlur(recorte(gris, caja), (5, 5), 0).astype(np.float32)
    return (c - c.mean()) / (c.std() + 1e-6)

def cargar_fondos():
    # {lugar: (referencia, [T, umbral, tamaño mínimo, tamaño máximo])}; vacío si falta fondos.npz o cv2.
    if cv2 is None:
        return {}
    try:
        marca = os.path.getmtime(FONDOS)
    except OSError:
        return {}
    if _fondos["mtime"] != marca:
        with np.load(FONDOS) as f:
            _fondos["datos"] = {i: (f["f%d" % i], f["p%d" % i]) for i in FONDO_ZONAS
                                if ("f%d" % i) in f.files and ("p%d" % i) in f.files}
        _fondos["mtime"] = marca
    return _fondos["datos"]

def lectura_fondo(gris, n):
    # Devuelve (fraccion, estado) o None si el lugar no usa fondo vacío.
    # estado: False = ausente, True = herramienta puesta (cualquier pose), None = hay algo pero no del tamaño de la herramienta.
    datos = cargar_fondos().get(n)
    if datos is None:
        return None
    ref, p = datos
    z = normalizar_zona(gris, FONDO_ZONAS[n])
    if z.shape != ref.shape:
        return None
    fr = float((np.abs(z - ref) > p[0]).mean())
    if n in FONDO_BUSQUEDA and fr >= p[1]:
        # Lugar con zona pegada al borde: si la puerta o la cámara se corren unos píxeles, el fondo vacío "cambia"
        # aunque no haya nada. Se busca la mejor alineación contra el fondo vacío y se toma la menor diferencia:
        # un lugar vacío siempre alinea bien y una herramienta nunca.
        bx, by = FONDO_BUSQUEDA[n]
        alto_img, ancho_img = gris.shape
        for dx in range(-bx, bx + 1, 2):
            for dy in range(-by, by + 1, 2):
                if dx == 0 and dy == 0:
                    continue
                g2 = cv2.warpAffine(gris, np.float32([[1, 0, dx], [0, 1, dy]]), (ancho_img, alto_img), borderMode=cv2.BORDER_REPLICATE)
                fr = min(fr, float((np.abs(normalizar_zona(g2, FONDO_ZONAS[n]) - ref) > p[0]).mean()))
                if fr < p[1]:
                    break
            if fr < p[1]:
                break
    if fr < p[1]:
        return fr, False
    if fr < p[2] or fr > p[3]:
        return fr, None
    return fr, True

def guardar_vacio(n, gris):
    try:
        with np.load(VACIOS) as f:
            datos = {k: f[k] for k in f.files}
    except (OSError, ValueError):
        datos = {}
    datos["e%d" % n] = recorte(gris, ROIS[n])
    np.savez(VACIOS, **datos)
    os.sync()
    if n in cargar_fondos():            # el lugar usa fondo vacío: la foto vacía nueva también lo actualiza
        ref, p = cargar_fondos()[n]
        try:
            with np.load(FONDOS) as f:
                todo = {k: f[k] for k in f.files}
            todo["f%d" % n] = normalizar_zona(gris, FONDO_ZONAS[n]).astype(np.float32)
            np.savez(FONDOS, **todo)
            os.sync()
        except (OSError, ValueError) as e:
            print("No se pudo actualizar el fondo vacío:", e)

UMBRAL_NITIDEZ = 70        # varianza del Laplaciano de la vista chica. Con la luz del 29 nov: con herramientas ~145-160, lugares vacíos ~113 (una escena con menos cosas da menos). 150 rechazaba justo las fotos con herramientas faltantes
UMBRAL_QUIETA = 4.0        # diferencia media (0 a 255) contra el cuadro anterior; más que esto = la puerta o la cámara aún se mueven
SEGUNDOS_DETECTAR = 1.0    # tras cerrar la puerta, espera esto (con la luz aún encendida) y detecta; no hay que esperar a que termine la sesión

def es_nitida(gris):
    try:
        if cv2 is None or gris is None:
            return True
        return float(cv2.Laplacian(gris, cv2.CV_64F).var()) >= UMBRAL_NITIDEZ
    except Exception:
        return True

def clasificar(cp, cv):
    # True = presente, False = ausente, None = dudoso; y el margen que sirvio para decidir.
    if cv is not None:
        margen = cp - cv
        if margen > MARGEN_VACIO:
            if cp < UMBRAL_DESCONOCIDO:
                return None, margen     # se parece más a la herramienta que al vacío, pero no lo bastante: puede ser otra pieza
            return True, margen
        if margen < -MARGEN_VACIO:
            return False, margen
        return None, margen
    if cp >= UMBRAL_ALTO:
        return True, cp - UMBRAL_ALTO
    if cp <= UMBRAL_BAJO:
        return False, cp - UMBRAL_BAJO
    return None, 0.0

def lecturas_lugares(gris, refs):
    vacios = cargar_vacios()
    res = {}
    for i in ROIS:
        cp = correlacion_zona(gris, ROIS[i], refs[i])
        cv = correlacion_zona(gris, ROIS[i], vacios[i]) if i in vacios else None
        estado, margen = clasificar(cp, cv)
        res[i] = {"cp": cp, "cv": cv, "margen": margen, "estado": estado, "fondo": None, "pieza": False}
        f = lectura_fondo(gris, i)
        if f is not None:                    # lugares 1 y 4: decide el fondo vacío, que no depende de la pose
            res[i]["fondo"] = f[0]
            res[i]["estado"] = f[1]
            res[i]["pieza"] = f[1] is None   # hay algo en el lugar pero no del tamaño de su herramienta
    return res

def detectar_lugares():
    # Devuelve {1: "presente" | "ausente" | "dudoso", ...} o None si no se puede detectar
    # (sin camara, sin numpy, sin referencias o con la luz apagada); el motivo queda en _deteccion["motivo"].
    if np is None:
        _deteccion["motivo"] = "Falta numpy"
        return None
    if not camara.activa:
        _deteccion["motivo"] = "La cámara no está disponible"
        return None
    ahora = time.time()
    if ahora - _deteccion["t"] < 1.0:
        return _deteccion["res"]
    if leer_estado().get("puerta") == "abierta":
        # La cámara va en la puerta: abierta, ve otra cosa y las lecturas no sirven (podrían voltear un estado).
        # Se muestra el último estado guardado y se actualiza ~1 s después de cerrar.
        _deteccion.update(res=None, t=ahora, motivo="La puerta está abierta (la cámara va en la puerta); se actualiza al cerrarla")
        _deteccion["racha"].clear()
        return None
    try:
        refs = cargar_referencias()
        if refs is None:
            _deteccion.update(res=None, t=ahora, motivo="Faltan las fotos de referencia: guarden una foto puesta de cada lugar")
            return None
        gris = camara.gris_actual()
        if float(gris.mean()) < UMBRAL_BRILLO:
            _deteccion.update(res=None, t=ahora, motivo="La luz está apagada")
            return None
        lecturas = lecturas_lugares(gris, refs)
    except Exception as e:
        print("Deteccion de lugares:", e)
        _deteccion.update(res=None, t=ahora, motivo="Error de detección: " + str(e))
        return None
    res = {}
    for i, l in lecturas.items():
        actual = _deteccion["estado"].get(i)
        if l["estado"] is None:
            _deteccion["racha"].pop(i, None)             # lectura dudosa: no cambia nada
        else:
            candidato = "presente" if l["estado"] else "ausente"
            if actual is None:
                actual = candidato
            elif candidato == actual:
                _deteccion["racha"].pop(i, None)
            else:
                cand, n = _deteccion["racha"].get(i, (candidato, 0))
                n = n + 1 if cand == candidato else 1
                _deteccion["racha"][i] = (candidato, n)
                if n >= LECTURAS_PARA_CAMBIAR:
                    actual = candidato
                    _deteccion["racha"].pop(i, None)
            _deteccion["estado"][i] = actual
        res[i] = actual or "dudoso"
    _deteccion.update(t=ahora, res=res, info=lecturas, motivo="")
    return res

def guardar_referencia(n, gris):
    try:
        with np.load(REFERENCIAS) as f:
            datos = {k: f[k] for k in f.files}
    except (OSError, ValueError):
        datos = {}
    datos["r%d" % n] = recorte(gris, ROIS[n])
    datos["completo"] = datos.get("completo", gris)
    np.savez(REFERENCIAS, **datos)
    os.sync()

def capturar_promedio(cuadros=8):
    muestras = []
    for _ in range(cuadros):
        muestras.append(camara.gris_actual().astype(np.float32))
        time.sleep(0.12)
    return np.mean(muestras, axis=0).astype(np.uint8)

def calibrar_lugar(id_txt, tipo):
    # Desde la pagina: guarda la foto de referencia "puesta" o "vacio" de un lugar con lo que ve la camara ahora.
    if id_txt not in ("1", "2", "3", "4"):
        raise PeticionInvalida("Lugar no válido.")
    if tipo not in ("puesta", "vacio"):
        raise PeticionInvalida("Tipo no válido.")
    if np is None or not camara.activa:
        raise PeticionInvalida("La cámara no está disponible.")
    n = int(id_txt)
    gris = capturar_promedio()
    if float(gris.mean()) < UMBRAL_BRILLO:
        raise PeticionInvalida("La luz está apagada: enciéndanla y vuelvan a intentar.")
    refs = cargar_referencias() or {}
    vacios = cargar_vacios()
    nombre = NOMBRES_HERRAMIENTAS.get(n, "Lugar %d" % n)
    # Para no guardar una foto equivocada: no se acepta "vacio" si todavia se parece a "puesta", ni al reves.
    if tipo == "vacio" and n in refs:
        c = correlacion_zona(gris, ROIS[n], refs[n])
        if c >= 0.95:
            raise PeticionInvalida("Parece que %s sigue puesta (se parece %.2f a la foto con herramienta). Quítenla y vuelvan a intentar." % (nombre, c))
    if tipo == "puesta" and n in vacios:
        c = correlacion_zona(gris, ROIS[n], vacios[n])
        if c >= 0.95:
            raise PeticionInvalida("Parece que el lugar está vacío (se parece %.2f a la foto vacía). Pongan %s y vuelvan a intentar." % (c, nombre))
    with bloqueo_lugares:
        if tipo == "puesta":
            guardar_referencia(n, gris)
        else:
            guardar_vacio(n, gris)
    _deteccion["t"] = 0.0
    _deteccion["racha"].pop(n, None)
    _deteccion["estado"].pop(n, None)
    return "Guardada la foto %s de %s." % ("con la herramienta" if tipo == "puesta" else "del lugar vacío", nombre)

def calibrar_vacio(n):
    # Quitar la herramienta del lugar N y parar antes el panel: sudo systemctl stop panel
    if np is None or n not in ROIS:
        print("Lugar no valido (1 a 4) o falta numpy.")
        sys.exit(1)
    camara.iniciar()
    if not camara.activa:
        print("Camara no disponible:", camara.error)
        sys.exit(1)
    time.sleep(SEGUNDOS_ESTABILIZAR + 2)
    cuadros = []
    for _ in range(8):
        cuadros.append(camara.gris_actual().astype(np.float32))
        time.sleep(0.15)
    base = np.mean(cuadros, axis=0).astype(np.uint8)
    guardar_vacio(n, base)
    camara.cam.stop_recording()
    print("Lugar %d vacio guardado en %s" % (n, VACIOS))

NOMBRES_HERRAMIENTAS = {1: "Desarmador chico", 2: "Desarmador grande", 3: "Pinzas", 4: "Llave 3/8"}
NOMBRES_HERRAMIENTAS.update(rl_db.nombres_herramientas(NOMBRES_HERRAMIENTAS))   # nombres cambiados desde la página

def renombrar_herramienta(id_txt, nombre):
    if id_txt not in ("1", "2", "3", "4"):
        raise PeticionInvalida("Lugar no válido.")
    nombre = " ".join(nombre.split())
    if not 2 <= len(nombre) <= 30:
        raise PeticionInvalida("El nombre debe tener de 2 a 30 caracteres.")
    if not re.fullmatch(r"[0-9A-Za-zÁÉÍÓÚÜÑáéíóúüñ /.\-]+", nombre):
        raise PeticionInvalida("El nombre solo puede llevar letras, números, espacio, / . y -")
    if rl_db.renombrar_herramienta(int(id_txt), nombre) is None:
        raise PeticionInvalida("No se pudo guardar el nombre en la base de datos.")
    NOMBRES_HERRAMIENTAS[int(id_txt)] = nombre
    print("Herramienta del lugar", id_txt, "ahora se llama", nombre)
HERRAMIENTAS_CSV = HOGAR + "/herramientas.csv"
CAMPOS_HERRAMIENTAS = ["fecha", "hora", "uid", "nombre", "lugar", "herramienta", "evento"]
bloqueo_herramientas = Lock()

def leer_movimientos():
    with bloqueo_herramientas:
        if not os.path.exists(HERRAMIENTAS_CSV):
            return []
        with open(HERRAMIENTAS_CSV, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

def anotar_movimiento(datos, lugar, evento):
    # evento: "tomó" (estaba y ya no) o "devolvió" (no estaba y ya está). Quedan ligados al llavero de la sesión.
    ahora = datetime.now()
    with bloqueo_herramientas:
        nuevo = not os.path.exists(HERRAMIENTAS_CSV)
        with open(HERRAMIENTAS_CSV, "a", newline="", encoding="utf-8") as f:
            hoja = csv.DictWriter(f, fieldnames=CAMPOS_HERRAMIENTAS)
            if nuevo:
                hoja.writeheader()
            hoja.writerow({"fecha": ahora.strftime("%Y-%m-%d"), "hora": ahora.strftime("%H:%M:%S"),
                           "uid": str((datos or {}).get("uid", "")), "nombre": str((datos or {}).get("nombre", "desconocido")),
                           "lugar": str(lugar), "herramienta": NOMBRES_HERRAMIENTAS.get(lugar, "Lugar %d" % lugar), "evento": evento})
            f.flush()
            os.fsync(f.fileno())
    rl_db.guardar_movimiento((datos or {}).get("uid", ""), (datos or {}).get("nombre", "desconocido"), lugar,
                             NOMBRES_HERRAMIENTAS.get(lugar, "Lugar %d" % lugar), evento)
    print("Herramienta:", NOMBRES_HERRAMIENTAS.get(lugar), evento, "-", (datos or {}).get("nombre"))

def filtrar_movimientos(q, fecha, limite):
    filas = leer_movimientos()[::-1]                     # lo mas nuevo primero
    q = q.strip().lower()
    if fecha:
        filas = [r for r in filas if r.get("fecha") == fecha]
    if q:
        filas = [r for r in filas if q in (r.get("nombre", "") + " " + r.get("uid", "") + " " + r.get("herramienta", "")).lower()]
    return filas[:limite]

def ultimos_movimientos():
    # Ultimo evento de cada lugar: {1: {"evento", "nombre", "fecha", "hora"}, ...}
    ultimos = {}
    for r in leer_movimientos():
        try:
            ultimos[int(r["lugar"])] = {"evento": r["evento"], "nombre": r["nombre"], "fecha": r["fecha"], "hora": r["hora"]}
        except (KeyError, ValueError):
            pass
    return ultimos

def estados_de(gris, refs):
    # {1: True/False/None, ...} (True = presente, None = dudoso) o None si la imagen esta oscura (luz apagada)
    if gris is None or float(gris.mean()) < UMBRAL_BRILLO:
        return None
    return {i: l["estado"] for i, l in lecturas_lugares(gris, refs).items()}

def registrar_deteccion(despues, antes=None, datos=None, jpg_despues=None, lugares_inicio=None):
    # Al cerrar la sesion: compara las herramientas al inicio (antes) con las del final (despues),
    # anota quien tomo o devolvio cada una y guarda el estado en lugares.json. Lo dudoso no cambia nada.
    try:
        refs = cargar_referencias()
        if refs is None:
            return
        ahora = estados_de(despues, refs)
        if ahora is None:
            return
        previo = estados_de(antes, refs) if antes is not None else None
        with bloqueo_lugares:
            try:
                with open(LUGARES, encoding="utf-8") as f:
                    guardados = json.load(f)
            except (OSError, ValueError):
                guardados = {}
        if lugares_inicio:
            guardados_antes = lugares_inicio      # estado al abrir la sesión
        else:
            guardados_antes = guardados
        vacios_ok = cargar_vacios()
        det = lecturas_lugares(despues, refs)
        for i in ROIS:
            # La caja queda cerrada con llave entre sesiones: lo que había al abrir es lo que se guardó al cerrar la anterior.
            # La foto "antes" tomada en el momento sale a veces con la puerta ya en movimiento (la cámara va en la puerta)
            # y daba falsos "tomó" y "devolvió"; solo se usa si no hay estado guardado.
            antes_i = {"presente": True, "ausente": False}.get(guardados_antes.get(str(i)))
            if antes_i is None and previo is not None:
                antes_i = previo[i]
            if antes_i is None:
                continue
            if det[i].get("fondo") is not None:           # lugares 1 y 4 (fondo vacío)
                if det[i]["pieza"] and previo is not None:
                    alertar_pieza(i, datos, jpg_despues)  # hay un objeto que no tiene el tamaño de la herramienta de ese lugar
                    continue
            elif ahora[i] is not True and previo is not None and i in vacios_ok:   # dudoso o ausente, pero que no se parece al lugar vacío
                cp, cv = det[i]["cp"], det[i]["cv"]
                if cp < UMBRAL_DESCONOCIDO and (cv is None or cv < UMBRAL_DESCONOCIDO):
                    alertar_pieza(i, datos, jpg_despues)   # hay algo que no se parece ni a la herramienta ni al lugar vacío
                    continue
            if ahora[i] is None:
                continue
            if antes_i and not ahora[i]:
                anotar_movimiento(datos, i, "tomó")
            elif not antes_i and ahora[i]:
                anotar_movimiento(datos, i, "devolvió")
        with bloqueo_lugares:
            for i, presente in ahora.items():
                if presente is not None:
                    guardados[str(i)] = "presente" if presente else "ausente"
            escribir_json(LUGARES, guardados)
        for i, presente in ahora.items():     # la detección en vivo adopta ya lo detectado al cierre (si no, tardaría 3 lecturas en cambiar)
            if presente is not None:
                _deteccion["estado"][i] = "presente" if presente else "ausente"
        _deteccion["racha"].clear()
        faltan = [NOMBRES_HERRAMIENTAS.get(i, "Lugar %d" % i) for i in ROIS if guardados.get(str(i)) == "ausente"]
        rl_db.guardar_cierre((datos or {}).get("uid", ""), (datos or {}).get("nombre", "desconocido"), faltan)
        print("Faltantes al cierre:", faltan if faltan else "ninguno")
        print("Lugares al cerrar la sesion:", {i: ("presente" if v else "ausente" if v is False else "dudoso") for i, v in ahora.items()})
    except Exception as e:
        print("Registrar deteccion:", e)

def calibrar():
    # Con TODAS las herramientas puestas y la luz como se usa normalmente.
    # Parar antes el panel: sudo systemctl stop panel
    if np is None:
        print("Falta numpy.")
        sys.exit(1)
    camara.iniciar()
    if not camara.activa:
        print("Camara no disponible:", camara.error)
        sys.exit(1)
    time.sleep(SEGUNDOS_ESTABILIZAR + 2)
    cuadros = []
    for _ in range(8):
        cuadros.append(camara.gris_actual().astype(np.float32))
        time.sleep(0.15)
    base = np.mean(cuadros, axis=0).astype(np.uint8)
    datos = {"completo": base}
    for i in ROIS:
        datos["r%d" % i] = recorte(base, ROIS[i])
    np.savez(REFERENCIAS, **datos)
    os.sync()
    print("Referencias guardadas en", REFERENCIAS, "(OpenCV)" if cv2 is not None else "(numpy)")
    refs = {i: recorte(base, ROIS[i]) for i in ROIS}
    time.sleep(1)
    print("Prueba 1, mismo lugar con la herramienta (debe dar cerca de 1):")
    for _ in range(3):
        m = correlaciones(camara.gris_actual(), refs)
        print("  ", {i: round(v, 2) for i, v in m.items()})
        time.sleep(0.5)
    print("Prueba 2, pared sin herramienta como si el lugar estuviera vacio (debe dar bajo):")
    gris = camara.gris_actual()
    vacio = {}
    for i, c in ROIS.items():
        ancho = c[2] - c[0]
        vacio[i] = correlacion(recorte(gris, (0.12, c[1], 0.12 + ancho, c[3])), refs[i])
    print("  ", {i: round(v, 2) for i, v in vacio.items()}, "umbral", UMBRAL_PRESENTE)
    print("Prueba 3, imagen corrida ~5 px (sensibilidad a que se mueva la camara):")
    mov = {}
    alto, ancho = gris.shape
    for i, c in ROIS.items():
        ref = refs[i]
        y0, x0 = int(c[1] * alto), int(c[0] * ancho) + 5
        mov[i] = correlacion(gris[y0:y0 + ref.shape[0], x0:x0 + ref.shape[1]], ref)
    print("  ", {i: round(v, 2) for i, v in mov.items()})
    camara.cam.stop_recording()

def leer_lugares():
    try:
        with open(LUGARES, encoding="utf-8") as f:
            guardados = json.load(f)
    except (OSError, ValueError):
        guardados = {}
    detectados = detectar_lugares()
    info = _deteccion["info"] if detectados is not None else {}
    ultimos = ultimos_movimientos()
    try:
        vacios = cargar_vacios() if np is not None else {}
    except Exception:
        vacios = {}
    lugares = []
    for i, (nombre, posicion) in enumerate(LUGARES_BASE, start=1):
        estado = detectados.get(i, "dudoso") if detectados is not None else guardados.get(str(i), "desconocido")
        l = info.get(i)
        lugares.append({"id": i, "nombre": nombre, "posicion": posicion, "estado": estado,
                        "fuente": "camara" if detectados is not None else "guardado",
                        "herramienta": NOMBRES_HERRAMIENTAS.get(i, ""), "ultimo": ultimos.get(i),
                        "cp": round(l["cp"], 2) if l else None,
                        "cv": round(l["cv"], 2) if l and l["cv"] is not None else None,
                        "margen": round(l["margen"], 2) if l else None,
                        "fondo": round(l["fondo"], 3) if l and l.get("fondo") is not None else None,
                        "tiene_vacio": i in vacios})
    return lugares

def marcar_lugar(id_txt, estado):
    if id_txt not in ("1", "2", "3", "4"):
        raise PeticionInvalida("Lugar no válido.")
    if estado not in ("presente", "ausente", "desconocido"):
        raise PeticionInvalida("Estado no válido.")
    with bloqueo_lugares:
        try:
            with open(LUGARES, encoding="utf-8") as f:
                datos = json.load(f)
        except (OSError, ValueError):
            datos = {}
        datos[id_txt] = estado
        escribir_json(LUGARES, datos)


# ---------- Rendimiento para la página ----------
def datos_rendimiento():
    t, r, rp, c = leer_rendimiento()
    ultimas = rl_db.consultar("SELECT temp_c, ram_mb, ram_pct, cpu_pct FROM rendimiento ORDER BY id DESC LIMIT 240")   # unos 60 min
    def resumen(k):
        v = [x[k] for x in ultimas if x[k] is not None]
        return {"promedio": round(sum(v) / len(v), 1), "maximo": round(max(v), 1)} if v else None
    lat = rl_db.consultar("SELECT fecha, hora, nombre, segundos FROM latencias ORDER BY id DESC LIMIT 8")
    todas = rl_db.consultar("SELECT segundos FROM latencias")
    seg = sorted(x["segundos"] for x in todas)
    return {"actual": {"temp_c": t, "ram_mb": r, "ram_pct": rp, "cpu_pct": c},
            "hora": {"temp_c": resumen("temp_c"), "ram_mb": resumen("ram_mb"), "cpu_pct": resumen("cpu_pct"), "muestras": len(ultimas)},
            "latencias": {"cuenta": len(seg), "promedio": round(sum(seg) / len(seg), 2) if seg else None,
                          "maxima": round(seg[-1], 2) if seg else None, "bajo_5s": sum(1 for x in seg if x < 5), "ultimas": lat}}

# ---------- Estado completo para la página ----------
def estado_completo():
    est = leer_estado()
    lugares_pagina = leer_lugares()
    linea = en_linea(est)
    restante = None
    alta = est.get("alta")
    if alta and alta.get("hasta"):
        try:
            restante = max(0, int((datetime.fromisoformat(alta["hasta"]) - datetime.now()).total_seconds()))
        except ValueError:
            restante = None
    return {
        "en_linea": linea,
        "estado": est,
        "alta_restante": restante,
        "alertas": alertas(est, linea),
        "alertas_db": rl_db.consultar("SELECT fecha,hora,tipo,detalle,foto FROM alertas ORDER BY id DESC LIMIT 5"),
        "camara": camara.activa,
        "camara_error": camara.error,
        "lugares": lugares_pagina,
        "faltantes": [{"id": l["id"], "herramienta": l["herramienta"] or l["nombre"], "ultimo": l["ultimo"]}
                      for l in lugares_pagina if l["estado"] == "ausente"],
        "deteccion": {"activa": _deteccion["res"] is not None, "motivo": _deteccion["motivo"]},
        "ahora": datetime.now().isoformat(timespec="seconds"),
    }


# ---------- Cámara (la controla solo este proceso) ----------
class Camara(io.BufferedIOBase):
    def __init__(self):
        self.cuadro = None
        self.condicion = Condition()
        self.activa = False
        self.error = None
        self.cam = None

    def write(self, buf):          # picamera2 llama a esto con cada cuadro JPEG
        with self.condicion:
            self.cuadro = buf
            self.condicion.notify_all()
        return len(buf)

    def iniciar(self):
        try:
            from picamera2 import Picamera2
            from picamera2.encoders import MJPEGEncoder
            from picamera2.outputs import FileOutput
            from libcamera import Transform
            self.cam = Picamera2()
            # Pi y cámara van de cabeza: se corrige por software. Si la imagen sale
            # ya derecha, quitar transform=... (ver docs/03-camara-luz-fuente.md).
            config = self.cam.create_video_configuration(
                main={"size": (1152, 648)},
                lores={"size": (320, 180), "format": "YUV420"},   # vista chica para comparar cambios
                sensor={"output_size": (2304, 1296), "bit_depth": 10},
                transform=Transform(hflip=1, vflip=1),
                controls={"AfMode": 0, "LensPosition": LENS_POSITION},   # enfoque fijo (manual)
            )
            self.cam.configure(config)
            self.cam.start_recording(MJPEGEncoder(), FileOutput(self))
            self.activa = True
        except Exception as e:
            self.error = str(e)
            print("Cámara no disponible:", e)

    def jpeg_actual(self):
        with self.condicion:
            return self.cuadro

    def gris_actual(self):
        # Y (brillo) de la vista chica, 180 x 320
        return np.array(self.cam.capture_array("lores")[:180, :320])

camara = Camara()


# ---------- Evidencia de cambios de herramientas ----------
def fraccion_cambio(a, b):
    h, w = a.shape
    x0, y0, x1, y1 = int(ZONA[0] * w), int(ZONA[1] * h), int(ZONA[2] * w), int(ZONA[3] * h)
    diferencia = np.abs(a[y0:y1, x0:x1].astype(np.int16) - b[y0:y1, x0:x1].astype(np.int16))
    return float((diferencia > UMBRAL_PIXEL).mean())

def sha256(datos):
    return hashlib.sha256(datos).hexdigest()

def leer_evidencia_csv():
    if not os.path.exists(EVIDENCIA_CSV):
        return []
    with open(EVIDENCIA_CSV, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))

def escribir_evidencia_csv(filas):
    temporal = EVIDENCIA_CSV + ".tmp"
    campos = ["fecha", "hora", "uid", "nombre", "cambio", "antes", "despues", "sha256_antes", "sha256_despues", "sesion_inicio"]
    with open(temporal, "w", newline="", encoding="utf-8") as f:
        hoja = csv.DictWriter(f, fieldnames=campos)
        hoja.writeheader()
        hoja.writerows(filas)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temporal, EVIDENCIA_CSV)

def guardar_evidencia(datos, antes, despues, cambio):
    ahora = datetime.now()
    base = ahora.strftime("%Y-%m-%d_%H-%M-%S") + "_" + str(datos.get("uid"))
    os.makedirs(EVIDENCIA, exist_ok=True)
    with bloqueo_evidencia:
        nombres = {}
        for etiqueta, jpg in (("antes", antes[0]), ("despues", despues[0])):
            nombres[etiqueta] = base + "_" + etiqueta + ".jpg"
            with open(os.path.join(EVIDENCIA, nombres[etiqueta]), "wb") as f:
                f.write(jpg)
        filas = leer_evidencia_csv()
        filas.append({"fecha": ahora.strftime("%Y-%m-%d"), "hora": ahora.strftime("%H:%M:%S"),
                      "uid": str(datos.get("uid")), "nombre": str(datos.get("nombre")),
                      "cambio": "%.4f" % cambio, "antes": nombres["antes"], "despues": nombres["despues"],
                      "sha256_antes": sha256(antes[0]), "sha256_despues": sha256(despues[0]),
                      "sesion_inicio": str(datos.get("desde", ""))})
        while len(filas) > MAX_EVIDENCIAS:
            vieja = filas.pop(0)
            for clave in ("antes", "despues"):
                try:
                    os.remove(os.path.join(EVIDENCIA, vieja[clave]))
                except OSError:
                    pass
        escribir_evidencia_csv(filas)
    rl_db.guardar_evidencia(datos.get("uid"), datos.get("nombre"), cambio, nombres["antes"], nombres["despues"],
                            sha256(antes[0]), sha256(despues[0]))

def guardar_foto_alerta(jpg, prefijo):
    # Foto suelta de una alerta (alarma o pieza equivocada) en la carpeta de evidencia; devuelve (nombre, sha256).
    os.makedirs(EVIDENCIA, exist_ok=True)
    nombre = prefijo + "_" + datetime.now().strftime("%Y-%m-%d_%H-%M-%S") + ".jpg"
    with bloqueo_evidencia:
        with open(os.path.join(EVIDENCIA, nombre), "wb") as f:
            f.write(jpg)
    return nombre, sha256(jpg)

def alertar_pieza(lugar, datos, jpg):
    herr = NOMBRES_HERRAMIENTAS.get(lugar, "Lugar %d" % lugar)
    foto = sha = None
    if jpg:
        foto, sha = guardar_foto_alerta(jpg, "pieza_lugar%d" % lugar)
    rl_db.guardar_alerta("pieza equivocada",
                         "Lugar %d (%s): hay un objeto desconocido, una pieza distinta o una herramienta mal colocada que no coincide con su herramienta. Sesión de %s"
                         % (lugar, herr, (datos or {}).get("nombre", "desconocido")), foto, sha)
    try:
        with open(COMANDOS, "a", encoding="utf-8") as f:
            f.write("%.3f retener %s %d\n" % (time.time(), str((datos or {}).get("uid", "0")), lugar))
    except OSError:
        pass
    print("ALERTA: pieza equivocada o mal colocada en el lugar", lugar)

_ultima_despues = {"v": None, "t": 0.0}   # foto "después" nítida de la sesión anterior: sirve de "antes" si la puerta se abre muy rápido
HORAS_VALIDA_ANTES = 6                    # una foto "después" más vieja que esto ya no se usa como "antes"

def sembrar_ultima_despues():
    # Al arrancar el panel: la última foto "después" guardada en disco sirve de "antes" para la primera sesión.
    if np is None or cv2 is None:
        return
    try:
        filas = leer_evidencia_csv()
        if not filas:
            return
        nombre = filas[-1]["despues"]
        ruta = os.path.join(EVIDENCIA, nombre)
        with open(ruta, "rb") as f:
            jpg = f.read()
        img = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_GRAYSCALE)
        if img is None:
            return
        gris = cv2.resize(img, (320, 180), interpolation=cv2.INTER_AREA)
        _ultima_despues["v"], _ultima_despues["t"] = (jpg, gris), os.path.getmtime(ruta)
    except Exception as e:
        print("No se pudo cargar la última foto después:", e)

class Vigia:
    # Sigue una sesión: foto "antes" con la puerta cerrada al inicio y foto "después"
    # con la puerta cerrada al final. Si la zona cambió, se guarda la pareja ligada al llavero.
    def __init__(self):
        self.reiniciar()

    def reiniciar(self):
        self.clave = None
        self.datos = None
        self.inicio = 0
        self.abierta_vista = False
        self.antes = None
        self.despues = None
        self.despues_nitida = None
        self.lugares_inicio = None
        self.cerrada_desde = None
        self.detectado = False
        self.previa = None

    def paso(self, est, ahora, jpeg, gris):
        ses = est.get("sesion")
        clave = (ses.get("uid"), ses.get("desde")) if ses else None
        if clave != self.clave:
            if self.clave is not None:
                self._cerrar()
            self.reiniciar()
            if clave is not None:
                self.clave = clave
                self.datos = ses
                self.inicio = ahora
                try:
                    with open(LUGARES, encoding="utf-8") as f:
                        self.lugares_inicio = json.load(f)   # estado al abrir, antes de que la detección en vivo lo cambie
                except (OSError, ValueError):
                    self.lugares_inicio = None
            return
        if clave is None:
            return
        puerta = est.get("puerta")
        if puerta == "abierta":
            self.abierta_vista = True
            self.cerrada_desde = None
            self.detectado = False
            self.despues_nitida = None
            self.previa = None
        elif puerta == "cerrada":
            if not self.abierta_vista:
                if ahora - self.inicio >= SEGUNDOS_ESTABILIZAR:   # se renueva: queda la última NÍTIDA con la puerta aún cerrada
                    g = gris()
                    if es_nitida(g):                  # una foto movida (puerta empujada) haría ver todo como ausente
                        self.antes = (jpeg(), g)
            else:
                if self.cerrada_desde is None:
                    self.cerrada_desde = ahora
                self.despues = (jpeg(), gris())
                g = self.despues[1]
                quieta = self.previa is not None and float(np.abs(g.astype(np.int16) - self.previa).mean()) < UMBRAL_QUIETA
                self.previa = g.astype(np.int16)
                if quieta and es_nitida(g):
                    self.despues_nitida = self.despues     # la que se usa para detectar: una foto movida daría estados falsos
                if not self.detectado and self.despues_nitida is not None and ahora - self.cerrada_desde >= SEGUNDOS_DETECTAR:
                    self.detectado = True                  # se detecta ya, con la luz encendida, sin esperar a que acabe la sesión
                    self._detectar()

    def _cerrar(self):
        # Mide cuánto tarda el procesamiento de la sesión (comparar lugares, anotar movimientos y guardar evidencia).
        t0 = time.perf_counter()
        try:
            self._cerrar_interno()
        finally:
            if self.datos is not None and self.despues is not None:
                seg = time.perf_counter() - t0
                temp, ram_mb, _, cpu = leer_rendimiento()
                rl_db.guardar_latencia(self.datos.get("uid"), self.datos.get("nombre"), seg, temp, ram_mb, cpu)
                print("Procesamiento de la sesión: %.2f s" % seg)

    def foto_antes(self):
        # La foto "antes" ideal es la "después" de la sesión anterior: la caja queda cerrada entre sesiones (misma luz, mismo
        # estado, puerta cerrada y quieta). La tomada al abrir sale a veces con la puerta ya en movimiento y infla el cambio.
        previa = _ultima_despues["v"]
        if previa is not None and time.time() - _ultima_despues["t"] < HORAS_VALIDA_ANTES * 3600:
            return previa
        return self.antes

    def _detectar(self):
        antes_foto = self.foto_antes()
        registrar_deteccion(self.despues_nitida[1], antes_foto[1] if antes_foto is not None else None, self.datos, self.despues_nitida[0], self.lugares_inicio)
        try:                                                # lo siguiente se compara contra lo ya anotado (sin repetir "tomó")
            with open(LUGARES, encoding="utf-8") as f:
                self.lugares_inicio = json.load(f)
        except (OSError, ValueError):
            pass

    def _cerrar_interno(self):
        if self.detectado:
            pass                                            # ya se detectó al cerrar la puerta
        elif self.despues_nitida is not None and np is not None:
            self._detectar()
        else:
            print("Detección omitida: no hubo foto estable y nítida al cerrar (nitidez/movimiento)")
        if self.despues is None or self.datos is None:
            return
        antes = self.foto_antes()
        if antes is None:
            antes = self.despues
        if antes[0] is None or self.despues[0] is None or np is None:
            return
        cambio = fraccion_cambio(antes[1], self.despues[1])
        # Cada sesión deja su pareja de fotos, haya cambiado algo o no.
        guardar_evidencia(self.datos, antes, self.despues, cambio)
        print("Evidencia guardada, cambio", round(cambio, 4), "uid", self.datos.get("uid"))
        if self.despues_nitida is not None:
            _ultima_despues["v"], _ultima_despues["t"] = self.despues_nitida, time.time()

# ---------- Rendimiento de la Raspberry Pi (temperatura, RAM, CPU) ----------
_cpu_previo = {"total": None, "ocioso": None}

def leer_rendimiento():
    # Devuelve (temp_c, ram_mb, ram_pct, cpu_pct); lo que no se pueda leer queda en None.
    temp = ram_mb = ram_pct = cpu = None
    try:
        with open("/sys/class/thermal/thermal_zone0/temp") as f:
            temp = round(int(f.read().strip()) / 1000.0, 1)
    except (OSError, ValueError):
        pass
    try:
        info = {}
        with open("/proc/meminfo") as f:
            for linea in f:
                k, _, v = linea.partition(":")
                info[k] = int(v.split()[0])
        usada = info["MemTotal"] - info["MemAvailable"]
        ram_mb = round(usada / 1024.0, 1)
        ram_pct = round(100.0 * usada / info["MemTotal"], 1)
    except (OSError, KeyError, ValueError):
        pass
    try:
        with open("/proc/stat") as f:
            c = [int(x) for x in f.readline().split()[1:]]
        total, ocioso = sum(c), c[3] + c[4]
        if _cpu_previo["total"] is not None and total > _cpu_previo["total"]:
            cpu = round(100.0 * (1 - (ocioso - _cpu_previo["ocioso"]) / (total - _cpu_previo["total"])), 1)
        _cpu_previo["total"], _cpu_previo["ocioso"] = total, ocioso
    except (OSError, ValueError, IndexError):
        pass
    return temp, ram_mb, ram_pct, cpu

SEGUNDOS_MUESTREO = 15

def vigilar_rendimiento():
    leer_rendimiento()   # la primera lectura solo fija la base del CPU
    while True:
        time.sleep(SEGUNDOS_MUESTREO)
        try:
            t, r, rp, c = leer_rendimiento()
            rl_db.guardar_rendimiento(t, r, rp, c)
        except Exception as e:
            print("Rendimiento:", e)

_alarma_vista = {"id": None}

def revisar_alarma(est):
    # resguardalab.py anota en estado.json cada alarma de apertura sin llavero; aquí se toma la foto.
    al = est.get("alarma")
    if not al or al.get("id") == _alarma_vista["id"]:
        return
    _alarma_vista["id"] = al.get("id")
    minutos = minutos_desde(al.get("hora"))
    if minutos is None or minutos > 1 or not camara.activa:
        return          # alarma vieja (el panel se reinició) o sin cámara
    time.sleep(2)       # la luz se enciende con la alarma; se espera a que la cámara ajuste
    jpg = camara.jpeg_actual()
    if jpg:
        foto, sha = guardar_foto_alerta(jpg, "alarma")
        rl_db.poner_foto_alerta(al.get("id"), foto, sha)
        print("Alarma: foto guardada", foto)

def vigilar_sesiones():
    vigia = Vigia()
    while True:
        time.sleep(0.25)
        try:
            revisar_alarma(leer_estado())
            if camara.activa and np is not None:
                vigia.paso(leer_estado(), time.time(), camara.jpeg_actual, camara.gris_actual)
        except Exception as e:
            print("Vigía de evidencia:", e)

def leer_evidencia(q, fecha, limite):
    q = q.strip().lower()
    filas = []
    for fila in reversed(leer_evidencia_csv()):
        if fecha and fila.get("fecha") != fecha:
            continue
        if q and q not in (fila.get("nombre") or "").lower() and q not in (fila.get("uid") or ""):
            continue
        filas.append(fila)
    return filas[:limite]


# ---------- Página ----------
PAGINA = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#4a2f1b">
<title>ResguardaLab</title>
<style>
  :root {
    --madera-oscura: #4a2f1b;
    --madera: #8b5a2b;
    --madera-hover: #74461e;
    --madera-clara: #d2a46d;
    --crema: #f4e9d6;
    --papel: #fffaf1;
    --linea: #e6d6ba;
    --texto: #2e1d10;
    --suave: #6b533f;
    --boton-texto: #fffaf1;
    --sec-fondo: #efe0c6;
    --sec-texto: #4a2f1b;
    --ok: #2f6f33;       --ok-fondo: #e3f1df;
    --mal: #a8332a;      --mal-fondo: #f9e1dc;
    --aviso: #8f5608;    --aviso-fondo: #fbecc8;
    --sombra: 0 2px 6px rgba(74,47,27,.14), 0 10px 28px rgba(74,47,27,.08);
  }
  * { box-sizing: border-box; }
  [hidden] { display: none !important; }
  html { scroll-behavior: smooth; scroll-padding-top: 76px; }
  body {
    margin: 0; color: var(--texto); line-height: 1.5;
    font-family: system-ui, -apple-system, "Segoe UI", Roboto, Arial, sans-serif;
    background-color: var(--crema);
    background-image:
      repeating-linear-gradient(90deg, rgba(120,80,40,.05) 0 2px, transparent 2px 58px),
      repeating-linear-gradient(0deg, rgba(120,80,40,.035) 0 1px, transparent 1px 11px);
  }
  h1, h2 { font-family: Georgia, "Times New Roman", serif; letter-spacing: .01em; }
  :focus-visible { outline: 3px solid var(--madera-clara); outline-offset: 2px; }

  /* ----- Cabecera ----- */
  .cabecera {
    position: sticky; top: 0; z-index: 5; color: #f6e8d0;
    background:
      repeating-linear-gradient(90deg, rgba(0,0,0,.10) 0 2px, transparent 2px 120px),
      linear-gradient(180deg, #5d3b22, #4a2f1b);
    border-bottom: 3px solid #2f1c0f; box-shadow: 0 4px 14px rgba(0,0,0,.28);
  }
  .cabecera .barra { max-width: 1180px; margin: 0 auto; padding: 10px 16px; display: flex; align-items: center; gap: 14px; flex-wrap: wrap; }
  .marca { display: flex; align-items: center; gap: 10px; margin-right: auto; }
  .marca svg { width: 34px; height: 34px; color: #f0c98c; flex: none; }
  .marca h1 { font-size: 1.35rem; margin: 0; line-height: 1.1; color: #fbefd9; }
  .marca small { display: block; color: #d9bd94; font-size: .78rem; }
  nav.menu { display: flex; gap: 2px; overflow-x: auto; max-width: 100%; }
  nav.menu a { color: #f6e8d0; text-decoration: none; padding: 7px 11px; border-radius: 999px; font-size: .92rem; white-space: nowrap; }
  nav.menu a:hover { background: rgba(255,255,255,.14); }
  .cabecera button.salir { background: rgba(255,255,255,.14); color: #fbefd9; padding: 8px 14px; min-height: 0; font-size: .92rem; }
  .cabecera button.salir:hover { background: rgba(255,255,255,.24); }

  /* ----- Estructura ----- */
  main { max-width: 1180px; margin: 0 auto; padding: 16px; display: grid; gap: 16px; grid-template-columns: 1fr; }
  @media (min-width: 900px) {
    main#app { grid-template-columns: repeat(12, 1fr); }
    .c12 { grid-column: 1 / -1; } .c7 { grid-column: span 7; } .c5 { grid-column: span 5; }
  }
  section.caja {
    background: var(--papel); border: 1px solid var(--linea); border-radius: 18px;
    padding: 18px; box-shadow: var(--sombra); min-width: 0;
  }
  h2 { font-size: 1.28rem; margin: 0 0 4px; padding-left: 12px; border-left: 5px solid var(--madera); line-height: 1.25; }
  .nota { color: var(--suave); font-size: .9rem; margin: 2px 0 12px; }
  small { color: var(--suave); }
  .ok { color: var(--ok); } .mal { color: var(--mal); } .aviso { color: var(--aviso); }
  p { margin: 8px 0; }

  /* ----- Botones y campos ----- */
  button {
    font: inherit; font-weight: 600; min-height: 44px; padding: 10px 18px; border: 0; border-radius: 12px;
    background: var(--madera); color: var(--boton-texto); cursor: pointer; transition: background .15s, transform .05s;
  }
  button:hover { background: var(--madera-hover); }
  button:active { transform: translateY(1px); }
  button:disabled { opacity: .5; cursor: not-allowed; }
  button.sec { background: var(--sec-fondo); color: var(--sec-texto); }
  button.sec:hover { filter: brightness(.95); }
  button.peligro { background: var(--mal); color: #fff; min-height: 38px; padding: 6px 12px; }
  button.chico { min-height: 38px; padding: 6px 12px; font-size: .9rem; border-radius: 10px; }
  button.enlace { background: none; color: var(--madera); padding: 0; min-height: 0; text-decoration: underline; font-weight: 600; }
  input[type=text], input[type=search], input[type=date], input[type=password], input:not([type]), input[inputmode] {
    font: inherit; min-height: 44px; padding: 8px 12px; border: 1.5px solid var(--linea); border-radius: 12px;
    background: var(--papel); color: var(--texto); max-width: 100%;
  }
  input[type=search] { flex: 1 1 220px; min-width: 180px; }
  input:focus { border-color: var(--madera); }
  .fila { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin: 8px 0; }
  .columna { display: grid; gap: 12px; }

  /* ----- Inicio de sesion ----- */
  main#pantalla-login { min-height: calc(100vh - 150px); align-content: center; justify-items: center; }
  .acceso { width: 100%; max-width: 400px; text-align: center; padding: 30px 26px; }
  .acceso .llave { width: 76px; height: 76px; margin: 0 auto 8px; border-radius: 50%; display: grid; place-items: center;
    background: var(--sec-fondo); color: var(--madera); border: 3px solid var(--madera-clara); }
  .acceso .llave svg { width: 40px; height: 40px; }
  .acceso h2 { border: 0; padding: 0; font-size: 1.7rem; }
  .acceso form { text-align: left; margin-top: 16px; }
  .acceso label.campo { font-weight: 600; font-size: .92rem; display: block; margin-bottom: 4px; }
  .acceso .ver { font-size: .88rem; color: var(--suave); display: flex; gap: 8px; align-items: center; }
  .acceso input[type=password], .acceso input[type=text] { width: 100%; }
  #msgLogin:empty { display: none; }
  #msgLogin { background: var(--mal-fondo); padding: 8px 12px; border-radius: 10px; margin: 0; }

  /* ----- Estado en vivo ----- */
  .estado { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; margin-top: 10px; }
  .chip { background: var(--crema); border: 1px solid var(--linea); border-radius: 14px; padding: 10px 14px; }
  .chip .rotulo { display: block; font-size: .75rem; text-transform: uppercase; letter-spacing: .08em; color: var(--suave); }
  .chip b { display: block; font-size: 1.2rem; font-family: Georgia, serif; margin-top: 2px; }
  .chip small { display: block; }
  .alerta { background: var(--mal-fondo); color: var(--mal); border: 1px solid var(--mal); padding: 10px 14px; border-radius: 12px; font-weight: 600; margin-bottom: 8px; }

  /* ----- Video y controles ----- */
  .marco { border: 7px solid var(--madera-oscura); border-radius: 14px; overflow: hidden; background: #000;
    box-shadow: inset 0 0 0 2px rgba(255,255,255,.12), 0 4px 12px rgba(0,0,0,.25); }
  img#video { width: 100%; display: block; aspect-ratio: 16 / 9; object-fit: contain; background: #000; }
  .controles { display: grid; gap: 12px; margin-top: 12px; }
  .controles button { width: 100%; min-height: 54px; font-size: 1.05rem; display: flex; align-items: center; justify-content: center; gap: 10px; }
  .controles svg { width: 22px; height: 22px; flex: none; }

  .resumen { margin-top: 16px; border-top: 1px dashed var(--linea); padding-top: 14px; }
  .resumen .total { font-family: Georgia, serif; font-size: 1.15rem; font-weight: 700; }
  .resumen ul { list-style: none; padding: 0; margin: 10px 0 0; display: grid; gap: 8px; }
  .resumen li { display: flex; align-items: center; gap: 10px; }
  .resumen li span.nombre-h { color: var(--texto); }
  .resumen li em { margin-left: auto; font-style: normal; font-size: .85rem; font-weight: 700; }
  .punto { width: 12px; height: 12px; border-radius: 50%; background: currentColor; flex: none; }
  .punto.neutro { color: var(--suave); }

  /* ----- Lugares de herramientas ----- */
  .lugares { display: grid; grid-template-columns: repeat(auto-fit, minmax(215px, 1fr)); gap: 14px; margin-top: 12px; }
  .lugar { background: var(--crema); border: 1px solid var(--linea); border-radius: 16px; padding: 14px; display: flex; flex-direction: column; gap: 6px; }
  .lugar .num { font-size: .75rem; text-transform: uppercase; letter-spacing: .08em; color: var(--suave); }
  .lugar .nombre { font-family: Georgia, serif; font-size: 1.2rem; font-weight: 700; line-height: 1.2; }
  .lugar .donde { font-size: .82rem; color: var(--suave); }
  .pastilla { display: inline-block; align-self: flex-start; padding: 5px 14px; border-radius: 999px; font-weight: 700; font-size: .95rem; }
  .pastilla.ok { background: var(--ok-fondo); color: var(--ok); }
  .pastilla.mal { background: var(--mal-fondo); color: var(--mal); }
  .pastilla.aviso { background: var(--aviso-fondo); color: var(--aviso); }
  .pastilla.neutro { background: var(--sec-fondo); color: var(--sec-texto); }
  .lugar .quien { font-size: .88rem; }
  details.cal { margin-top: auto; border-top: 1px dashed var(--linea); padding-top: 8px; }
  details.cal summary { cursor: pointer; font-weight: 600; color: var(--madera); font-size: .9rem; list-style: none; }
  details.cal summary::-webkit-details-marker { display: none; }
  details.cal summary::before { content: "▸ "; }
  details.cal[open] summary::before { content: "▾ "; }
  details.cal .datos { font-size: .82rem; color: var(--suave); margin: 6px 0; }
  details.cal .fila { margin: 6px 0 0; }

  /* ----- Tablas ----- */
  .tabla { overflow-x: auto; border: 1px solid var(--linea); border-radius: 12px; margin-top: 8px; }
  table { width: 100%; border-collapse: collapse; font-size: .93rem; }
  th { background: var(--crema); color: var(--suave); font-size: .78rem; text-transform: uppercase; letter-spacing: .06em; }
  th, td { text-align: left; padding: 9px 12px; border-bottom: 1px solid var(--linea); white-space: nowrap; }
  tbody tr:nth-child(even) { background: rgba(139,90,43,.06); }
  tbody tr:last-child td { border-bottom: 0; }
  td.vacia { text-align: center; color: var(--suave); padding: 22px; white-space: normal; }
  .etiqueta { display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: .82rem; font-weight: 700; }
  .etiqueta.ok { background: var(--ok-fondo); color: var(--ok); }
  .etiqueta.mal { background: var(--mal-fondo); color: var(--mal); }
  .etiqueta.aviso { background: var(--aviso-fondo); color: var(--aviso); }
  .etiqueta.neutro { background: var(--sec-fondo); color: var(--sec-texto); }
  .pie { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; justify-content: space-between; margin-top: 10px; }
  .pie .botones { display: flex; gap: 8px; flex-wrap: wrap; }
  .tabla td.uid { font-variant-numeric: tabular-nums; color: var(--suave); }
  @media (max-width: 620px) { .solo-ancho { display: none; } th, td { padding: 8px 8px; } }

  /* ----- Evidencia ----- */
  .evidencias { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 14px; margin-top: 10px; }
  .evidencia { background: var(--crema); border: 1px solid var(--linea); border-radius: 14px; padding: 12px; }
  .evidencia b { display: block; font-family: Georgia, serif; font-size: 1.05rem; }
  .evidencia .fotos { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-top: 8px; }
  .evidencia img { width: 100%; border-radius: 8px; display: block; background: #000; }

  /* ----- Visor de fotos ----- */
  .visor { position: fixed; inset: 0; background: rgba(20,10,4,.78); display: flex; align-items: center; justify-content: center; padding: 14px; z-index: 20; }
  .visorCaja { background: var(--papel); border: 4px solid var(--madera-oscura); border-radius: 16px; padding: 14px; max-width: 1000px; width: 100%; max-height: 95vh; overflow: auto; }
  .visorFotos { display: grid; grid-template-columns: 1fr; gap: 12px; }
  @media (min-width: 700px) { .visorFotos { grid-template-columns: 1fr 1fr; } }
  .visorFotos img { width: 100%; border-radius: 10px; background: #000; }
  .visorFotos p { margin: 0 0 4px; font-weight: 700; }

  footer.pie-pagina { text-align: center; color: var(--suave); font-size: .82rem; padding: 6px 16px 26px; }
  @media (prefers-reduced-motion: reduce) { html { scroll-behavior: auto; } button { transition: none; } }
</style>
</head>
<body>
<header class="cabecera">
  <div class="barra">
    <div class="marca">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="8" width="18" height="12" rx="2"/><path d="M9 8V6a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/><path d="M3 13h18"/><path d="M11 12v3h2v-3"/></svg>
      <div><h1>ResguardaLab</h1><small>Gabinete de herramientas · Equipo 6</small></div>
    </div>
    <nav class="menu" id="menu" hidden aria-label="Secciones">
      <a href="#sec-inicio">Inicio</a>
      <a href="#sec-herramientas">Herramientas</a>
      <a href="#sec-movimientos">Movimientos</a>
      <a href="#sec-accesos">Accesos</a>
      <a href="#sec-evidencia">Evidencia</a>
      <a href="#sec-rendimiento">Rendimiento</a>
      <a href="#sec-llaveros">Llaveros</a>
    </nav>
    <button class="salir" id="salir" hidden>Salir</button>
  </div>
</header>

<main id="pantalla-login" hidden>
  <section class="caja acceso">
    <div class="llave" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/><circle cx="12" cy="15.5" r="1.2"/></svg></div>
    <h2>Bienvenido</h2>
    <p class="nota">Panel del gabinete de herramientas. Escribe la contraseña para entrar.</p>
    <form id="formLogin" class="columna">
      <div>
        <label class="campo" for="clave">Contraseña</label>
        <input type="password" id="clave" autocomplete="current-password" required>
      </div>
      <label class="ver"><input type="checkbox" id="verClave"> Mostrar contraseña</label>
      <button type="submit">Entrar</button>
      <p id="msgLogin" class="mal" role="alert"></p>
    </form>
  </section>
</main>

<main id="app" hidden>
  <div id="alertas" class="c12"></div>

  <section class="caja c12" id="sec-inicio">
    <h2>Estado en vivo</h2>
    <div class="estado">
      <div class="chip"><span class="rotulo">Control</span><b id="t-control">...</b></div>
      <div class="chip"><span class="rotulo">Puerta</span><b id="t-puerta">...</b></div>
      <div class="chip"><span class="rotulo">Sesión</span><b id="t-sesion">...</b><small id="t-sesion-det"></small></div>
      <div class="chip"><span class="rotulo">Luz</span><b id="t-luz">...</b></div>
    </div>
  </section>

  <section class="caja c7">
    <h2>Video en vivo</h2>
    <p class="nota">Lo que ve la cámara dentro del gabinete.</p>
    <div class="marco"><img id="video" alt="Video de la cámara"></div>
    <p id="msgCamara"></p>
  </section>

  <section class="caja c5">
    <h2>Controles</h2>
    <p class="nota">Abre la cerradura solo si hay una persona frente a la puerta.</p>
    <div class="controles">
      <button data-accion="abrir"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 7.5-2"/></svg>Abrir cerradura 8 s</button>
      <button class="sec" data-accion="luz" id="btn-luz" data-valor="on"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z"/></svg><span>Prender luz</span></button>
    </div>
    <p id="msgCmd" aria-live="polite"></p>
    <div class="resumen" id="resumen"></div>
  </section>

  <section class="caja c12" id="sec-herramientas">
    <h2>Lugares de herramientas</h2>
    <p class="nota">La cámara compara cada lugar con dos fotos de referencia, con la herramienta puesta y con el lugar vacío, y decide cuál se parece más. Si no está segura, el lugar queda "Dudoso" y no cambia de estado.</p>
    <p id="msgDeteccion"></p>
    <div id="faltantes"></div>
    <div id="lugares" class="lugares"></div>
    <p id="msgCal" aria-live="polite"></p>
  </section>

  <section class="caja c12" id="sec-movimientos">
    <h2>Movimiento de herramientas</h2>
    <p class="nota">Quién tomó cada herramienta y quién la devolvió. Se compara lo que ve la cámara al abrir y al cerrar la puerta de cada sesión.</p>
    <div class="tabla">
      <table>
        <thead><tr><th>Fecha</th><th>Hora</th><th>Herramienta</th><th>Evento</th><th>Nombre</th><th class="solo-ancho">UID</th></tr></thead>
        <tbody id="movimientos"></tbody>
      </table>
    </div>
    <div class="pie" id="pieMov"></div>
  </section>

  <section class="caja c12" id="sec-accesos">
    <h2>Registro de accesos</h2>
    <div class="fila">
      <input type="search" id="busca" placeholder="Buscar por nombre o UID" aria-label="Buscar por nombre o UID">
      <input type="date" id="fecha" aria-label="Filtrar por fecha">
      <button class="sec" id="limpiar">Quitar filtros</button>
    </div>
    <div class="tabla">
      <table>
        <thead><tr><th>Fecha</th><th>Hora</th><th>Nombre</th><th class="solo-ancho">UID</th><th>Evento</th></tr></thead>
        <tbody id="registro"></tbody>
      </table>
    </div>
    <div class="pie" id="pieReg"></div>
  </section>

  <section class="caja c12" id="sec-evidencia">
    <h2>Evidencia de cambios</h2>
    <p class="nota">Cada sesión deja una pareja de fotos, antes y después, ligada al llavero de la sesión, haya cambiado algo o no. El número de cambio indica cuánto cambió la zona de herramientas.</p>
    <div class="fila">
      <input type="search" id="buscaEv" placeholder="Buscar por nombre o UID" aria-label="Buscar evidencia por nombre o UID">
      <input type="date" id="fechaEv" aria-label="Filtrar evidencia por fecha">
      <button class="sec" id="limpiarEv">Quitar filtros</button>
    </div>
    <div id="evidencias" class="evidencias"></div>
    <div class="pie" id="pieEv"></div>
  </section>

  <section class="caja c12" id="sec-rendimiento">
    <h2>Rendimiento de la Raspberry Pi 3</h2>
    <p class="nota">Temperatura, memoria RAM y procesador, medidos cada 15 segundos, y cuánto tarda el procesamiento de cada sesión (comparar lugares, anotar movimientos y guardar evidencia). La meta de la propuesta es menos de 5 s por sesión.</p>
    <div id="rendimiento"></div>
    <div class="tabla">
      <table>
        <thead><tr><th>Fecha</th><th>Hora</th><th>Nombre</th><th>Procesamiento</th></tr></thead>
        <tbody id="latencias"></tbody>
      </table>
    </div>
  </section>

  <section class="caja c12" id="sec-llaveros">
    <h2>Llaveros</h2>
    <p class="nota">Para dar de alta uno nuevo, pulsa "Leer llavero", acércalo al lector y escribe solo el nombre. El UID se llena solo.</p>
    <div class="fila">
      <button id="btnLeer" data-accion="leer">Leer llavero nuevo (30 s)</button>
      <button class="sec" id="btnCancelarAlta" data-accion="alta_cancelar" hidden>Cancelar lectura</button>
    </div>
    <p id="msgLeer"></p>
    <form id="formAlta" class="fila">
      <input id="altaUid" inputmode="numeric" placeholder="UID del llavero" aria-label="UID del llavero" required>
      <input id="altaNombre" placeholder="Nombre" aria-label="Nombre" maxlength="40" required>
      <button type="submit">Dar de alta</button>
    </form>
    <p id="msgAlta"></p>
    <p class="nota">Llaveros desconocidos recientes (toca uno para copiar su UID):</p>
    <div id="desconocidos" class="fila"></div>
    <div class="tabla">
      <table>
        <thead><tr><th>Nombre</th><th>UID</th><th></th></tr></thead>
        <tbody id="usuarios"></tbody>
      </table>
    </div>
  </section>
</main>

<footer class="pie-pagina">ResguardaLab · Cómputo Integrado · FIME UANL</footer>

<div id="visor" class="visor" hidden>
  <div class="visorCaja">
    <div class="fila" style="justify-content: space-between;">
      <b id="visorInfo"></b>
      <button class="sec" id="cerrarVisor">Cerrar</button>
    </div>
    <div class="visorFotos">
      <div><p>ANTES (puerta cerrada, al entrar)</p><img id="visorAntes" alt="Foto antes"></div>
      <div><p>DESPUÉS (puerta cerrada, al salir)</p><img id="visorDespues" alt="Foto después"></div>
    </div>
  </div>
</div>

<script>
const $ = (id) => document.getElementById(id);
const esc = (t) => { const d = document.createElement("div"); d.textContent = t == null ? "" : String(t); return d.innerHTML.replace(/"/g, "&quot;"); };
const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
function fechaBonita(f) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(f || "");
  return m ? (parseInt(m[3], 10) + " " + MESES[parseInt(m[2], 10) - 1] + " " + m[1]) : (f || "");
}
// Solo reescribe un bloque si cambió: evita parpadeos y que se pierda un clic.
const ultimo = {};
function pintar(id, html) { if (ultimo[id] !== html) { ultimo[id] = html; $(id).innerHTML = html; } }

// Cuántas filas se muestran de cada lista y de cuántas en cuántas se agregan.
const paso = { mov: 10, reg: 10, ev: 6 };
const limite = { mov: 10, reg: 10, ev: 6 };
const maximo = { mov: 500, reg: 1000, ev: 200 };
function pie(clave, hayMas, texto) {
  const b = [];
  if (hayMas) b.push('<button class="sec chico" data-mas="' + clave + '">Mostrar más</button>');
  if (limite[clave] > paso[clave]) b.push('<button class="sec chico" data-menos="' + clave + '">Mostrar menos</button>');
  return '<small>' + esc(texto) + '</small><div class="botones">' + b.join("") + '</div>';
}
function textoPie(n, hayMas, singular, plural) {
  if (n === 0) return "";
  return "Mostrando " + n + " " + (n === 1 ? singular : plural) + (hayMas ? ", los más recientes." : ".");
}

function abrirVisor(b) {
  $("visorInfo").textContent = b.dataset.info || "";
  $("visorAntes").src = "/evidencia/" + b.dataset.fotoAntes;
  $("visorDespues").src = "/evidencia/" + b.dataset.fotoDespues;
  $("visor").hidden = false;
}
function cerrarVisor() {
  $("visor").hidden = true;
  $("visorAntes").removeAttribute("src");
  $("visorDespues").removeAttribute("src");
}
$("video").addEventListener("error", () => setTimeout(reconectarVideo, 2000));
$("cerrarVisor").addEventListener("click", cerrarVisor);
$("visor").addEventListener("click", (ev) => { if (ev.target.id === "visor") cerrarVisor(); });
document.addEventListener("keydown", (ev) => { if (ev.key === "Escape") cerrarVisor(); });
let temporizadores = [];

async function api(ruta, datos) {
  const opciones = { method: datos ? "POST" : "GET", credentials: "same-origin", headers: {} };
  if (datos) { opciones.headers["Content-Type"] = "application/json"; opciones.body = JSON.stringify(datos); }
  const r = await fetch(ruta, opciones);
  const j = await r.json().catch(() => ({}));
  if (r.status === 401 && ruta !== "/api/login") { mostrarLogin(); throw new Error("Sesión vencida. Vuelve a entrar."); }
  if (!r.ok) throw new Error(j.error || ("Error " + r.status));
  return j;
}

function msg(id, texto, error) { const el = $(id); el.textContent = texto; el.className = error ? "mal" : "ok"; }

function mostrarLogin() {
  temporizadores.forEach(clearInterval); temporizadores = [];
  $("app").hidden = true; $("salir").hidden = true; $("menu").hidden = true; $("pantalla-login").hidden = false;
  $("video").removeAttribute("src");
  setTimeout(() => $("clave").focus(), 50);
}

function reconectarVideo() {
  if ($("app").hidden) return;
  $("video").src = "/stream.mjpg?t=" + Date.now();
}

function mostrarApp() {
  $("pantalla-login").hidden = true; $("app").hidden = false; $("salir").hidden = false; $("menu").hidden = false;
  reconectarVideo();
  if (temporizadores.length === 0) {
    temporizadores = [setInterval(cargarEstado, 1000), setInterval(cargarRegistro, 10000), setInterval(cargarUsuarios, 30000), setInterval(cargarEvidencia, 30000), setInterval(cargarMovimientos, 10000), setInterval(cargarRendimiento, 5000), setInterval(reconectarVideo, 30000)];
  }
  cargarEstado(); cargarRegistro(); cargarUsuarios(); cargarEvidencia(); cargarMovimientos(); cargarRendimiento();
}

function poner(id, texto, clase) { pintar(id, '<span class="' + (clase || "") + '">' + esc(texto) + '</span>'); }

async function cargarEstado() {
  try {
    const d = await api("/api/estado");
    const e = d.estado || {};
    const linea = d.en_linea;
    poner("t-control", linea ? "En línea" : "Sin conexión", linea ? "ok" : "mal");
    if (!linea) {
      ["t-puerta", "t-sesion", "t-luz"].forEach((id) => poner(id, "—", "aviso"));
      $("t-sesion-det").textContent = "";
    } else {
      if (e.puerta === "cerrada") poner("t-puerta", "Cerrada", "ok");
      else if (e.puerta === "abierta") poner("t-puerta", "Abierta", "mal");
      else poner("t-puerta", "Sin sensor", "aviso");
      if (e.sesion) {
        poner("t-sesion", e.sesion.nombre, "aviso");
        $("t-sesion-det").textContent = "Desde las " + String(e.sesion.desde || "").slice(11, 19);
      } else {
        poner("t-sesion", "Libre", "ok");
        $("t-sesion-det").textContent = "";
      }
      poner("t-luz", e.luz ? "Encendida" : "Apagada", e.luz ? "aviso" : "");
      $("btn-luz").querySelector("span").textContent = e.luz ? "Apagar luz" : "Prender luz";
      $("btn-luz").dataset.valor = e.luz ? "off" : "on";
    }
    pintarAlta(e.alta, d.alta_restante);
    pintar("alertas", d.alertas.map((a) => '<div class="alerta">' + esc(a) + '</div>').join("") +
      ((d.estado && d.estado.retenida) ? '<div class="fila"><button class="sec chico" data-accion="liberar">Liberar sesión retenida</button></div>' : '') +
      ((d.alertas_db || []).length ? '<details class="cal"><summary>Últimas alertas registradas</summary>' + d.alertas_db.map((a) =>
        '<div class="quien"><small><b>' + esc(a.tipo) + '</b> · ' + esc(fechaBonita(a.fecha)) + ' ' + esc(a.hora) + ' · ' + esc(a.detalle || "") +
        (a.foto ? ' · <a href="/evidencia/' + esc(a.foto) + '" target="_blank">ver foto</a>' : '') + '</small></div>').join("") + '</details>' : ''));
    $("msgCamara").textContent = d.camara ? "" : "Cámara no disponible: " + (d.camara_error || "sin detalle");
    pintarLugares(d.lugares || [], d.deteccion, d.faltantes || []);
  } catch (err) {
    $("msgCmd").textContent = err.message;
  }
}

let ultimoUidLeido = null;
function pintarAlta(alta, restante) {
  const activo = alta && alta.activo && restante !== null && restante > 0;
  $("btnCancelarAlta").hidden = !activo;
  $("btnLeer").disabled = !!activo;
  if (!activo) return;
  if (alta.uid) {
    if (String(alta.uid) !== ultimoUidLeido) {
      $("altaUid").value = alta.uid;
      ultimoUidLeido = String(alta.uid);
    }
    msg("msgLeer", "Llavero leído: UID " + alta.uid + ". Escribe el nombre y da de alta.");
  } else {
    msg("msgLeer", "Acerca el llavero al lector. Quedan " + restante + " s.");
  }
}

const abiertos = new Set();   // tarjetas con "Calibrar" desplegado (se conservan al refrescar)
$("lugares").addEventListener("toggle", (ev) => {
  const d = ev.target;
  if (d && d.dataset && d.dataset.det) { if (d.open) abiertos.add(d.dataset.det); else abiertos.delete(d.dataset.det); }
}, true);

const claseEstado = (e) => e === "presente" ? "ok" : e === "ausente" ? "mal" : e === "dudoso" ? "aviso" : "neutro";
const textoEstado = (e) => e === "presente" ? "Presente" : e === "ausente" ? "Ausente" : e === "dudoso" ? "Dudoso" : "Sin marcar";

function pintarLugares(lista, det, faltan) {
  const activa = det && det.activa;
  const enSuLugar = lista.filter((l) => l.estado === "presente").length;
  pintar("resumen", '<div class="total">' + enSuLugar + ' de ' + lista.length + ' herramientas en su lugar</div><ul>' +
    lista.map((l) => '<li class="' + claseEstado(l.estado) + '"><span class="punto"></span><span class="nombre-h">' + esc(l.herramienta || l.nombre) +
      '</span><em>' + textoEstado(l.estado) + '</em></li>').join("") + '</ul>');
  pintar("faltantes", faltan.length
    ? '<div class="alerta"><b>Faltantes al cierre (' + faltan.length + '):</b> ' + faltan.map((f) => esc(f.herramienta) +
        (f.ultimo && f.ultimo.evento === "tomó" ? ' (tomada por ' + esc(f.ultimo.nombre) + ' el ' + esc(fechaBonita(f.ultimo.fecha)) + ' ' + esc(f.ultimo.hora) + ')' : '')).join("; ") + '</div>'
    : (lista.some((l) => l.estado !== "presente" && l.estado !== "ausente")
        ? '<div class="total"><span class="aviso">Sin faltantes confirmados, pero hay lugares sin verificar (dudoso o sin marcar).</span></div>'
        : '<div class="total"><span class="ok">No falta ninguna herramienta.</span></div>'));
  pintar("msgDeteccion", activa
    ? '<span class="etiqueta ok">Detección activa</span> <small>Cámara y OpenCV.</small>'
    : '<span class="etiqueta aviso">Sin detección</span> <small>' + esc(det ? det.motivo : "sin datos") + '. Se muestra el último estado guardado.</small>');
  pintar("lugares", lista.map((l) => {
    const clase = claseEstado(l.estado);
    const texto = textoEstado(l.estado);
    const nums = l.cp === null ? "" :
      '<div class="datos">' + (l.fondo !== null && l.fondo !== undefined ? 'Fondo vacío: ' + l.fondo + ' de objeto en el lugar · ' : '') + 'Parecido a puesta ' + l.cp + (l.cv === null ? ' · sin foto vacía' : ' · a vacío ' + l.cv + ' · margen ' + l.margen) + '</div>';
    const quien = l.ultimo ? '<div class="quien"><small>' + (l.ultimo.evento === "tomó" ? "Tomada por " : "Devuelta por ") + '<b>' + esc(l.ultimo.nombre) +
      '</b> · ' + esc(fechaBonita(l.ultimo.fecha)) + ' ' + esc(l.ultimo.hora) + '</small></div>' : '';
    const manual = activa ? '' :
      '<div class="fila">' +
      '<button class="sec chico" data-lugar="' + esc(l.id) + '" data-estado="presente">Marcar presente</button>' +
      '<button class="sec chico" data-lugar="' + esc(l.id) + '" data-estado="ausente">Marcar ausente</button></div>';
    return '<div class="lugar"><span class="num">Lugar ' + esc(l.id) + '</span>' +
      '<span class="nombre">' + esc(l.herramienta || l.nombre) + '</span>' +
      '<span class="donde">' + esc(l.posicion) + '</span>' +
      '<span class="pastilla ' + clase + '">' + texto + '</span>' + quien +
      '<details class="cal" data-det="' + esc(l.id) + '"' + (abiertos.has(String(l.id)) ? ' open' : '') + '><summary>Detalles y calibración</summary>' + nums +
      '<div class="fila">' +
      '<button class="sec chico" data-cal-lugar="' + esc(l.id) + '" data-cal-tipo="puesta">Guardar puesta</button>' +
      '<button class="sec chico" data-cal-lugar="' + esc(l.id) + '" data-cal-tipo="vacio">Guardar vacío' + (l.tiene_vacio ? ' ✓' : '') + '</button></div>' +
      '<div class="fila"><button class="sec chico" data-ren-lugar="' + esc(l.id) + '" data-ren-nombre="' + esc(l.herramienta || "") + '">Cambiar nombre de la herramienta</button></div>' +
      manual + '</details></div>';
  }).join(""));
}

function etiquetaMovimiento(ev) { return '<span class="etiqueta ' + (ev === "tomó" ? "mal" : "ok") + '">' + (ev === "tomó" ? "Tomó" : "Devolvió") + '</span>'; }
function etiquetaAcceso(ev) {
  const e = String(ev || "");
  const clase = e.startsWith("rechaz") ? "mal" : e === "acceso" ? "ok" : e.startsWith("no abri") ? "aviso" : "neutro";
  return '<span class="etiqueta ' + clase + '">' + esc(e) + '</span>';
}

async function cargarMovimientos() {
  try {
    const d = await api("/api/herramientas?limite=" + Math.min(limite.mov + 1, maximo.mov));
    const hayMas = d.movimientos.length > limite.mov && limite.mov < maximo.mov;
    const filas = d.movimientos.slice(0, limite.mov);
    pintar("movimientos", filas.length
      ? filas.map((m) => '<tr><td>' + esc(fechaBonita(m.fecha)) + '</td><td>' + esc(m.hora) + '</td><td>' + esc(m.herramienta) +
          '</td><td>' + etiquetaMovimiento(m.evento) + '</td><td>' + esc(m.nombre) + '</td><td class="uid solo-ancho">' + esc(m.uid) + '</td></tr>').join("")
      : '<tr><td colspan="6" class="vacia">Todavía no hay movimientos de herramientas.</td></tr>');
    pintar("pieMov", pie("mov", hayMas, textoPie(filas.length, hayMas, "movimiento", "movimientos")));
  } catch (err) { /* sesión vencida ya cambia de pantalla */ }
}

async function cargarRendimiento() {
  try {
    const d = await api("/api/rendimiento");
    const a = d.actual, h = d.hora, l = d.latencias;
    const num = (v, u) => (v === null || v === undefined) ? "sin dato" : v + u;
    const res = (x, u) => x ? ' <small>(última hora: promedio ' + x.promedio + u + ', máximo ' + x.maximo + u + ')</small>' : '';
    pintar("rendimiento",
      '<div class="resumen"><div class="total">Temperatura ' + esc(num(a.temp_c, " °C")) + res(h.temp_c, " °C") + '</div>' +
      '<div class="total">RAM usada ' + esc(num(a.ram_mb, " MB")) + (a.ram_pct !== null ? ' (' + esc(a.ram_pct) + ' % de 1 GB)' : '') + res(h.ram_mb, " MB") + '</div>' +
      '<div class="total">CPU ' + esc(num(a.cpu_pct, " %")) + res(h.cpu_pct, " %") + '</div>' +
      '<div class="total">Procesamiento por sesión: ' + (l.cuenta ? l.cuenta + ' sesiones, promedio ' + esc(l.promedio) + ' s, máximo ' + esc(l.maxima) + ' s, ' + l.bajo_5s + ' de ' + l.cuenta + ' bajo 5 s' : 'todavía no hay sesiones medidas') + '</div></div>');
    pintar("latencias", l.ultimas.length
      ? l.ultimas.map((x) => '<tr><td>' + esc(fechaBonita(x.fecha)) + '</td><td>' + esc(x.hora) + '</td><td>' + esc(x.nombre) + '</td><td>' +
          '<span class="etiqueta ' + (x.segundos < 5 ? "ok" : "mal") + '">' + esc(x.segundos.toFixed(2)) + ' s</span></td></tr>').join("")
      : '<tr><td colspan="4" class="vacia">Todavía no hay sesiones medidas.</td></tr>');
  } catch (err) { /* sesión vencida ya cambia de pantalla */ }
}

async function cargarRegistro() {
  try {
    const q = encodeURIComponent($("busca").value.trim());
    const f = encodeURIComponent($("fecha").value);
    const d = await api("/api/registro?q=" + q + "&fecha=" + f + "&limite=" + Math.min(limite.reg + 1, maximo.reg));
    const hayMas = d.filas.length > limite.reg && limite.reg < maximo.reg;
    const filas = d.filas.slice(0, limite.reg);
    pintar("registro", filas.length
      ? filas.map((r) => {
          const ev = r.evidencia;
          const nombre = ev
            ? '<button class="enlace" data-foto-antes="' + esc(ev.antes) + '" data-foto-despues="' + esc(ev.despues) +
              '" data-info="' + esc(r.nombre + " · " + r.fecha + " " + r.hora + " · " + r.evento) + '">' + esc(r.nombre) + '</button>'
            : esc(r.nombre);
          return "<tr><td>" + esc(fechaBonita(r.fecha)) + "</td><td>" + esc(r.hora) + "</td><td>" + nombre +
            '</td><td class="uid solo-ancho">' + esc(r.uid) + "</td><td>" + etiquetaAcceso(r.evento) + "</td></tr>";
        }).join("")
      : '<tr><td colspan="5" class="vacia">Sin registros con ese filtro.</td></tr>');
    pintar("pieReg", pie("reg", hayMas, textoPie(filas.length, hayMas, "registro", "registros")));
  } catch (err) { /* el estado ya muestra si hay problema */ }
}

async function cargarEvidencia() {
  try {
    const q = encodeURIComponent($("buscaEv").value.trim());
    const f = encodeURIComponent($("fechaEv").value);
    const d = await api("/api/evidencia?q=" + q + "&fecha=" + f + "&limite=" + Math.min(limite.ev + 1, maximo.ev));
    const hayMas = d.evidencias.length > limite.ev && limite.ev < maximo.ev;
    const lista = d.evidencias.slice(0, limite.ev);
    pintar("evidencias", lista.length
      ? lista.map((ev) => '<div class="evidencia"><b>' + esc(ev.nombre) + '</b><small>UID ' + esc(ev.uid) +
          ' · ' + esc(fechaBonita(ev.fecha)) + ' ' + esc(ev.hora) + ' · cambio ' + esc(ev.cambio) + '</small>' +
          '<div class="fotos"><div><small>Antes</small><img loading="lazy" src="/evidencia/' + esc(ev.antes) + '" alt="Antes"></div>' +
          '<div><small>Después</small><img loading="lazy" src="/evidencia/' + esc(ev.despues) + '" alt="Después"></div></div></div>').join("")
      : '<small>Sin evidencias con ese filtro.</small>');
    pintar("pieEv", pie("ev", hayMas, textoPie(lista.length, hayMas, "evidencia", "evidencias")));
  } catch (err) { /* sesión vencida ya cambia de pantalla */ }
}

async function cargarUsuarios() {
  try {
    const d = await api("/api/usuarios");
    pintar("usuarios", d.usuarios.length
      ? d.usuarios.map((u) => '<tr><td>' + esc(u.nombre) + '</td><td class="uid">' + esc(u.uid) + '</td><td>' +
          '<button class="peligro" data-baja="' + esc(u.uid) + '" data-nombre="' + esc(u.nombre) + '">Dar de baja</button></td></tr>').join("")
      : '<tr><td colspan="3" class="vacia">No hay llaveros dados de alta.</td></tr>');
    const x = await api("/api/desconocidos");
    pintar("desconocidos", x.llaveros.length
      ? x.llaveros.map((k) => '<button class="sec chico" data-uid="' + esc(k.uid) + '">' + esc(k.uid) + ' · ' + esc(k.visto) + '</button>').join("")
      : "<small>Ninguno reciente.</small>");
  } catch (err) { /* sesión vencida ya cambia de pantalla */ }
}

const recargar = { mov: cargarMovimientos, reg: cargarRegistro, ev: cargarEvidencia };

document.addEventListener("click", async (ev) => {
  const b = ev.target.closest("button");
  if (!b) return;
  try {
    if (b.dataset.mas) {
      limite[b.dataset.mas] += paso[b.dataset.mas];
      recargar[b.dataset.mas]();
    } else if (b.dataset.menos) {
      limite[b.dataset.menos] = paso[b.dataset.menos];
      recargar[b.dataset.menos]();
    } else if (b.dataset.accion === "abrir") {
      if (!confirm("¿Abrir la cerradura 8 segundos?\nConfirma que hay una persona frente a la puerta.")) return;
      await api("/api/comando", { accion: "abrir", valor: "8" });
      msg("msgCmd", "Orden enviada: cerradura abierta 8 s.");
    } else if (b.dataset.accion === "liberar") {
      if (!confirm("¿Liberar la sesión retenida? Confirma que ya revisaste la herramienta.")) return;
      await api("/api/comando", { accion: "liberar", valor: "" });
      msg("msgCmd", "Orden enviada: sesión retenida liberada.");
      setTimeout(cargarEstado, 800);
    } else if (b.dataset.accion === "luz") {
      await api("/api/comando", { accion: "luz", valor: b.dataset.valor });
      msg("msgCmd", "Orden enviada: luz " + (b.dataset.valor === "on" ? "encendida." : "apagada."));
      setTimeout(cargarEstado, 800);
    } else if (b.dataset.fotoAntes) {
      abrirVisor(b);
    } else if (b.dataset.accion === "leer") {
      ultimoUidLeido = null;
      $("altaUid").value = "";
      await api("/api/comando", { accion: "alta", valor: "30" });
      msg("msgLeer", "Acerca el llavero al lector.");
      cargarEstado();
    } else if (b.dataset.accion === "alta_cancelar") {
      await api("/api/comando", { accion: "alta_cancelar", valor: "" });
      msg("msgLeer", "Lectura cancelada.");
      cargarEstado();
    } else if (b.dataset.renLugar) {
      const nuevo = prompt("Nombre de la herramienta del lugar " + b.dataset.renLugar + ":", b.dataset.renNombre || "");
      if (nuevo === null) return;
      await api("/api/herramientas/nombre", { lugar: b.dataset.renLugar, nombre: nuevo });
      msg("msgCal", "Nombre guardado.");
      cargarEstado();
    } else if (b.dataset.calLugar) {
      msg("msgCal", "Guardando la foto de referencia...");
      const r = await api("/api/calibrar", { lugar: b.dataset.calLugar, tipo: b.dataset.calTipo });
      msg("msgCal", r.mensaje || "Guardado.");
      cargarEstado();
    } else if (b.dataset.lugar) {
      await api("/api/lugares", { id: b.dataset.lugar, estado: b.dataset.estado });
      cargarEstado();
    } else if (b.dataset.baja) {
      if (!confirm("¿Dar de baja a " + b.dataset.nombre + " (UID " + b.dataset.baja + ")?")) return;
      await api("/api/usuarios/baja", { uid: b.dataset.baja });
      msg("msgAlta", "Llavero dado de baja.");
      cargarUsuarios();
    } else if (b.dataset.uid) {
      $("altaUid").value = b.dataset.uid;
      $("altaNombre").focus();
    }
  } catch (err) {
    if (b.dataset.accion === "abrir" || b.dataset.accion === "luz") msg("msgCmd", err.message, true);
    else if (b.dataset.calLugar || b.dataset.renLugar) msg("msgCal", err.message, true);
    else if (b.dataset.baja) msg("msgAlta", err.message, true);
    else msg("msgCmd", err.message, true);
  }
});

$("verClave").addEventListener("change", () => { $("clave").type = $("verClave").checked ? "text" : "password"; });
$("formLogin").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  try {
    await api("/api/login", { clave: $("clave").value });
    $("clave").value = ""; $("msgLogin").textContent = ""; $("verClave").checked = false; $("clave").type = "password";
    mostrarApp();
  } catch (err) { $("msgLogin").textContent = err.message; }
});

$("formAlta").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  try {
    await api("/api/usuarios/alta", { uid: $("altaUid").value.trim(), nombre: $("altaNombre").value.trim() });
    $("altaUid").value = ""; $("altaNombre").value = "";
    msg("msgAlta", "Llavero dado de alta.");
    ultimoUidLeido = null;
    api("/api/comando", { accion: "alta_cancelar", valor: "" }).catch(() => {});
    cargarUsuarios();
    cargarEstado();
  } catch (err) { msg("msgAlta", err.message, true); }
});

// Al cambiar un filtro se vuelve a mostrar solo la primera tanda.
let tiempoBusca = null;
const nuevoFiltroReg = () => { limite.reg = paso.reg; cargarRegistro(); };
$("busca").addEventListener("input", () => { clearTimeout(tiempoBusca); tiempoBusca = setTimeout(nuevoFiltroReg, 300); });
$("fecha").addEventListener("change", nuevoFiltroReg);
$("limpiar").addEventListener("click", () => { $("busca").value = ""; $("fecha").value = ""; nuevoFiltroReg(); });

let tiempoBuscaEv = null;
const nuevoFiltroEv = () => { limite.ev = paso.ev; cargarEvidencia(); };
$("buscaEv").addEventListener("input", () => { clearTimeout(tiempoBuscaEv); tiempoBuscaEv = setTimeout(nuevoFiltroEv, 300); });
$("fechaEv").addEventListener("change", nuevoFiltroEv);
$("limpiarEv").addEventListener("click", () => { $("buscaEv").value = ""; $("fechaEv").value = ""; nuevoFiltroEv(); });

$("salir").addEventListener("click", async () => { try { await api("/api/logout", {}); } catch (e) {} mostrarLogin(); });

(async () => {
  try { await api("/api/estado"); mostrarApp(); } catch (err) { mostrarLogin(); }
})();
</script>
</body>
</html>
"""


# ---------- Servidor HTTP ----------
class Manejador(BaseHTTPRequestHandler):
    server_version = "ResguardaLab"

    def log_message(self, *args):
        pass

    def _token(self):
        for parte in self.headers.get("Cookie", "").split(";"):
            nombre, _, valor = parte.strip().partition("=")
            if nombre == "rl_sesion" and sesiones.get(huella_token(valor), 0) > time.time():
                return valor
        return None

    def _enviar(self, codigo, tipo, cuerpo, extra=()):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        for nombre, valor in extra:
            self.send_header(nombre, valor)
        self.end_headers()
        self.wfile.write(cuerpo)

    def _json(self, codigo, datos, extra=()):
        cuerpo = json.dumps(datos, ensure_ascii=False).encode("utf-8")
        self._enviar(codigo, "application/json; charset=utf-8", cuerpo, extra)

    def _leer_json(self):
        if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
            raise PeticionInvalida("La petición debe ser JSON.")
        try:
            largo = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise PeticionInvalida("Petición no válida.")
        if largo > 10000:
            raise PeticionInvalida("Petición demasiado grande.")
        try:
            datos = json.loads(self.rfile.read(largo) or b"{}")
        except ValueError:
            raise PeticionInvalida("JSON no válido.")
        if not isinstance(datos, dict):
            raise PeticionInvalida("JSON no válido.")
        return datos

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        ruta = url.path
        if ruta == "/":
            return self._enviar(200, "text/html; charset=utf-8", PAGINA.encode("utf-8"))
        if self._token() is None:
            return self._json(401, {"error": "no autorizado"})
        if ruta == "/stream.mjpg":
            return self._stream()
        if ruta.startswith("/evidencia/"):
            nombre = os.path.basename(ruta[len("/evidencia/"):])
            if not re.fullmatch(r"[0-9A-Za-z_\-]+\.jpg", nombre) or not os.path.exists(os.path.join(EVIDENCIA, nombre)):
                return self._json(404, {"error": "no existe"})
            with open(os.path.join(EVIDENCIA, nombre), "rb") as f:
                return self._enviar(200, "image/jpeg", f.read())
        consulta = urllib.parse.parse_qs(url.query)

        def param(nombre, por_omision=""):
            return consulta.get(nombre, [por_omision])[0]

        try:
            if ruta == "/api/estado":
                return self._json(200, estado_completo())
            if ruta == "/api/registro":
                try:
                    limite = min(max(int(param("limite", "200")), 1), 1000)
                except ValueError:
                    raise PeticionInvalida("Límite no válido.")
                fecha = param("fecha").strip()
                if fecha and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fecha):
                    raise PeticionInvalida("La fecha debe ser AAAA-MM-DD.")
                filas = filtrar_registro(param("q"), fecha, limite)
                return self._json(200, {"filas": filas})
            if ruta == "/api/evidencia":
                try:
                    limite = min(max(int(param("limite", "30")), 1), 200)
                except ValueError:
                    raise PeticionInvalida("Límite no válido.")
                fecha = param("fecha").strip()
                if fecha and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fecha):
                    raise PeticionInvalida("La fecha debe ser AAAA-MM-DD.")
                return self._json(200, {"evidencias": leer_evidencia(param("q"), fecha, limite)})
            if ruta == "/api/herramientas":
                try:
                    limite = min(max(int(param("limite", "100")), 1), 500)
                except ValueError:
                    raise PeticionInvalida("Límite no válido.")
                fecha = param("fecha").strip()
                if fecha and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fecha):
                    raise PeticionInvalida("La fecha debe ser AAAA-MM-DD.")
                return self._json(200, {"movimientos": filtrar_movimientos(param("q"), fecha, limite)})
            if ruta == "/api/rendimiento":
                return self._json(200, datos_rendimiento())
            if ruta == "/api/usuarios":
                return self._json(200, {"usuarios": leer_usuarios()})
            if ruta == "/api/desconocidos":
                return self._json(200, {"llaveros": llaveros_desconocidos()})
            return self._json(404, {"error": "no existe"})
        except PeticionInvalida as e:
            return self._json(400, {"error": str(e)})

    def do_POST(self):
        ruta = urllib.parse.urlsplit(self.path).path
        try:
            if ruta == "/api/login":
                return self._login()
            if ruta == "/api/logout":
                token = self._token()
                if token:
                    sesiones.pop(huella_token(token), None)
                    guardar_sesiones()
                return self._json(200, {"ok": True}, [("Set-Cookie", "rl_sesion=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0")])
            if self._token() is None:
                return self._json(401, {"error": "no autorizado"})
            datos = self._leer_json()
            if ruta == "/api/comando":
                enviar_comando(str(datos.get("accion", "")), str(datos.get("valor", "")))
            elif ruta == "/api/usuarios/alta":
                alta(str(datos.get("uid", "")).strip(), str(datos.get("nombre", "")))
            elif ruta == "/api/usuarios/baja":
                baja(str(datos.get("uid", "")).strip())
            elif ruta == "/api/herramientas/nombre":
                renombrar_herramienta(str(datos.get("lugar", "")), str(datos.get("nombre", "")))
            elif ruta == "/api/lugares":
                marcar_lugar(str(datos.get("id", "")), str(datos.get("estado", "")))
            elif ruta == "/api/calibrar":
                return self._json(200, {"ok": True, "mensaje": calibrar_lugar(str(datos.get("lugar", "")), str(datos.get("tipo", "")))})
            else:
                return self._json(404, {"error": "no existe"})
            return self._json(200, {"ok": True})
        except PeticionInvalida as e:
            return self._json(400, {"error": str(e)})

    def _login(self):
        datos = self._leer_json()
        if not verificar_clave(str(datos.get("clave", ""))):
            time.sleep(1)   # frena intentos repetidos
            return self._json(401, {"error": "Contraseña incorrecta."})
        token = secrets.token_urlsafe(32)
        sesiones[huella_token(token)] = time.time() + SEGUNDOS_SESION
        guardar_sesiones()
        cookie = "rl_sesion=" + token + "; Path=/; HttpOnly; SameSite=Strict; Max-Age=%d" % SEGUNDOS_SESION
        return self._json(200, {"ok": True}, [("Set-Cookie", cookie)])

    def _stream(self):
        if not camara.activa:
            return self._json(503, {"error": "Cámara no disponible"})
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=FRAME")
        self.send_header("Cache-Control", "no-cache, private")
        self.send_header("Pragma", "no-cache")
        self.end_headers()
        try:
            while True:
                with camara.condicion:
                    camara.condicion.wait(timeout=5)
                    cuadro = camara.cuadro
                if cuadro is None:
                    continue
                self.wfile.write(b"--FRAME\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                 + str(len(cuadro)).encode() + b"\r\n\r\n" + cuadro + b"\r\n")
        except OSError:
            pass   # el navegador cerró la conexión


def main():
    if "--crear-clave" in sys.argv:
        crear_clave()
        return
    if "--calibrar-vacio" in sys.argv:
        calibrar_vacio(int(sys.argv[sys.argv.index("--calibrar-vacio") + 1]))
        return
    if "--calibrar" in sys.argv:
        calibrar()
        return
    if not os.path.exists(CLAVE):
        print("Falta la contraseña. Corran primero: python3 panel.py --crear-clave")
        sys.exit(1)
    cargar_sesiones()
    sembrar_ultima_despues()
    camara.iniciar()
    if camara.activa and np is None:
        print("Sin numpy: no se guardará evidencia de cambios (python3-numpy).")
    threading.Thread(target=vigilar_sesiones, daemon=True).start()
    threading.Thread(target=vigilar_rendimiento, daemon=True).start()
    servidor = ThreadingHTTPServer(("", PUERTO), Manejador)
    print("Panel en http://resguardalab.local:%d  (Ctrl+C para salir)" % PUERTO)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if camara.cam is not None:
            camara.cam.stop_recording()


if __name__ == "__main__":
    main()
