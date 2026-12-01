#!/usr/bin/env python3
# medir.py - Plan de pruebas y programa de medición de ResguardaLab (Equipo 6, Cómputo Integrado).
# Se corre en la Raspberry Pi, junto a resguardalab.py y panel.py (usa resguardalab.db).
#
#   python3 medir.py plan               escribe el plan de pruebas (plan_pruebas.csv) ANTES de ejecutarlo
#   python3 medir.py ejecutar           guía al operador prueba por prueba, SIN Enter: detecta solo el cierre de la puerta
#                                       y compara con lo que registró el sistema. Enter fuerza el avance si no lo detecta
#                                       (--manual para esperar siempre el Enter)
#   python3 medir.py ejecutar --desde N continúa desde la prueba N (con --hasta M se detiene en la M; el bloque C llega a la 775)
#   python3 medir.py informe            calcula aciertos, falsas aceptaciones, falsos rechazos, error acumulado,
#                                       latencia, RAM, CPU y temperatura (informe_pruebas.txt y resultados_pruebas.csv)
#
# El plan es fijo (no depende del criterio del operador): 500 movimientos, 150 devoluciones (75 correctas y
# 75 equivocadas a propósito), 50 intentos de sesión doble y 20 aperturas sin llavero. Cada 100 pruebas se hace un conteo físico de
# herramientas y se compara con lo que dice el sistema (error acumulado).
import csv, json, os, select, sys, time
import rl_db

HOGAR = "/home/equipo6_n5"
PLAN = HOGAR + "/plan_pruebas.csv"
LUGARES = HOGAR + "/lugares.json"
ESPERA_MAX = 5           # segundos máximos que se espera a que el panel termine de procesar la sesión (suele tardar 0.2 a 0.4 s)
ESPERA_FOTO = 8          # segundos máximos que se espera la foto de una alerta de apertura sin llavero (suele tardar 1 a 2 s)
ESPERA_ENTER = 1.5       # segundos máximos de espera tras forzar el avance con Enter (el panel suele tardar 0.2 a 0.4 s)
SONDEO = 0.1             # cada cuántos segundos se revisa la base
NOMBRES = {1: "Desarmador chico", 2: "Desarmador grande", 3: "Pinzas", 4: "Llave 3/8"}
CAMPOS_PLAN = ["n", "bloque", "tipo", "lugar", "herramienta", "instruccion", "esperado"]

def nombres():
    return rl_db.nombres_herramientas(NOMBRES)

def construir_plan():
    nom = nombres()
    filas = []
    def agregar(bloque, tipo, lugar, instruccion, esperado):
        filas.append({"n": len(filas) + 1, "bloque": bloque, "tipo": tipo, "lugar": lugar,
                      "herramienta": nom.get(lugar, "") if lugar else "", "instruccion": instruccion, "esperado": esperado})
    # Bloque A: 500 movimientos (250 sacar y 250 devolver la misma herramienta)
    for c in range(250):
        L = c % 4 + 1
        agregar("A", "movimiento_sacar", L, "Pasa el llavero, abre, saca %s (lugar %d) y cierra la puerta." % (nom[L], L), "tomó lugar %d" % L)
        agregar("A", "movimiento_devolver", L, "Pasa el llavero, abre, devuelve %s a su lugar (lugar %d) y cierra." % (nom[L], L), "devolvió lugar %d" % L)
    # Bloque B: 75 ciclos con 75 devoluciones equivocadas y 75 correctas
    for c in range(75):
        L = c % 4 + 1
        pieza = "una herramienta parecida de otro lugar" if c % 2 == 0 else "un objeto desconocido (lápiz, cinta, llave de casa)"
        agregar("B", "sacar", L, "Pasa el llavero, abre, saca %s (lugar %d) y cierra." % (nom[L], L), "tomó lugar %d" % L)
        agregar("B", "devolucion_equivocada", L, "Pasa el llavero, abre, deja en el lugar %d %s y cierra." % (L, pieza), "alerta pieza equivocada lugar %d" % L)
        agregar("B", "devolucion_correcta", L, "Pasa el llavero, abre, quita la pieza equivocada, devuelve %s (lugar %d) y cierra." % (nom[L], L), "devolvió lugar %d" % L)
    # Bloque C: 50 intentos de sesión doble
    for c in range(50):
        agregar("C", "sesion_doble", None, "Pasa el llavero registrado y abre; con la puerta abierta acerca otro llavero (debe rechazarlo); cierra.", "rechazado, sesión ocupada")
    # Bloque D: 20 aperturas sin llavero (la puerta se abre sin sesión: se jala la puerta o se separa el imán del sensor)
    for c in range(20):
        metodo = "jala la puerta hasta que abra" if c % 2 == 0 else "separa el imán del sensor de la puerta"
        agregar("D", "apertura_sin_llavero", None, "Sin pasar el llavero y sin sesión, abre la puerta (%s), espera la alarma unos segundos y cierra." % metodo, "alerta apertura sin autorización con foto")
    return filas

