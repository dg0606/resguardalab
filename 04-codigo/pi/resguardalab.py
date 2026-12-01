# ResguardaLab - Equipo 6 - Cómputo Integrado (FIME-UANL)
# resguardalab.py: programa principal. Es el ÚNICO proceso que controla los pines.
# Un alumno registrado acerca su llavero, se libera la cerradura unos segundos,
# se enciende la luz interior y la sesión queda abierta a su nombre hasta que
# cierre la puerta. Mientras tanto cualquier otro llavero se rechaza.
# Cada evento se guarda en registro.csv con fecha, hora, UID, nombre y evento.
# Para el panel web (panel.py) escribe estado.json y lee comandos.txt.
# Se ejecuta con: ~/rfid/bin/python resguardalab.py
from gpiozero import Device, LED, Buzzer, PWMOutputDevice, OutputDevice, Button
from gpiozero.pins.lgpio import LGPIOFactory
Device.pin_factory = LGPIOFactory()
from mfrc522 import SimpleMFRC522
import RPi.GPIO as GPIO
from datetime import datetime
import csv, json, os, time
import rl_db   # base de datos SQLite (resguardalab.db); los CSV se siguen escribiendo como respaldo

# ---------- 1. Ajustes ----------
ACTIVO_ALTO = False        # la tarjeta ARD-345 se activa en bajo
USAR_SENSOR = True         # False si se prueba sin el sensor de puerta
SENSOR_INVERTIDO = False   # True si el sensor marca al revés
BUZZER_PWM = False         # True si el buzzer solo suena con señal PWM
SEGUNDOS_CERRADURA = 4     # tiempo máximo con el pestillo adentro (la ficha marca de 1 a 10 s)
MINUTOS_AVISO = 2          # si la puerta sigue abierta más de este tiempo, se avisa
USUARIOS = "/home/equipo6_n5/usuarios.csv"
REGISTRO = "/home/equipo6_n5/registro.csv"
ESTADO = "/home/equipo6_n5/estado.json"      # lo lee el panel web
COMANDOS = "/home/equipo6_n5/comandos.txt"   # lo escribe el panel web
VIGENCIA_COMANDO = 10      # segundos; un comando más viejo se descarta
LATIDO = 5                 # segundos entre escrituras de estado aunque no cambie nada
MAX_SEGUNDOS_ABRIR = 8     # tope para abrir la cerradura desde el panel
SEGUNDOS_RECORDATORIO = 15 # con la puerta abierta sin sesión, la alarma vuelve a sonar cada tanto
alta_hasta = 0             # hasta cuándo dura el modo alta (0 = apagado)

# ---------- 2. Componentes ----------
verde = LED(17)            # pin 11
rojo = LED(27)             # pin 13
buzzer = PWMOutputDevice(22, frequency=2000) if BUZZER_PWM else Buzzer(22)   # pin 15
cerradura = OutputDevice(23, active_high=ACTIVO_ALTO, initial_value=False)   # pin 16, relevador 1
luz = OutputDevice(24, active_high=ACTIVO_ALTO, initial_value=False)         # pin 18, relevador 2
sensor = Button(5, pull_up=True) if USAR_SENSOR else None                     # pin 29
lector = SimpleMFRC522()

# ---------- 3. Funciones ----------
def cargar_usuarios():
    usuarios = {}
    if os.path.exists(USUARIOS):
        with open(USUARIOS, newline="", encoding="utf-8") as f:
            for fila in csv.DictReader(f):
                try:
                    usuarios[int(fila["uid"])] = fila["nombre"]
                except (KeyError, ValueError, TypeError):
                    pass
    return usuarios

def registrar(uid, nombre, evento):
    ahora = datetime.now()
    nuevo = not os.path.exists(REGISTRO)
    with open(REGISTRO, "a", newline="", encoding="utf-8") as f:
        hoja = csv.writer(f)
        if nuevo:
            hoja.writerow(["fecha", "hora", "uid", "nombre", "evento"])
        hoja.writerow([ahora.strftime("%Y-%m-%d"), ahora.strftime("%H:%M:%S"), uid, nombre, evento])
    rl_db.guardar_acceso(uid, nombre, evento)
    print(ahora.strftime("%H:%M:%S"), nombre, evento)

def pitar(veces, duracion=0.15):
    for _ in range(veces):
        buzzer.value = 0.5 if BUZZER_PWM else 1
        time.sleep(duracion)
        buzzer.off()
        time.sleep(duracion)

SEGUNDOS_CREER_ABIERTA = 1.0   # la lectura "abierta" debe mantenerse este tiempo para creerla (una puerta con juego hace rebotar el imán)
SEGUNDOS_CREER_CERRADA = 0.3   # y la lectura "cerrada" este otro
_puerta = {"valor": None, "crudo": None, "desde": 0.0}

