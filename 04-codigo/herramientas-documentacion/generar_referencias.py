import os, math
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle, Polygon, Circle
from PIL import Image

PROY = "/Volumes/luis_externo/proyectos_uni/compint/PIA"
SAL = PROY + "/03-material-equipo/laminas"
FOTO = PROY + "/06-fotos/encuadre-2026-11-20.jpg"
os.makedirs(SAL, exist_ok=True)
VERDE, ROJO, GRIS, AZUL, AMAR = "#cfeccf", "#f4c9c4", "#eeeeee", "#d3e3f5", "#f8ecb8"
NOGAL, CREMA, PAPEL = "#5a3a22", "#f3e7cf", "#fbf6ea"


def lienzo(titulo, sub=None):
    fig = plt.figure(figsize=(16, 9), dpi=120)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 160); ax.set_ylim(0, 90); ax.axis("off")
    ax.text(5, 84, titulo, fontsize=30, fontweight="bold", va="center")
    if sub:
        ax.text(5, 77.5, sub, fontsize=16, va="center", color="#333333")
    return fig, ax


def caja(ax, x, y, w, h, txt, fc=GRIS, fs=15, bold=False, ec="black", ls="-"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.4,rounding_size=1.2", fc=fc, ec=ec, lw=1.6, ls=ls))
    ax.text(x + w / 2, y + h / 2, txt, ha="center", va="center", fontsize=fs, fontweight="bold" if bold else "normal", linespacing=1.3)


def flecha(ax, x0, y0, x1, y1, txt=None, fs=13, dx=0, dy=1.5):
    ax.annotate("", xy=(x1, y1), xytext=(x0, y0), arrowprops=dict(arrowstyle="-|>", lw=2, color="black"))
    if txt:
        ax.text((x0 + x1) / 2 + dx, (y0 + y1) / 2 + dy, txt, ha="center", fontsize=fs)


def guardar(fig, nombre):
    ruta = os.path.join(SAL, nombre)
    fig.savefig(ruta, facecolor="white")
    plt.close(fig)
    return ruta


def pie(ax, txt):
    ax.text(5, 3, txt, fontsize=12, color="#444444", va="center")


# ---------------- VICTOR ----------------
def victor1():
    fig, ax = lienzo("Cómo se lee el llavero y por qué abre", "Cada llavero tiene un código único (UID). Solo entra quien está en la lista.")
    xs = [5, 44, 83, 122]
    textos = ["Llavero RFID\n\ncódigo único (UID)", "Lector RC522\n\ndetrás de la ranura\n(lee por radio)", "Raspberry Pi\n\npor SPI busca el UID\nen usuarios.csv", "¿Está registrado?"]
    for x, t in zip(xs, textos):
        caja(ax, x, 48, 32, 20, t, AZUL if x < 122 else AMAR, bold=(x == 122))
    for a, b in zip(xs[:-1], xs[1:]):
        flecha(ax, a + 33.5, 58, b - 1.5, 58)
    caja(ax, 28, 10, 62, 26, "SÍ: se abre la sesión\n\nLED verde, un pitido corto,\nluz interior, cerradura libre\nhasta 4 segundos", VERDE, 15)
    caja(ax, 98, 10, 58, 26, "NO: se rechaza\n\nLED rojo, 3 pitidos,\ncerradura cerrada,\nqueda en el registro", ROJO, 15)
    flecha(ax, 134, 47, 80, 37.5, "sí", dx=-2, dy=1)
    flecha(ax, 138, 47, 134, 37.5, "no", dx=3)
    pie(ax, "Frecuencia del lector: 13.56 MHz. El llavero no necesita pila ni tocarse.")
    return guardar(fig, "Victor_v1_pruebas.png")


def victor2():
    fig, ax = lienzo("Raspberry Pi y lector RFID en la puerta", "Vista de la puerta por dentro (medidas reales, en cm). El lector va del otro lado de la ranura.")
    sx, sy, esc = 8, 4, 1.45   # origen del dibujo y escala
    def R(x0, x1, z0, z1, txt, fc, fs=10, bold=False):
        ax.add_patch(Rectangle((sx + x0 * esc, sy + z0 * esc), (x1 - x0) * esc, (z1 - z0) * esc, fc=fc, ec="black", lw=1.4))
        ax.text(sx + (x0 + x1) / 2 * esc, sy + (z0 + z1) / 2 * esc, txt, ha="center", va="center", fontsize=fs, fontweight="bold" if bold else "normal")
    R(0, 36.6, 0, 46.6, "", "#f6efe0")
    R(8.8, 15.3, 20.9, 30.4, "Raspberry\nPi", "#bcd3ee", 12, True)
    R(12.9, 17.4, 4.8, 19.3, "placa", "#d8ecd8", 10)
    R(19.4, 26.9, 15, 20.5, "relevadores", GRIS, 10)
    R(11.5, 26, 36, 38, "tira de LEDs", "#ffffff", 10)
    R(16.7, 19.9, 28.2, 31.4, "", "#444444")
    ax.text(sx + 21 * esc, sy + 29.8 * esc, "cámara", ha="left", va="center", fontsize=10)
    R(31.1, 36.5, 18.3, 22.4, "cerradura", GRIS, 9)
    R(32.3, 35.3, 43.6, 44.6, "", "#ffffff")
    ax.text(sx + 33.8 * esc, sy + 41.8 * esc, "sensor", ha="center", fontsize=9)
    ax.add_patch(Rectangle((sx + 13 * esc, sy + 31.3 * esc), 6 * esc, 4 * esc, fill=False, ec="black", lw=1.4, ls="--"))
    ax.text(sx + 21 * esc, sy + 33.5 * esc, "lector (del otro lado\nde la puerta)", ha="left", va="center", fontsize=10)
    ax.text(sx + 18 * esc, sy - 2.2, "36.6 cm de ancho", ha="center", fontsize=10)
    ax.text(5 + 62, 61, "Lector RC522 → pines de la Pi", fontsize=18, fontweight="bold")
    filas = [("3.3 V", "pin 1"), ("MOSI", "pin 19"), ("GND", "pin 20"), ("MISO", "pin 21"), ("RST", "pin 22"), ("SCK", "pin 23"), ("SDA", "pin 24")]
    for i, (a, b) in enumerate(filas):
        yy = 54 - i * 5.6
        caja(ax, 68, yy - 2, 24, 4.6, a, "white", 13)
        caja(ax, 96, yy - 2, 24, 4.6, b, "white", 13)
    ax.text(68, 8, "La Pi está girada: pin 1 abajo. El lector\nse conecta por SPI y funciona a 3.3 V.", fontsize=13, va="center")
    caja(ax, 126, 30, 30, 24, "Lo importante\n\nLa Pi lee el llavero,\ndecide y manda\nórdenes a todo\nlo demás", AZUL, 13)
    return guardar(fig, "Victor_v2_montaje.png")


def victor3():
    fig, ax = lienzo("Llavero desconocido: qué pasa y cómo se recupera", "El sistema niega el acceso y deja constancia. No hay que reiniciar nada.")
    caja(ax, 5, 48, 30, 18, "Llavero que\nNO está en la lista", GRIS, 15)
    caja(ax, 46, 48, 30, 18, "Raspberry Pi\nno lo encuentra\nen usuarios.csv", AZUL, 15)
    caja(ax, 87, 48, 68, 18, "Respuesta del gabinete", AMAR, 15, True)
    flecha(ax, 36.5, 57, 44.5, 57); flecha(ax, 77.5, 57, 85.5, 57)
    for i, t in enumerate(["LED rojo encendido", "El buzzer suena 3 veces", "La cerradura NO se abre", "Se anota como \"rechazado\" en el registro"]):
        caja(ax, 89 + (i % 2) * 33, 48 - 12 - (i // 2) * 11, 31, 9, t, ROJO, 12)
    caja(ax, 5, 12, 74, 20, "Cómo se recupera\n\nNo hay nada que reiniciar: queda listo para el siguiente llavero.\nSi esa persona debe tener acceso: panel web → Llaveros → dar de alta.", VERDE, 14)
    pie(ax, "Esta prueba se grabó en la caja; en el panel aparece con la etiqueta \"rechazado\".")
    return guardar(fig, "Victor_v3_errores.png")


# ---------------- JOSE LUIS ----------------
def jose1():
    fig, ax = lienzo("Una sola sesión a la vez", "Mientras alguien tiene la caja abierta, el sistema no acepta otro llavero.")
    ax.plot([8, 152], [48, 48], color="black", lw=2)
    eventos = [(14, "Llavero A\n(registrado)", AZUL), (46, "Sesión abierta\nLED verde, luz,\ncerradura libre", VERDE), (80, "Llavero B\n(registrado)", AZUL), (112, "Rechazado:\nsesión ocupada", ROJO), (144, "Puerta cerrada\nla sesión termina", VERDE)]
    for x, t, c in eventos:
        ax.add_patch(Circle((x, 48), 1.6, fc="black"))
        caja(ax, x - 13, 52, 26, 17, t, c, 13)
    ax.text(80, 40, "tiempo →", fontsize=14, ha="center")
    caja(ax, 5, 8, 72, 22, "Por qué importa\n\nSolo una persona tiene la caja a la vez, así siempre\nse sabe quién tiene las herramientas.", GRIS, 14)
    caja(ax, 84, 8, 70, 22, "Qué queda en el registro\n\nacceso, rechazado (sesión ocupada) y cierre,\ncon fecha, hora y nombre.", AMAR, 14)
    return guardar(fig, "JoseLuis_v1_pruebas.png")


def jose2():
    fig, ax = lienzo("Relevadores y alimentación", "La Pi trabaja con señales pequeñas; los relevadores mueven lo que necesita más voltaje.")
    caja(ax, 5, 40, 28, 24, "Raspberry Pi\n(fuente propia,\nmicro USB)", AZUL, 14, True)
    caja(ax, 58, 52, 36, 14, "Relevador 1\n(GPIO 23)", GRIS, 14)
    caja(ax, 58, 30, 36, 14, "Relevador 2\n(GPIO 24)", GRIS, 14)
    caja(ax, 112, 52, 43, 14, "Cerradura 12 V\n(diodo 1N4007 en paralelo)", AMAR, 13)
    caja(ax, 112, 30, 43, 14, "Tira de LEDs\n(luz interior)", AMAR, 13)
    flecha(ax, 33.5, 58, 56.5, 58, "orden", dy=1.2); flecha(ax, 33.5, 48, 56.5, 38, "orden", dx=-1)
    flecha(ax, 95.5, 59, 110.5, 59); flecha(ax, 95.5, 37, 110.5, 37)
    caja(ax, 112, 70, 43, 8, "Eliminador de 12 V", ROJO, 13)
    flecha(ax, 133, 69, 133, 67.5)
    caja(ax, 58, 8, 36, 14, "Placa perforada\nLEDs verde y rojo,\nbuzzer (transistor 2N2222A)", GRIS, 12)
    caja(ax, 112, 8, 43, 14, "Cargador de 5 V 3 A\n(cable cortado)", ROJO, 13)
    flecha(ax, 110.5, 15, 95.5, 15, "5 V")
    caja(ax, 5, 8, 44, 24, "Resumen\n\nRelevador = interruptor que la\nPi controla.\nSe usan 2 de 4: cerradura y luz.\nSe activan en bajo.", "#ffffff", 12)
    return guardar(fig, "JoseLuis_v2_montaje.png")


def jose3():
    fig, ax = lienzo("Falla de la fuente de 5 V y cómo se detecta", "Problema real: el eliminador de 5 V se caía cuando el buzzer o una bobina pedían corriente.")
    ax.set_facecolor("white")
    ax2 = fig.add_axes([0.06, 0.12, 0.38, 0.55])
    ax2.bar(["Eliminador\nviejo\n(con carga)", "Cargador\n5 V 3 A"], [1.2, 5.0], color=["#e8a49c", "#a9d8a9"], edgecolor="black")
    ax2.axhspan(4.8, 5.3, color="#a9d8a9", alpha=0.35)
    ax2.text(-0.4, 5.5, "rango bueno 4.8 a 5.3 V", fontsize=11, ha="left")
    ax2.set_ylim(0, 6.2); ax2.set_ylabel("Voltios (V)", fontsize=13); ax2.tick_params(labelsize=12)
    for i, v in enumerate(["≈ 1.2 V", "≈ 5 V"]):
        ax2.text(i, [1.2, 5.0][i] / 2, v, ha="center", fontsize=15, fontweight="bold")
    caja(ax, 72, 40, 83, 28, "Cómo se mide con el multímetro\n\n1. Perilla en voltaje DC, rango 20\n2. Cables: rojo en VΩ, negro en COM\n3. Medir en el riel de 5 V de la placa\n4. 5 V debe leer entre 4.8 y 5.3", AMAR, 14)
    caja(ax, 72, 8, 83, 26, "Cómo se recuperó\n\nSe cambió por un cargador de celular de 5 V 3 A.\nLos relevadores arrancan apagados para que la\ncerradura nunca se abra sola.", VERDE, 14)
    return guardar(fig, "JoseLuis_v3_errores.png")


# ---------------- ANGEL ----------------
def angel1():
    fig, ax = lienzo("Sensor de puerta y registro de accesos", "El sensor magnético sabe si la puerta está cerrada. Con eso termina la sesión.")
    caja(ax, 5, 52, 30, 16, "Imán\n(en el techo de la caja)", GRIS, 14)
    caja(ax, 52, 52, 34, 16, "Sensor de puerta\n(arriba en la puerta)", AZUL, 14)
    caja(ax, 104, 52, 50, 16, "Raspberry Pi\nsabe si está abierta o cerrada", AMAR, 14)
    flecha(ax, 36.5, 60, 50.5, 60, "se juntan\n= cerrada", dy=1.5); flecha(ax, 87.5, 60, 102.5, 60)
    ax.text(5, 46, "Ejemplo de registro (base de datos SQLite)", fontsize=17, fontweight="bold")
    cols = ["fecha", "hora", "nombre", "evento"]
    filas = [["21 nov 2026", "14:05:10", "Luis Delgado", "acceso"], ["21 nov 2026", "14:05:48", "Luis Delgado", "cierre"], ["21 nov 2026", "14:09:02", "desconocido", "rechazado"], ["21 nov 2026", "14:15:30", "sin llavero", "alarma + foto"]]
    anchos = [28, 26, 36, 40]
    x = 5
    for c, w in zip(cols, anchos):
        caja(ax, x, 35, w - 1.5, 5, c, "#dddddd", 13, True); x += w
    for j, f in enumerate(filas):
        x = 5
        for t, w in zip(f, anchos):
            caja(ax, x, 28 - j * 6.6, w - 1.5, 5, t, "white", 13); x += w
    ax.text(5, 5, "Datos de ejemplo. Se guardan en la base de datos SQLite, con foto cuando hay alarma.", fontsize=13)
    return guardar(fig, "Angel_v1_pruebas.png")


def angel2():
    fig, ax = lienzo("Cámara de 120° y luz interior", "La cámara va en la puerta, a unos 16 cm de la pared de las herramientas, y ve los 4 lugares.")
    # vista desde arriba
    ox, oy, esc = 42, 10, 1.55
    ax.text(5, 70, "Vista desde arriba", fontsize=16, fontweight="bold")
    ax.add_patch(Rectangle((ox - 16.4 * esc, oy), 36.6 * esc, 3, fc="#c9a36b", ec="black"))
    ax.text(ox, oy - 3, "puerta (cámara en el centro)", ha="center", fontsize=12)
    ax.add_patch(Rectangle((ox - 16.4 * esc, oy + 16 * esc), 36.6 * esc, 3, fc="#c9a36b", ec="black"))
    ax.text(ox, oy + 16 * esc + 6, "pared del fondo con las herramientas", ha="center", fontsize=12)
    ancho = 16 * math.tan(math.radians(50))
    ax.add_patch(Polygon([(ox, oy + 3), (ox - ancho * esc, oy + 16 * esc), (ox + ancho * esc, oy + 16 * esc)], fc="#d3e3f5", ec="black", alpha=0.7))
    ax.add_patch(Rectangle((ox - 16.4 * esc, oy + 16 * esc - 2), 32.8 * esc, 2, fc="#a9d8a9", ec="black"))
    ax.text(ox, oy + 16 * esc - 7, f"la cámara abarca ≈ {2 * ancho:.0f} cm\nlos 4 lugares miden 32.8 cm", ha="center", fontsize=12)
    ax.text(ox, oy + 12, "ángulo horizontal ≈ 100°", ha="center", fontsize=12)
    # foto real
    im = Image.open(FOTO)
    axf = fig.add_axes([0.52, 0.30, 0.45, 0.38])
    axf.imshow(im); axf.axis("off")
    ax.text(130, 62, "Lo que ve la cámara (foto real)", fontsize=14, ha="center")
    caja(ax, 85, 6, 70, 16, "Tira de 4 LEDs blancos\nSin luz la imagen sale casi negra.\nSe enciende al abrir la sesión.", AMAR, 13)
    return guardar(fig, "Angel_v2_montaje.png")


def angel3():
    fig, ax = lienzo("Cámara desconectada o imagen negra", "El control de acceso no se detiene: llavero, cerradura y registro son otro programa.")
    pasos = [("¿El video del panel\nse ve negro?", AMAR), ("¿La luz interior\nestá encendida?", GRIS), ("¿El cable plano de 15 pines\nestá bien metido?\n(contactos plateados\nhacia el HDMI)", GRIS), ("¿La Pi detecta la cámara?\nrpicam-hello --list-cameras\ndebe mostrar imx708", GRIS), ("Reiniciar el panel\ny volver a entrar", VERDE)]
    for i, (t, c) in enumerate(pasos):
        x = 4 + i * 31
        caja(ax, x, 40, 28, 24, t, c, 12.5)
        if i:
            flecha(ax, x - 3.2, 52, x - 0.6, 52)
    caja(ax, 5, 8, 72, 22, "Qué sigue funcionando\n\nLlavero, cerradura, sensor de puerta,\nLEDs, buzzer y registro de accesos.", VERDE, 14)
    caja(ax, 84, 8, 70, 22, "Qué se pierde mientras falla\n\nEl video en vivo y la detección de\nherramientas.", ROJO, 14)
    return guardar(fig, "Angel_v3_errores.png")


# ---------------- ESTEBAN ----------------
def esteban1():
    """Capturas del panel real (maqueta local con datos de ejemplo) en tres recortes."""
    im = Image.open(SAL + "/panel_maqueta_completa.png").convert("RGB")
    cortes = [("Esteban_v1a_inicio_herramientas.png", 0, 1140), ("Esteban_v1b_movimientos_accesos.png", 1150, 2045), ("Esteban_v1c_evidencia_llaveros.png", 2050, 2985)]
    rutas = []
    for nombre, y0, y1 in cortes:
        r = os.path.join(SAL, nombre)
        im.crop((0, y0, im.width, y1)).save(r)
        rutas.append(r)
    return rutas


def esteban2():
    fig, ax = lienzo("Cómo está hecho el software", "Dos programas independientes que arrancan solos con la Raspberry Pi y se hablan por archivos.")
    caja(ax, 4, 22, 46, 44, "resguardalab.service\n\nllavero y lector\ncerradura y relevadores\nLEDs, buzzer, luz\nsensor de puerta\nregistro", AZUL, 14, True)
    caja(ax, 62, 22, 36, 44, "Archivos y base de datos\n\nestado.json\ncomandos.txt\nlugares.json\nresguardalab.db (SQLite)", AMAR, 13, True)
    caja(ax, 110, 22, 46, 44, "panel.service\n\ncámara y OpenCV\npágina web (puerto 8000)\nevidencia y herramientas\ncontraseña", VERDE, 14, True)
    flecha(ax, 51.5, 50, 60.5, 50, "estado"); flecha(ax, 60.5, 36, 51.5, 36, "órdenes")
    flecha(ax, 99.5, 50, 108.5, 50); flecha(ax, 108.5, 36, 99.5, 36)
    caja(ax, 110, 5, 46, 10, "Navegador (compu o celular)", "white", 13)
    flecha(ax, 133, 15.5, 133, 20.5)
    ax.text(5, 12, "Si el panel falla, el llavero y la cerradura\nsiguen funcionando (programa aparte).", fontsize=14, va="center")
    return guardar(fig, "Esteban_v2_montaje.png")


def esteban2b():
    fig, ax = lienzo("Detección de herramientas con OpenCV", "Sin red neuronal: cada lugar se compara con dos fotos de referencia.")
    im = Image.open(FOTO)
    W, H = im.size
    axf = fig.add_axes([0.03, 0.32, 0.55, 0.40])
    axf.imshow(im); axf.axis("off")
    ROIS = {1: (0.21, 0.24, 0.35, 0.50), 2: (0.40, 0.10, 0.56, 0.50), 3: (0.62, 0.30, 0.76, 0.50), 4: (0.86, 0.28, 0.95, 0.54)}
    for k, (a, b, c, d) in ROIS.items():
        axf.add_patch(Rectangle((a * W, b * H), (c - a) * W, (d - b) * H, fill=False, ec="#d62828", lw=3))
        axf.text(a * W, b * H - 15, f"Lugar {k}", color="#d62828", fontsize=13, fontweight="bold")
    ax.text(5, 24, "Cuadros rojos: la zona de cada lugar que se compara.", fontsize=13)
    caja(ax, 95, 52, 58, 10, "1. Foto de referencia \"puesta\" (herramienta en su lugar)", GRIS, 12)
    caja(ax, 95, 38, 58, 10, "2. Foto de referencia \"vacío\" (lugar sin herramienta)", GRIS, 12)
    caja(ax, 95, 24, 58, 10, "3. Foto actual: ¿a cuál se parece más?", AMAR, 12, True)
    caja(ax, 95, 5, 28, 14, "Más parecida a\n\"puesta\" → presente", VERDE, 12)
    caja(ax, 125, 5, 30, 14, "Más parecida a\n\"vacío\" → ausente", ROJO, 12)
    ax.text(5, 13, "Se calibra desde el panel: botones Guardar puesta y Guardar vacío.\nEl estado solo cambia tras 3 lecturas seguidas iguales.", fontsize=13, va="center")
    return guardar(fig, "Esteban_v2b_opencv.png")


def esteban3():
    fig, ax = lienzo("Si falla el panel o no hay internet", "El control de acceso sigue protegido porque es otro programa.")
    caja(ax, 5, 52, 30, 16, "El panel no abre", ROJO, 15, True)
    caja(ax, 46, 52, 34, 16, "¿La caja sigue abriendo\ncon llavero?\nSí (otro programa)", AMAR, 13)
    caja(ax, 92, 52, 62, 16, "Reiniciar el panel\nsudo systemctl restart panel", GRIS, 13)
    flecha(ax, 36.5, 60, 44.5, 60); flecha(ax, 81.5, 60, 90.5, 60)
    caja(ax, 92, 28, 62, 16, "Volver a abrir la página\ny entrar con la contraseña", VERDE, 13)
    flecha(ax, 123, 51, 123, 45.5)
    caja(ax, 5, 6, 48, 30, "Sin internet\n\nTodo funciona igual (red local).\nSolo la hora del registro puede\nsalir desfasada: la Pi no tiene\nreloj propio.", GRIS, 12)
    caja(ax, 58, 6, 30, 30, "Luz apagada\n\nLa imagen queda negra:\nla detección no corre y\nse conserva el último\nestado guardado.", GRIS, 12)
    return guardar(fig, "Esteban_v3_errores.png")


def pdf(nombre, rutas):
    ims = [Image.open(r).convert("RGB") for r in rutas]
    ims[0].save(os.path.join(SAL, nombre), save_all=True, append_images=ims[1:], resolution=120)


if __name__ == "__main__":
    pdf("Referencias-Victor.pdf", [victor1(), victor2(), victor3()])
    pdf("Referencias-JoseLuis.pdf", [jose1(), jose2(), jose3()])
    pdf("Referencias-Angel.pdf", [angel1(), angel2(), angel3()])
    pdf("Referencias-Esteban.pdf", esteban1() + [esteban2(), esteban2b(), esteban3()])
    print("listo")