def escribir_plan():
    filas = construir_plan()
    with open(PLAN, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS_PLAN)
        w.writeheader()
        w.writerows(filas)
    cuenta = {}
    for r in filas:
        cuenta[r["tipo"]] = cuenta.get(r["tipo"], 0) + 1
    print("Plan escrito en", PLAN, "con", len(filas), "pruebas:")
    for k, v in cuenta.items():
        print("  %-24s %d" % (k, v))
    return filas

def leer_plan():
    if not os.path.exists(PLAN):
        sys.exit("Falta el plan. Corre primero: python3 medir.py plan")
    with open(PLAN, newline="", encoding="utf-8") as f:
        filas = list(csv.DictReader(f))
    for r in filas:
        r["n"] = int(r["n"])
        r["lugar"] = int(r["lugar"]) if r["lugar"] else None
    return filas

# ---------- comparación contra lo que registró el sistema ----------
def evaluar(item, mov, alertas, accesos):
    # mov: filas nuevas de movimientos; alertas: filas nuevas de alertas; accesos: filas nuevas de accesos.
    # Devuelve (resultado, observado, detalle). resultado: ok, falla, falso_rechazo, falsa_aceptacion.
    tipo, L = item["tipo"], item["lugar"]
    if tipo == "apertura_sin_llavero":
        al = [a for a in alertas if a["tipo"] == "apertura sin autorización"]
        obs = "alerta apertura sin autorización" + (" con foto" if al and al[0].get("foto") else " sin foto") if al else "sin alerta"
        if not al:
            return "falla", obs, "la apertura sin llavero no generó alerta"
        return ("ok", obs, "") if al[0].get("foto") else ("falla", obs, "la alerta no guardó foto")
    obs = "; ".join(["%s lugar %s" % (m["evento"], m["lugar"]) for m in mov] +
                    [a["tipo"] for a in alertas] +
                    [a["evento"] for a in accesos if str(a["evento"]).startswith("rechaz")]) or "nada registrado"
    pieza = [a for a in alertas if a["tipo"] == "pieza equivocada"]
    del_lugar = lambda ev: [m for m in mov if int(m["lugar"]) == L and m["evento"] == ev]
    otros = [m for m in mov if int(m["lugar"]) != L]
    if tipo == "sesion_doble":
        rech = [a for a in accesos if "sesión ocupada" in str(a["evento"])]
        return ("ok", obs, "") if rech else ("falla", obs, "no se rechazó el segundo llavero")
    if tipo == "devolucion_equivocada":
        if any(("Lugar %d" % L) in (a["detalle"] or "") for a in pieza):
            return "ok", obs, ""
        return "falsa_aceptacion", obs, "el sistema no rechazó la pieza equivocada"
    esperado = "tomó" if tipo in ("movimiento_sacar", "sacar") else "devolvió"
    if tipo in ("movimiento_devolver", "devolucion_correcta") and pieza:
        return "falso_rechazo", obs, "devolución correcta marcada como alerta"
    if del_lugar(esperado) and not otros and not pieza:
        return "ok", obs, ""
    detalle = "no se anotó el movimiento esperado" if not del_lugar(esperado) else "hubo movimientos o alertas de más"
    return "falla", obs, detalle

def max_ids():
    r = {}
    for t in ("movimientos", "alertas", "accesos", "latencias"):
        x = rl_db.consultar("SELECT COALESCE(MAX(id),0) AS m FROM %s" % t)
        r[t] = x[0]["m"] if x else 0
    return r

def nuevos(antes, hasta=None):
    # Registros de esta prueba: ids mayores que "antes" y, si se da, menores o iguales que "hasta".
    # Con el rango exacto la siguiente prueba puede empezar sin esperar a que esta termine de procesarse.
    tope = hasta if hasta is not None else {k: 10 ** 12 for k in antes}
    return (rl_db.consultar("SELECT * FROM movimientos WHERE id > ? AND id <= ? ORDER BY id", (antes["movimientos"], tope["movimientos"])),
            rl_db.consultar("SELECT * FROM alertas WHERE id > ? AND id <= ? ORDER BY id", (antes["alertas"], tope["alertas"])),
            rl_db.consultar("SELECT * FROM accesos WHERE id > ? AND id <= ? ORDER BY id", (antes["accesos"], tope["accesos"])))