def puerta_cerrada():
    # Lectura con antirrebote: solo cambia cuando el sensor da el mismo valor sin interrupción
    # (se debe llamar seguido, como ya hacen los ciclos del programa).
    crudo = sensor.is_pressed
    if SENSOR_INVERTIDO:
        crudo = not crudo
    ahora = time.monotonic()
    if _puerta["valor"] is None:                 # primera lectura: se acepta tal cual
        _puerta.update(valor=crudo, crudo=crudo, desde=ahora)
        return crudo
    if crudo != _puerta["crudo"]:
        if _puerta["crudo"] != _puerta["valor"] and ahora - _puerta["desde"] > 0.05:
            print("Rebote de puerta ignorado: %.2f s de lectura %s" % (ahora - _puerta["desde"], "cerrada" if _puerta["crudo"] else "abierta"))
        _puerta.update(crudo=crudo, desde=ahora)
    elif crudo != _puerta["valor"]:
        espera = SEGUNDOS_CREER_CERRADA if crudo else SEGUNDOS_CREER_ABIERTA
        if ahora - _puerta["desde"] >= espera:
            _puerta["valor"] = crudo
    return _puerta["valor"]

# ---------- 3b. Estado para el panel web ----------
# estado.json se escribe con os.replace (archivo completo o nada) para que el
# panel nunca lea un archivo a medias.
estado = {
    "puerta": "desconocida",
    "puerta_abierta_desde": None,
    "luz": False,
    "cerradura": "cerrada",
    "sesion": None,            # {"uid": ..., "nombre": ..., "desde": "AAAA-MM-DDTHH:MM:SS"}
    "minutos_aviso": MINUTOS_AVISO,
    "alta": None,              # modo alta: {"activo": True, "uid": ..., "leido": ..., "hasta": ...}
    "alarma": None,            # última alarma: {"id": ..., "tipo": ..., "hora": ...}; el panel toma la foto
    "alarma_activa": False,    # True mientras la puerta siga abierta sin sesión
    "retenida": None,          # sesión retenida por pieza equivocada: {"uid", "nombre", "lugar", "desde"}
}
retenida = None                # la misma persona puede corregir con su llavero; los demás se rechazan
_recordatorio_ret = 0
SEGUNDOS_RECORDATORIO_RET = 30
gracia_hasta = 0               # hasta cuándo no se considera alarma una puerta abierta (apertura desde el panel)
_recordatorio = 0
_cuerpo_escrito = None
_ultima_escritura = 0

def publicar(**cambios):
    global _cuerpo_escrito, _ultima_escritura
    estado.update(cambios)
    cuerpo = json.dumps(estado, sort_keys=True, ensure_ascii=False)
    if cuerpo == _cuerpo_escrito and time.time() - _ultima_escritura < LATIDO:
        return
    datos = dict(estado, actualizado=datetime.now().isoformat(timespec="seconds"))
    temporal = ESTADO + ".tmp"
    with open(temporal, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temporal, ESTADO)
    _cuerpo_escrito = cuerpo
    _ultima_escritura = time.time()

def leer_puerta():
    if not USAR_SENSOR:
        return "desconocida"
    return "cerrada" if puerta_cerrada() else "abierta"

def disparar_alarma():
    # Puerta abierta sin sesión (sin llavero): luz para la foto, registro, alarma y aviso al panel.
    global _recordatorio
    encender_luz(True)
    registrar(0, "desconocido", "apertura sin autorización")
    id_alerta = rl_db.guardar_alerta("apertura sin autorización", "puerta abierta sin sesión de llavero")
    publicar(alarma={"id": id_alerta or int(time.time()), "tipo": "apertura sin autorización",
                     "hora": datetime.now().isoformat(timespec="seconds")}, alarma_activa=True)
    rojo.on()
    pitar(5, 0.2)
    _recordatorio = time.time()

def cerrar_alarma():
    if estado["alarma_activa"]:
        rojo.off()
        if estado["sesion"] is None:
            encender_luz(False)
        publicar(alarma_activa=False)
        registrar(0, "desconocido", "puerta cerrada tras alarma")

def actualizar_puerta():
    global _recordatorio
    nueva = leer_puerta()
    if nueva != estado["puerta"]:
        previa = estado["puerta"]
        desde = datetime.now().isoformat(timespec="seconds") if nueva == "abierta" else None
        publicar(puerta=nueva, puerta_abierta_desde=desde)
        if nueva == "abierta" and previa == "cerrada" and estado["sesion"] is None and time.time() > gracia_hasta:
            disparar_alarma()
        elif nueva == "cerrada":
            cerrar_alarma()
    else:
        publicar()   # solo latido si pasó el tiempo
        if estado["alarma_activa"] and estado["sesion"] is None and time.time() - _recordatorio > SEGUNDOS_RECORDATORIO:
            _recordatorio = time.time()
            pitar(2, 0.2)

