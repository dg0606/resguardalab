#!/usr/bin/env python3
# entrenar_zonas.py - Agrega a fondos.npz los lugares 1, 2 y 3 con zona ancha y tres estados:
# vacío (casi sin cambio contra la pared vacía), herramienta (cambia mucho) y PIEZA AJENA (cambia, pero poco: lápiz, cable, audífonos).
# Etiquetas: el estado que el propio panel guardó al cerrar cada sesión (diario) -> ~/etq_pi.json {foto: {"1": "presente", ...}}.
# El lugar 4 no se toca (la llave y un plumón miden casi lo mismo y no se separan por tamaño).
import json, sys, numpy as np, cv2
HOGAR = "/home/equipo6_n5"
ZONAS = {1: (0.15, 0.10, 0.40, 0.80), 2: (0.37, 0.10, 0.60, 0.80), 3: (0.58, 0.12, 0.82, 0.80)}
T = 0.35
MALAS = ["2026-11-22_20-31-16", "2026-11-22_20-33-44", "2026-11-22_20-35-25"]   # piezas equivocadas reales (se usan solo para comprobar)
def gris(f):
    return cv2.cvtColor(cv2.resize(cv2.imread(f), (320, 180), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
def norm(g, c):
    a = cv2.GaussianBlur(g[int(c[1]*180):int(c[3]*180), int(c[0]*320):int(c[2]*320)], (5, 5), 0).astype(np.float32)
    return (a - a.mean()) / (a.std() + 1e-6)
lab = json.load(open(HOGAR + "/etq_pi.json"))
G = {f: gris(HOGAR + "/" + f) for f in lab}
for m in MALAS:
    import glob
    for f in glob.glob(HOGAR + "/evidencia/%s*despues.jpg" % m):
        G.setdefault("evidencia/" + f.split("/")[-1], gris(f))
sin = lambda f: not any(m in f for m in MALAS)
sal = dict(np.load(HOGAR + "/fondos.npz"))
for L, c in ZONAS.items():
    aus = [f for f in lab if lab[f][str(L)] == "ausente" and sin(f)]
    pre = [f for f in lab if lab[f][str(L)] == "presente" and sin(f)]
    ref = np.median(np.stack([norm(G[f], c) for f in aus]), axis=0)
    fr = lambda f: float((np.abs(norm(G[f], c) - ref) > T).mean())
    a = np.array([fr(f) for f in aus]); p = np.array([fr(f) for f in pre])
    bajo = float(np.percentile(a, 97)) * 1.6 + 0.01
    bajo = max(bajo, 0.04)                               # piso: el ruido de la cámara en vivo no debe parecer una pieza
    # arriba de esto ya hay "algo"
    alto = float(np.percentile(p, 1)) * 0.9              # abajo de esto no es la herramienta
    sal["f%d" % L] = ref.astype(np.float32)
    sal["p%d" % L] = np.array([T, bajo, alto, 1.0], dtype=np.float32)
    malas = [fr(f) for f in G if any(m in f for m in MALAS) and ("20-31-16" in f and L == 1 or "20-33-44" in f and L == 2 or "20-35-25" in f and L == 3)]
    est = lambda x: "vacío" if x < bajo else ("PIEZA" if x < alto else "herramienta")
    ok_a = sum(est(x) == "vacío" for x in a); ok_p = sum(est(x) == "herramienta" for x in p)
    print("Lugar %d: vacío < %.3f, herramienta >= %.3f | vacías bien %d/%d, puestas bien %d/%d | pieza ajena real: %s -> %s" %
          (L, bajo, alto, ok_a, len(a), ok_p, len(p), [round(x, 3) for x in malas], [est(x) for x in malas]))
if "--guardar" in sys.argv:
    np.savez(HOGAR + "/fondos.npz", **sal); print("fondos.npz actualizado")