def esperar_procesamiento(antes, sin_sesion=False, maximo=None):
    # Sale en cuanto el panel termina, sin esperas fijas. "maximo" acorta la espera (se usa tras forzar con Enter).
    if sin_sesion:       # apertura sin llavero: no deja fila en latencias, se espera a que la alerta tenga su foto
        fin = time.time() + (maximo or ESPERA_FOTO)
        while time.time() < fin:
            a = rl_db.consultar("SELECT foto FROM alertas WHERE id > ? AND tipo = 'apertura sin autorización' ORDER BY id LIMIT 1", (antes["alertas"],))
            if a and a[0]["foto"]:
                return
            time.sleep(SONDEO)
        return
    # El panel deja una fila en latencias al terminar de procesar la sesión (movimientos, alertas y evidencia ya están guardados).
    fin = time.time() + (maximo or ESPERA_MAX)
    while time.time() < fin:
        n = rl_db.consultar("SELECT COUNT(*) AS c FROM latencias WHERE id > ?", (antes["latencias"],))
        if n and n[0]["c"] > 0:
            return
        time.sleep(SONDEO)

ESPERA_PRUEBA = 180      # segundos máximos que se espera a que el operador termine una prueba (si no, se avisa y se sigue esperando)

def tecla_pendiente(espera=SONDEO):
    # Lee una tecla (r, x o q + Enter) si el operador la escribió. Enter solo devuelve "" (forzar avance);
    # si no se escribió nada devuelve None. No bloquea.
    try:
        if select.select([sys.stdin], [], [], espera)[0]:
            return sys.stdin.readline().strip().lower()
    except (OSError, ValueError):
        time.sleep(espera)
    return None

def fin_detectado(item, antes):
    # True cuando el sistema ya registró que la prueba terminó, sin que el operador oprima nada.
    acc = rl_db.consultar("SELECT evento FROM accesos WHERE id > ? ORDER BY id", (antes["accesos"],))
    eventos = [str(a["evento"]) for a in acc]
    if item["tipo"] == "apertura_sin_llavero":
        alerta = rl_db.consultar("SELECT id FROM alertas WHERE id > ? AND tipo = 'apertura sin autorización'", (antes["alertas"],))
        return bool(alerta) and any("puerta cerrada tras alarma" in e for e in eventos)
    # una sesión termina con "cierre" (puerta cerrada) o "no abrió" (la cerradura no se abrió)
    return any(e == "cierre" or e.startswith("no abrió") for e in eventos)

def esperar_prueba(item, antes):
    # Espera sola a que termine la prueba. Devuelve "fin", "r" (repetir), "x" (anular) o "q" (salir).
    t0 = time.time()
    avisado = False
    while True:
        tecla = tecla_pendiente()
        if tecla in ("r", "x", "q"):
            return tecla
        if tecla == "":        # Enter solo: el operador da la prueba por terminada sin esperar la detección
            print("    (Enter: se da por terminada la prueba)")
            return "enter"
        if fin_detectado(item, antes):
            return "fin"
        if not avisado and time.time() - t0 > ESPERA_PRUEBA:
            print("    (siguen esperando la prueba; Enter = terminada, r = repetir, x = anular, q = salir)")
            avisado = True

def sistema_en_su_lugar():
    try:
        with open(LUGARES, encoding="utf-8") as f:
            d = json.load(f)
        return sum(1 for v in d.values() if v == "presente")
    except (OSError, ValueError):
        return None

def conteo_fisico(n):
    while True:
        t = input("\nCONTEO FÍSICO (después de la prueba %d): ¿cuántas herramientas hay en su lugar, de 0 a 4? " % n).strip()
        if t in ("0", "1", "2", "3", "4"):
            break
    sis = sistema_en_su_lugar()
    fisico = int(t)
    ok = "ok" if sis == fisico else "falla"
    rl_db.guardar_prueba(n, "conteo", None, "físico %d" % fisico, "sistema %s" % sis, ok, "error acumulado" if ok == "falla" else "")
    print("  Sistema: %s, físico: %d -> %s" % (sis, fisico, "coincide" if ok == "ok" else "NO coincide"))

