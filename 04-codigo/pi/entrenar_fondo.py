#!/usr/bin/env python3
# entrenar_fondo.py - Crea fondos.npz: la "pared vacía" de los lugares 1 y 4 y sus umbrales, a partir de las fotos
# del historial (/home/equipo6_n5/evidencia). Las etiquetas (qué fotos tienen el lugar vacío y cuáles no sirven)
# se revisaron a mano el 22 de nov de 2026 mirando hojas de recortes de cada lugar.
#
# Método: se toma una zona ancha alrededor del lugar (la herramienta se mueve y se ladea), se normaliza (media 0,
# desviación 1, para que no importe la luz) y se compara contra la mediana de las fotos vacías: la fracción de
# pixeles que cambian más de T desviaciones dice cuánto objeto hay. No depende de la pose de la herramienta.
#   python3 entrenar_fondo.py        escribe /home/equipo6_n5/fondos.npz y muestra los umbrales
import glob, os, sys
import numpy as np, cv2

HOGAR = "/home/equipo6_n5"
ZONAS = {1: (0.17, 0.10, 0.39, 0.52), 4: (0.78, 0.10, 0.99, 0.52)}   # x0, y0, x1, y1 (fracciones de la imagen de 320x180)
T = {1: 0.4, 4: 0.3}
INVALIDAS = ['2026-11-22_12-03-01_antes.jpg', '2026-11-22_12-03-01_despues.jpg', '2026-11-22_12-03-18_despues.jpg', '2026-11-22_00-26-10_antes.jpg', '2026-11-22_11-19-11_antes.jpg', '2026-11-22_11-24-33_antes.jpg', '2026-11-22_11-25-28_antes.jpg', '2026-11-22_11-25-46_antes.jpg', '2026-11-22_11-42-44_antes.jpg', '2026-11-22_11-43-12_antes.jpg', '2026-11-22_11-45-22_antes.jpg', '2026-11-22_11-45-57_antes.jpg', '2026-11-22_11-47-42_antes.jpg', '2026-11-22_11-48-06_antes.jpg', '2026-11-22_11-48-30_antes.jpg', '2026-11-22_11-49-56_antes.jpg', '2026-11-22_11-50-26_antes.jpg', '2026-11-22_12-03-18_antes.jpg', '2026-11-22_12-07-48_antes.jpg', '2026-11-22_12-09-24_antes.jpg', '2026-11-22_12-14-00_antes.jpg', '2026-11-22_12-14-46_antes.jpg', '2026-11-22_12-21-06_antes.jpg', '2026-11-22_12-21-39_antes.jpg', '2026-11-22_18-13-59_antes.jpg', '2026-11-22_18-15-03_antes.jpg']
VACIAS = {1: ['2026-11-22_12-37-16_despues.jpg', '2026-11-22_12-38-35_antes.jpg', '2026-11-22_18-02-51_despues.jpg', '2026-11-22_18-03-08_antes.jpg', '2026-11-22_18-05-11_despues.jpg', '2026-11-22_18-05-22_antes.jpg', '2026-11-22_18-07-22_despues.jpg', '2026-11-22_18-07-31_antes.jpg', '2026-11-22_18-10-45_antes.jpg', '2026-11-22_18-10-45_despues.jpg', '2026-11-22_18-11-00_antes.jpg', '2026-11-22_18-12-35_despues.jpg', '2026-11-22_18-14-11_despues.jpg', '2026-11-22_18-22-06_antes.jpg', '2026-11-22_18-22-06_despues.jpg', '2026-11-22_18-23-14_antes.jpg', '2026-11-22_18-23-14_despues.jpg', '2026-11-22_18-23-26_antes.jpg'],
          4: ['2026-11-20_23-09-03_despues.jpg', '2026-11-22_11-25-46_despues.jpg', '2026-11-22_11-26-02_antes.jpg', '2026-11-22_12-44-39_despues.jpg', '2026-11-22_12-45-05_antes.jpg', '2026-11-22_18-04-49_antes.jpg', '2026-11-22_18-04-49_despues.jpg', '2026-11-22_18-05-00_antes.jpg', '2026-11-22_18-07-11_antes.jpg', '2026-11-22_18-07-11_despues.jpg', '2026-11-22_18-07-22_antes.jpg', '2026-11-22_18-12-05_antes.jpg', '2026-11-22_18-12-05_despues.jpg', '2026-11-22_18-12-19_antes.jpg', '2026-11-22_18-15-44_despues.jpg', '2026-11-22_18-21-00_antes.jpg', '2026-11-22_18-21-00_despues.jpg', '2026-11-22_18-21-31_antes.jpg']}

def normalizar(gris, caja):
    c = gris[int(caja[1] * 180):int(caja[3] * 180), int(caja[0] * 320):int(caja[2] * 320)]
    c = cv2.GaussianBlur(c, (5, 5), 0).astype(np.float32)
    return (c - c.mean()) / (c.std() + 1e-6)

def cargar(nombre):
    im = cv2.imread(HOGAR + "/evidencia/" + nombre)
    if im is None:
        return None
    return cv2.cvtColor(cv2.resize(im, (320, 180), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)

def main():
    nombres = sorted(os.path.basename(f) for f in glob.glob(HOGAR + "/evidencia/2026-*_antes.jpg") + glob.glob(HOGAR + "/evidencia/2026-*_despues.jpg"))
    nombres = [n.replace("_1054869227123", "").replace("_246231849528", "") for n in nombres]
    todos = {}
    for f in glob.glob(HOGAR + "/evidencia/2026-*_antes.jpg") + glob.glob(HOGAR + "/evidencia/2026-*_despues.jpg"):
        b = os.path.basename(f)
        todos[b.replace("_1054869227123", "").replace("_246231849528", "")] = b
    salida = {}
    for L, caja in ZONAS.items():
        vac, pres = [], []
        for corto, real in todos.items():
            if corto in INVALIDAS:
                continue
            g = cargar(real)
            if g is None:
                continue
            z = normalizar(g, caja)
            (vac if corto in VACIAS[L] else pres).append(z)
        if len(vac) < 5 or len(pres) < 20:
            sys.exit("Lugar %d: faltan fotos (vacías %d, con herramienta %d)" % (L, len(vac), len(pres)))
        ref = np.median(np.stack(vac), axis=0)
        fr = lambda z: float((np.abs(z - ref) > T[L]).mean())
        a = [fr(z) for z in vac]
        p = [fr(z) for z in pres]
        umbral = float(np.sqrt(max(a) * min(p)))          # punto medio geométrico entre el peor vacío y la peor herramienta puesta
        salida["f%d" % L] = ref.astype(np.float32)
        # parametros: T, umbral de presencia, tamaño mínimo y máximo esperado de la herramienta correcta
        salida["p%d" % L] = np.array([T[L], umbral, min(p) * 0.6, max(p) * 1.5], dtype=np.float32)
        print("Lugar %d: %d vacías (máx %.3f), %d con herramienta (mín %.3f, máx %.3f) -> umbral %.3f, tamaño aceptado %.3f a %.3f" %
              (L, len(vac), max(a), len(pres), min(p), max(p), umbral, min(p) * 0.6, max(p) * 1.5))
    np.savez(HOGAR + "/fondos.npz", **salida)
    os.sync()
    print("Guardado", HOGAR + "/fondos.npz")

if __name__ == "__main__":
    main()