def encender_luz(encender):
    if encender:
        luz.on()
    else:
        luz.off()
    publicar(luz=encender)

def abrir_manual(segundos):
    if estado["sesion"] is not None:
        print("Abrir desde el panel no se hace durante una sesión.")
        return
    global gracia_hasta
    gracia_hasta = time.time() + segundos + 120   # abrir desde el panel no dispara la alarma
    publicar(cerradura="abierta")
    cerradura.on()
    time.sleep(segundos)
    cerradura.off()
    publicar(cerradura="cerrada")
    print("Cerradura abierta desde el panel,", segundos, "s")

def iniciar_alta(segundos):
    global alta_hasta
    if estado["sesion"] is not None:
        print("No se da de alta durante una sesión.")
        return
    alta_hasta = time.time() + segundos
    publicar(alta={"activo": True, "uid": None, "leido": None,
                   "hasta": datetime.fromtimestamp(alta_hasta).isoformat(timespec="seconds")})
    print("Modo alta por", segundos, "s")

def cancelar_alta():
    global alta_hasta
    alta_hasta = 0
    publicar(alta=None)

def atender_comandos():
    # El panel escribe líneas "marca_de_tiempo orden valor". Se toma el archivo
    # completo (se renombra antes de leerlo) y cada línea se ejecuta si es reciente.
    if not os.path.exists(COMANDOS):
        return
    proceso = COMANDOS + ".proc"
    try:
        os.replace(COMANDOS, proceso)
        with open(proceso, encoding="utf-8") as f:
            lineas = f.read().splitlines()
        os.remove(proceso)
    except OSError:
        return
    for linea in lineas:
        partes = linea.split()
        try:
            marca = float(partes[0])
        except (IndexError, ValueError):
            continue
        if time.time() - marca > VIGENCIA_COMANDO:
            print("Comando vencido, no se ejecuta:", linea)
            continue
        if len(partes) == 3 and partes[1] == "luz" and partes[2] in ("on", "off"):
            encender_luz(partes[2] == "on")
        elif len(partes) == 3 and partes[1] == "abrir" and partes[2].isdigit():
            abrir_manual(min(max(int(partes[2]), 1), MAX_SEGUNDOS_ABRIR))
        elif len(partes) == 3 and partes[1] == "alta" and partes[2].isdigit():
            iniciar_alta(min(max(int(partes[2]), 5), 60))
        elif len(partes) == 2 and partes[1] == "alta_cancelar":
            cancelar_alta()
        elif len(partes) == 4 and partes[1] == "retener" and partes[2].isdigit() and partes[3].isdigit():
            retener(int(partes[2]), int(partes[3]))
        elif len(partes) == 2 and partes[1] == "liberar":
            liberar_retenida("sesión retenida liberada por el encargado desde la página")
        elif len(partes) == 3 and partes[1] == "alerta_pieza" and partes[2].isdigit() and estado["sesion"] is None:
            # el panel detectó una pieza distinta o mal colocada en ese lugar: LED rojo y dos pitidos
            rojo.on()
            pitar(2, 0.2)
            time.sleep(1)
            rojo.off()
            print("Alerta de pieza equivocada en el lugar", partes[2])

def retener(uid, lugar):
    # El panel detectó una pieza equivocada al cerrar la sesión: la sesión sigue a nombre de la misma persona
    # (LED rojo y alarma) hasta que la corrija con su llavero o el encargado la libere desde la página.
    global retenida, _recordatorio_ret
    if estado["sesion"] is not None:
        return
    nombre = cargar_usuarios().get(uid, "desconocido")
    retenida = {"uid": uid, "nombre": nombre, "lugar": lugar,
                "desde": datetime.now().isoformat(timespec="seconds")}
    publicar(retenida=retenida)
    registrar(uid, nombre, "sesión retenida, pieza equivocada en el lugar %d" % lugar)
    rojo.on()
    pitar(4, 0.2)
    _recordatorio_ret = time.time()

def liberar_retenida(motivo):
    global retenida
    if retenida is None:
        return
    registrar(retenida["uid"], retenida["nombre"], motivo)
    retenida = None
    rojo.off()
    publicar(retenida=None)

def atender():
    global _recordatorio_ret
    actualizar_puerta()
    atender_comandos()
    if retenida is not None and estado["sesion"] is None and time.time() - _recordatorio_ret > SEGUNDOS_RECORDATORIO_RET:
        _recordatorio_ret = time.time()
        pitar(2, 0.2)
    if estado["alta"] and time.time() >= alta_hasta:
        cancelar_alta()   # se acabó el tiempo del modo alta