def ejecutar(desde=None, manual=False, hasta=None):
    plan = leer_plan()
    ya = rl_db.consultar("SELECT COALESCE(MAX(n),0) AS m FROM pruebas WHERE tipo != 'conteo'")[0]["m"]
    inicio = desde or ya + 1
    print("Plan de %d pruebas. Empieza en la %d." % (len(plan), inicio))
    if manual:
        print("Modo manual: Enter = terminada | r = repetir | x = anular | q = salir\n")
    else:
        print("Modo automático: el programa detecta solo cuando cierras la puerta y pasa a la siguiente prueba.")
        print("Solo si lo necesitas: Enter = dar por terminada la prueba ya | r + Enter = repetir | x + Enter = anular | q + Enter = salir (se continúa después)\n")
    marca = max_ids()        # donde termina lo anterior: cada prueba empieza exactamente donde acabó la anterior
    for item in plan:
        if item["n"] < inicio:
            continue
        if hasta and item["n"] > hasta:
            print("Llegó al límite (prueba %d). Fin." % hasta)
            break
        while True:
            print("[%d/%d] bloque %s, %s" % (item["n"], len(plan), item["bloque"], item["tipo"]))
            print("   ", item["instruccion"])
            antes = marca
            if manual:
                r = input("   > ").strip().lower() or "fin"
            else:
                print("\a", end="", flush=True)
                r = esperar_prueba(item, antes)
            if r == "q":
                print("Salida. Continúa con: python3 medir.py ejecutar")
                return
            if r == "r":
                marca = antes = max_ids()
                continue
            if r == "x":
                rl_db.guardar_prueba(item["n"], item["tipo"], item["lugar"], item["esperado"], "", "anulada", "anulada por el operador")
                marca = max_ids()
                break
            esperar_procesamiento(antes, item["tipo"] == "apertura_sin_llavero", ESPERA_ENTER if r == "enter" else None)
            marca = max_ids()
            mov, alertas, accesos = nuevos(antes, marca)
            res, obs, det = evaluar(item, mov, alertas, accesos)
            rl_db.guardar_prueba(item["n"], item["tipo"], item["lugar"], item["esperado"], obs, res, det)
            print("    ->", ("OK" if res == "ok" else "** " + res.upper() + " **"), "|", obs, ("| " + det) if det else "", "\a" if res != "ok" else "")
            print()
            break
        if item["n"] % 100 == 0 or item["n"] == len(plan):
            conteo_fisico(item["n"])
    print("\nPlan terminado. Corre: python3 medir.py informe")

# ---------- informe ----------
def pct(a, b):
    return "%.1f %%" % (100.0 * a / b) if b else "sin datos"

