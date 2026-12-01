# rl_db.py - Base de datos SQLite de ResguardaLab (Equipo 6, Cómputo Integrado, FIME-UANL).
# La usan resguardalab.py (accesos y alarmas) y panel.py (movimientos de herramientas,
# evidencia con foto, alertas y nombres de herramientas). Los CSV se siguen escribiendo
# como respaldo legible. Archivo: /home/equipo6_n5/resguardalab.db
# Migración de los CSV viejos: python3 rl_db.py --migrar
import csv, os, sqlite3, sys
from datetime import datetime

HOGAR = "/home/equipo6_n5"
RUTA = HOGAR + "/resguardalab.db"

ESQUEMA = """
CREATE TABLE IF NOT EXISTS accesos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TEXT NOT NULL, hora TEXT NOT NULL,
    uid TEXT, nombre TEXT, evento TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS movimientos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TEXT NOT NULL, hora TEXT NOT NULL,
    uid TEXT, nombre TEXT, lugar INTEGER, herramienta TEXT, evento TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS evidencias (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TEXT NOT NULL, hora TEXT NOT NULL,
    uid TEXT, nombre TEXT, cambio REAL,
    foto_antes TEXT, foto_despues TEXT, sha256_antes TEXT, sha256_despues TEXT);
CREATE TABLE IF NOT EXISTS alertas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TEXT NOT NULL, hora TEXT NOT NULL,
    tipo TEXT NOT NULL, detalle TEXT, foto TEXT, sha256 TEXT);
CREATE TABLE IF NOT EXISTS herramientas (
    lugar INTEGER PRIMARY KEY, nombre TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS rendimiento (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TEXT NOT NULL, hora TEXT NOT NULL,
    temp_c REAL, ram_mb REAL, ram_pct REAL, cpu_pct REAL);
CREATE TABLE IF NOT EXISTS latencias (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TEXT NOT NULL, hora TEXT NOT NULL,
    uid TEXT, nombre TEXT, segundos REAL NOT NULL,
    temp_c REAL, ram_mb REAL, cpu_pct REAL);
CREATE TABLE IF NOT EXISTS cierres (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TEXT NOT NULL, hora TEXT NOT NULL,
    uid TEXT, nombre TEXT, cantidad_faltantes INTEGER NOT NULL, faltantes TEXT);
CREATE TABLE IF NOT EXISTS pruebas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TEXT NOT NULL, hora TEXT NOT NULL,
    n INTEGER NOT NULL, tipo TEXT NOT NULL, lugar INTEGER,
    esperado TEXT, observado TEXT, resultado TEXT NOT NULL, detalle TEXT);
"""