def rechazar(uid, motivo="rechazado"):
    usuarios = cargar_usuarios()
    registrar(uid, usuarios.get(uid, "desconocido"), motivo)
    rojo.on()
    pitar(3)
    time.sleep(0.5)
    rojo.off()

def procesar_lectura(uid):
    # En modo alta el llavero no abre sesión ni se rechaza: solo se muestra su UID en el panel.
    if time.time() < alta_hasta:
        publicar(alta={"activo": True, "uid": uid,
                       "leido": datetime.now().isoformat(timespec="seconds"),
                       "hasta": estado["alta"]["hasta"]})
        print("Llavero leído para alta:", uid)
        return
    usuarios = cargar_usuarios()
    if retenida is not None:
        if uid == retenida["uid"] and uid in usuarios:
            liberar_retenida("sesión retenida: la misma persona abre para corregir")
            sesion(uid, usuarios[uid])
        else:
            rechazar(uid, "rechazado, sesión retenida por pieza equivocada")
        return
    if uid in usuarios:
        sesion(uid, usuarios[uid])
    else:
        rechazar(uid)

def revisar_otro_llavero(uid_sesion):
    # Una sola sesión a la vez: si otro llavero se acerca, se rechaza
    otro = lector.read_id_no_block()
    if otro and otro != uid_sesion:
        rechazar(otro, "rechazado, sesión ocupada")   # el LED verde sigue encendido

def sesion(uid, nombre):
    registrar(uid, nombre, "acceso")
    verde.on()
    luz.on()
    publicar(luz=True, sesion={"uid": uid, "nombre": nombre,
                               "desde": datetime.now().isoformat(timespec="seconds")})
    pitar(1)

    # se libera la cerradura hasta SEGUNDOS_CERRADURA, o menos si ya abrieron
    cerradura.on()
    publicar(cerradura="abierta")
    inicio = time.time()
    while time.time() - inicio < SEGUNDOS_CERRADURA:
        if USAR_SENSOR and time.time() - inicio > 1.5 and not puerta_cerrada():
            break   # se mantiene al menos 1.5 s aunque el sensor marque abierta
        time.sleep(0.1)
    cerradura.off()
    publicar(cerradura="cerrada")

    # la sesión sigue abierta hasta que cierren la puerta
    if USAR_SENSOR:
        # El antirrebote tarda hasta 1 s en confirmar una puerta recién abierta (por ejemplo, abierta al final de los
        # segundos de la cerradura). Se espera a que la lectura confirmada alcance al sensor; si no, saldría "no abrió"
        # con la puerta abierta y la apertura dispararía una alarma falsa.
        espera = time.time()
        while time.time() - espera < SEGUNDOS_CREER_ABIERTA + 0.5:
            puerta_cerrada()
            if _puerta["crudo"] == _puerta["valor"]:
                break
            time.sleep(0.05)
        actualizar_puerta()
        if puerta_cerrada():
            registrar(uid, nombre, "no abrió")
        else:
            inicio = time.time()
            avisado = False
            while not puerta_cerrada():
                atender()
                revisar_otro_llavero(uid)
                if time.time() - inicio > MINUTOS_AVISO * 60:
                    if not avisado:
                        avisado = True
                        registrar(uid, nombre, "puerta abierta más de %d min" % MINUTOS_AVISO)
                        rl_db.guardar_alerta("puerta abierta mucho tiempo", "sesión de %s, más de %d min" % (nombre, MINUTOS_AVISO))
                    pitar(1)
                    time.sleep(3)
                time.sleep(0.2)
            actualizar_puerta()
            time.sleep(2.5)   # la luz sigue encendida para que el panel detecte (1 s tras cerrar) y tome la foto de evidencia
            registrar(uid, nombre, "cierre")
    else:
        fin = time.time() + 10
        while time.time() < fin:
            atender()
            revisar_otro_llavero(uid)
            time.sleep(0.2)

    luz.off()
    verde.off()
    publicar(luz=False, sesion=None)
    actualizar_puerta()

# ---------- 4. Ciclo principal ----------
# Al arrancar se descartan órdenes viejas del panel: no se ejecutan.
for ruta in (COMANDOS, COMANDOS + ".proc"):
    if os.path.exists(ruta):
        os.remove(ruta)
actualizar_puerta()
print("ResguardaLab listo.", len(cargar_usuarios()), "llaveros dados de alta. Acerquen uno.")
try:
    while True:
        uid = lector.read_id_no_block()
        if uid is None:
            atender()
            time.sleep(0.1)
            continue
        procesar_lectura(uid)
        time.sleep(1)
except KeyboardInterrupt:
    print("\nPrograma detenido")
finally:
    cerradura.off()
    luz.off()
    verde.off()
    rojo.off()
    buzzer.off()
    GPIO.cleanup()