def informe():
    filas = rl_db.consultar("SELECT * FROM pruebas WHERE resultado != 'anulada' ORDER BY id")
    pr = [r for r in filas if r["tipo"] != "conteo"]
    por = lambda *tipos: [r for r in pr if r["tipo"] in tipos]
    L = []
    def linea(t=""):
        L.append(t)
    mov = por("movimiento_sacar", "movimiento_devolver")
    ok_mov = sum(1 for r in mov if r["resultado"] == "ok")
    linea("INFORME DE PRUEBAS DE RESGUARDALAB")
    if pr:
        linea("Del %s %s al %s %s" % (pr[0]["fecha"], pr[0]["hora"], pr[-1]["fecha"], pr[-1]["hora"]))
    linea()
    linea("Movimientos de herramienta (sacar o devolver): %d aciertos en %d pruebas, %d errores (aciertos: %s). Meta: 98 %% o más." %
          (ok_mov, len(mov), len(mov) - ok_mov, pct(ok_mov, len(mov))))
    eq = por("devolucion_equivocada")
    fa = sum(1 for r in eq if r["resultado"] == "falsa_aceptacion")
    linea("Devoluciones equivocadas: %d falsas aceptaciones en %d pruebas. Meta: 0 (máximo aceptable 1 %%)." % (fa, len(eq)))
    linea("  Con %d pruebas no se puede demostrar una tasa real menor a 1 %%; se reporta el número de errores observados." % len(eq))
    co = por("devolucion_correcta")
    fr = sum(1 for r in co if r["resultado"] == "falso_rechazo")
    linea("Devoluciones correctas (bloque B): %d falsos rechazos en %d pruebas (%s). Meta: 5 %% o menos." % (fr, len(co), pct(fr, len(co))))
    dv = por("movimiento_devolver")
    fr2 = sum(1 for r in dv if r["resultado"] == "falso_rechazo")
    linea("Devoluciones correctas (bloque A): %d falsos rechazos en %d pruebas." % (fr2, len(dv)))
    sd = por("sesion_doble")
    sd_ok = sum(1 for r in sd if r["resultado"] == "ok")
    linea("Sesión doble: %d rechazadas en %d intentos. Meta: todas." % (sd_ok, len(sd)))
    ap = por("apertura_sin_llavero")
    ap_ok = sum(1 for r in ap if r["resultado"] == "ok")
    if not ap:
        linea("Aperturas forzadas: NO SE PROBARON. El equipo decidió no forzar la cerradura para no dañarla (meta de la propuesta: 20 pruebas, todas detectadas con alerta y foto).")
    else:
        linea("Aperturas sin llavero: %d detectadas con alerta y foto en %d pruebas, %d fallas. Meta: todas." % (ap_ok, len(ap), len(ap) - ap_ok))
    cuentas = [r for r in filas if r["tipo"] == "conteo"]
    fall = sum(1 for r in cuentas if r["resultado"] == "falla")
    linea("Conteos físicos cada 100 pruebas: %d, con %d diferencias contra el sistema. Meta: 0 (máximo aceptable 1 %%)." % (len(cuentas), fall))
    for r in cuentas:
        linea("  prueba %s: %s | %s -> %s" % (r["n"], r["esperado"], r["observado"], r["resultado"]))
    if pr:
        ini = pr[0]["fecha"] + " " + pr[0]["hora"]
        fin = pr[-1]["fecha"] + " " + pr[-1]["hora"]
        lat = rl_db.consultar("SELECT segundos,temp_c,ram_mb,cpu_pct FROM latencias WHERE fecha||' '||hora BETWEEN ? AND ?", (ini, fin))
        if lat:
            s = sorted(x["segundos"] for x in lat)
            linea()
            linea("Latencia de procesamiento por sesión (%d sesiones): promedio %.2f s, máxima %.2f s, %d sesiones de %d bajo 5 s. Meta: menos de 5 s." %
                  (len(s), sum(s) / len(s), s[-1], sum(1 for x in s if x < 5), len(s)))
        rend = rl_db.consultar("SELECT temp_c,ram_mb,ram_pct,cpu_pct FROM rendimiento WHERE fecha||' '||hora BETWEEN ? AND ?", (ini, fin))
        def serie(k):
            return [x[k] for x in rend if x[k] is not None]
        if rend:
            t, r, rp, c = serie("temp_c"), serie("ram_mb"), serie("ram_pct"), serie("cpu_pct")
            linea("Rendimiento de la Raspberry Pi 3 (%d muestras cada 15 s):" % len(rend))
            if t: linea("  Temperatura: promedio %.1f °C, máxima %.1f °C" % (sum(t) / len(t), max(t)))
            if r: linea("  RAM usada: promedio %.0f MB, máxima %.0f MB (%.1f %% de 1 GB como máximo)" % (sum(r) / len(r), max(r), max(rp) if rp else 0))
            if c: linea("  CPU: promedio %.1f %%, máxima %.1f %%" % (sum(c) / len(c), max(c)))
    linea()
    linea("Pruebas anuladas por el operador: %d" % rl_db.consultar("SELECT COUNT(*) AS c FROM pruebas WHERE resultado='anulada'")[0]["c"])
    texto = "\n".join(L)
    print(texto)
    with open(HOGAR + "/informe_pruebas.txt", "w", encoding="utf-8") as f:
        f.write(texto + "\n")
    with open(HOGAR + "/resultados_pruebas.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["fecha", "hora", "n", "tipo", "lugar", "esperado", "observado", "resultado", "detalle"])
        for r in filas:
            w.writerow([r["fecha"], r["hora"], r["n"], r["tipo"], r["lugar"], r["esperado"], r["observado"], r["resultado"], r["detalle"]])
    print("\nEscrito: informe_pruebas.txt y resultados_pruebas.csv en", HOGAR)

if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["plan"]:
        escribir_plan()
    elif a[:1] == ["ejecutar"]:
        ejecutar(int(a[a.index("--desde") + 1]) if "--desde" in a else None, manual="--manual" in a,
                 hasta=int(a[a.index("--hasta") + 1]) if "--hasta" in a else None)
    elif a[:1] == ["informe"]:
        informe()
    else:
        print(__doc__)