def conectar():
    con = sqlite3.connect(RUTA, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(ESQUEMA)
    return con

def _ahora():
    a = datetime.now()
    return a.strftime("%Y-%m-%d"), a.strftime("%H:%M:%S")

def _ejecutar(sql, params=()):
    # Nunca debe tirar el programa principal: si la base falla, queda el CSV.
    try:
        con = conectar()
        try:
            cur = con.execute(sql, params)
            con.commit()
            return cur.lastrowid
        finally:
            con.close()
    except sqlite3.Error as e:
        print("SQLite:", e)
        return None

def guardar_acceso(uid, nombre, evento):
    f, h = _ahora()
    return _ejecutar("INSERT INTO accesos (fecha,hora,uid,nombre,evento) VALUES (?,?,?,?,?)", (f, h, str(uid), nombre, evento))

def guardar_movimiento(uid, nombre, lugar, herramienta, evento):
    f, h = _ahora()
    return _ejecutar("INSERT INTO movimientos (fecha,hora,uid,nombre,lugar,herramienta,evento) VALUES (?,?,?,?,?,?,?)",
                     (f, h, str(uid), nombre, int(lugar), herramienta, evento))

def guardar_evidencia(uid, nombre, cambio, antes, despues, sha_antes, sha_despues):
    f, h = _ahora()
    return _ejecutar("INSERT INTO evidencias (fecha,hora,uid,nombre,cambio,foto_antes,foto_despues,sha256_antes,sha256_despues) VALUES (?,?,?,?,?,?,?,?,?)",
                     (f, h, str(uid), nombre, float(cambio), antes, despues, sha_antes, sha_despues))

def guardar_alerta(tipo, detalle="", foto=None, sha=None):
    f, h = _ahora()
    return _ejecutar("INSERT INTO alertas (fecha,hora,tipo,detalle,foto,sha256) VALUES (?,?,?,?,?,?)", (f, h, tipo, detalle, foto, sha))

def guardar_rendimiento(temp_c, ram_mb, ram_pct, cpu_pct):
    f, h = _ahora()
    nuevo = _ejecutar("INSERT INTO rendimiento (fecha,hora,temp_c,ram_mb,ram_pct,cpu_pct) VALUES (?,?,?,?,?,?)",
                      (f, h, temp_c, ram_mb, ram_pct, cpu_pct))
    if nuevo and nuevo % 200 == 0:   # se conservan las últimas 20 000 muestras
        _ejecutar("DELETE FROM rendimiento WHERE id < ?", (nuevo - 20000,))
    return nuevo

def guardar_latencia(uid, nombre, segundos, temp_c, ram_mb, cpu_pct):
    f, h = _ahora()
    return _ejecutar("INSERT INTO latencias (fecha,hora,uid,nombre,segundos,temp_c,ram_mb,cpu_pct) VALUES (?,?,?,?,?,?,?,?)",
                     (f, h, str(uid), nombre, float(segundos), temp_c, ram_mb, cpu_pct))

def guardar_cierre(uid, nombre, faltantes):
    # Herramientas que faltan al cerrar cada sesión (lista de nombres).
    f, h = _ahora()
    return _ejecutar("INSERT INTO cierres (fecha,hora,uid,nombre,cantidad_faltantes,faltantes) VALUES (?,?,?,?,?,?)",
                     (f, h, str(uid), nombre, len(faltantes), ", ".join(faltantes)))

def guardar_prueba(n, tipo, lugar, esperado, observado, resultado, detalle=""):
    f, h = _ahora()
    return _ejecutar("INSERT INTO pruebas (fecha,hora,n,tipo,lugar,esperado,observado,resultado,detalle) VALUES (?,?,?,?,?,?,?,?,?)",
                     (f, h, n, tipo, lugar, esperado, observado, resultado, detalle))

def poner_foto_alerta(id_alerta, foto, sha):
    return _ejecutar("UPDATE alertas SET foto=?, sha256=? WHERE id=?", (foto, sha, int(id_alerta)))

def consultar(sql, params=()):
    try:
        con = conectar()
        try:
            return [dict(r) for r in con.execute(sql, params).fetchall()]
        finally:
            con.close()
    except sqlite3.Error as e:
        print("SQLite:", e)
        return []

def nombres_herramientas(por_omision):
    nombres = dict(por_omision)
    for r in consultar("SELECT lugar, nombre FROM herramientas"):
        nombres[int(r["lugar"])] = r["nombre"]
    return nombres

def renombrar_herramienta(lugar, nombre):
    return _ejecutar("INSERT INTO herramientas (lugar,nombre) VALUES (?,?) ON CONFLICT(lugar) DO UPDATE SET nombre=excluded.nombre",
                     (int(lugar), nombre))

def _leer_csv(ruta):
    if not os.path.exists(ruta):
        return []
    with open(ruta, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))

def migrar():
    # Pasa los CSV existentes a la base, una sola vez (si la tabla ya tiene filas no repite).
    con = conectar()
    try:
        if con.execute("SELECT COUNT(*) FROM accesos").fetchone()[0] == 0:
            for r in _leer_csv(HOGAR + "/registro.csv"):
                con.execute("INSERT INTO accesos (fecha,hora,uid,nombre,evento) VALUES (?,?,?,?,?)",
                            (r["fecha"], r["hora"], r["uid"], r["nombre"], r["evento"]))
        if con.execute("SELECT COUNT(*) FROM movimientos").fetchone()[0] == 0:
            for r in _leer_csv(HOGAR + "/herramientas.csv"):
                con.execute("INSERT INTO movimientos (fecha,hora,uid,nombre,lugar,herramienta,evento) VALUES (?,?,?,?,?,?,?)",
                            (r["fecha"], r["hora"], r["uid"], r["nombre"], int(r["lugar"]), r["herramienta"], r["evento"]))
        if con.execute("SELECT COUNT(*) FROM evidencias").fetchone()[0] == 0:
            for r in _leer_csv(HOGAR + "/evidencia/evidencia.csv"):
                con.execute("INSERT INTO evidencias (fecha,hora,uid,nombre,cambio,foto_antes,foto_despues,sha256_antes,sha256_despues) VALUES (?,?,?,?,?,?,?,?,?)",
                            (r["fecha"], r["hora"], r["uid"], r["nombre"], float(r["cambio"]), r["antes"], r["despues"],
                             r.get("sha256_antes"), r.get("sha256_despues")))
        con.commit()
        for t in ("accesos", "movimientos", "evidencias", "alertas", "herramientas"):
            print(t, con.execute("SELECT COUNT(*) FROM " + t).fetchone()[0])
    finally:
        con.close()

if __name__ == "__main__":
    if "--migrar" in sys.argv:
        migrar()
    else:
        print("Uso: python3 rl_db.py --migrar")
