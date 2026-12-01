# Genera el documento del PIA a partir del documento del avance (MC). Uso: python3 construir_documento.py [con_indice]
# Salida: 01-entregables/documentacion/PIA-EQ6-ResguardaLab-Documentacion.docx (el PDF se saca con soffice).
SALIDA = "/Volumes/luis_externo/proyectos_uni/compint/PIA/01-entregables/documentacion/PIA-EQ6-ResguardaLab-Documentacion.docx"
import copy, json, sys
import docx
from docx.shared import Cm, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml.ns import qn

ORIG = "/Volumes/luis_externo/proyectos_uni/compint/MC-N5-EQ6/1_Documento/MC-N5-EQ6-Documentación.docx"
M3D = "/Volumes/luis_externo/proyectos_uni/compint/PIA/02-modelo-3d/"
PAGINAS = json.load(open(__file__.rsplit("/",1)[0] + "/paginas.json")) if len(sys.argv) > 1 and sys.argv[1] == "con_indice" else {}

d = docx.Document(ORIG)
P = list(d.paragraphs)
T = list(d.tables)
body = d.element.body

def set_text(p, texto):
    runs = p.runs
    if not runs:
        p.add_run(texto)
        return p
    runs[0].text = texto
    for r in runs[1:]:
        r._r.getparent().remove(r._r)
    return p

def clonar(p, texto, despues):
    nuevo = copy.deepcopy(p._p)
    despues.addnext(nuevo)
    par = docx.text.paragraph.Paragraph(nuevo, p._parent)
    for img in nuevo.findall('.//' + qn('w:drawing')):
        img.getparent().getparent().remove(img.getparent())
    set_text(par, texto)
    return par

def borrar(el):
    el.getparent().remove(el)

# ---- plantillas (se copian antes de borrar nada) ----
PL_H1, PL_H2 = P[22], P[66]
PL_TXT, PL_CAP = P[41], P[43]
PL_ITEM = P[26]

# ---- 1. borrar relleno: párrafos vacíos de separación, "Layout", "Trabajo a futuro", tabla 3 ----
vacios = [38,39,49,50,51,52,53,57,58,59,60,61,62,63,90,91,92,93,94,95,96,97,98,113,114,115,116,117,118,119,120,121,122,123,103]
for i in vacios:
    borrar(P[i]._p)
for i in list(range(99, 113)) + [64, 65]:
    if P[i]._p.getparent() is not None:
        borrar(P[i]._p)
borrar(T[3]._tbl)
for p in P[130:130]:
    pass

# ---- 2. portada ----
set_text(P[15], "Domingo 22 de noviembre del 2026 , Pedro de Alba S/N, Niños Héroes, Ciudad Universitaria, San Nicolás de los Garza, N.L")
p_pia = clonar(P[5], "Proyecto Integrador Aplicado (PIA): ResguardaLab, gabinete de préstamo de herramientas con llavero RFID y visión por computadora", P[5]._p)

# ---- 3. índice manual (se llena en la segunda pasada con los números de página) ----
indice_p = P[20]
sdt = [e for e in body.iterchildren() if e.tag == qn('w:sdt')][0]
borrar(sdt)
ENTRADAS = [
 (1, "1. Introducción"), (1, "2. Objetivo"), (2, "Objetivo general"), (2, "Objetivos específicos"),
 (1, "3. Justificación"), (1, "4. Mercado al que va dirigido el proyecto"), (1, "5. Desarrollo"),
 (2, "5.1 Boceto del gabinete"), (2, "5.2 Distribución física de los componentes"), (2, "5.3 Diagrama de conexiones"),
 (2, "5.4 Tabla de pines"), (2, "5.5 Modelo 3D y vista isométrica"), (2, "5.6 Programa y funcionamiento"),
 (2, "5.7 Pruebas"), (2, "5.8 Errores y recuperación"), (1, "6. Componentes principales"),
 (1, "7. Conclusión general"), (1, "8. Bibliografía")]
ancla = indice_p._p
for nivel, texto in reversed(ENTRADAS):
    q = clonar(PL_TXT, texto + "\t" + str(PAGINAS.get(texto, "")), ancla)
    q.alignment = WD_ALIGN_PARAGRAPH.LEFT
    q.paragraph_format.left_indent = Cm(0 if nivel == 1 else 0.8)
    q.paragraph_format.space_after = Pt(3)
    q.paragraph_format.tab_stops.add_tab_stop(Cm(16.5), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
    for r in q.runs:
        r.bold = (nivel == 1)

# ---- 4. Introducción (antes de Objetivo) ----
def h1(texto, antes):
    return clonar(PL_H1, texto, antes)
def h2(texto, antes):
    return clonar(PL_H2, texto, antes)

ancla = P[21]._p
parrafos_intro = [
 "ResguardaLab es un gabinete con puerta para el préstamo de herramientas en laboratorios y talleres escolares. Funciona con una Raspberry Pi 3 Model B+ que lee el llavero RFID de cada alumno, libera una cerradura eléctrica solo para quien está registrado y permite una sola sesión de préstamo a la vez, de modo que cada herramienta que sale o regresa queda a nombre de una persona.",
 "Dentro del gabinete, una cámara fija observa los cuatro lugares de las herramientas. Con OpenCV, el sistema compara cada lugar contra fotos de referencia para saber si la herramienta está o no, anota quién la tomó o la devolvió y avisa cuando algo no corresponde, por ejemplo, una puerta que se abre sin llavero o una pieza distinta o mal colocada. Los registros se guardan en una base de datos SQLite con fotos de evidencia y se consultan desde una página web dentro de la red del laboratorio.",
 "Este documento reúne el trabajo realizado en el Proyecto Integrador Aplicado, que parte de la propuesta aceptada y del avance entregado. Incluye el objetivo, la justificación, el desarrollo del gabinete (boceto, distribución, conexiones, modelo 3D, programa, pruebas y errores con su recuperación), la descripción de los componentes principales y la conclusión general.",
]
nodo = ancla
h = h1("1. Introducción", nodo)
nodo = h._p
for t in parrafos_intro:
    nodo = clonar(PL_TXT, t, nodo)._p

# ---- 5. Objetivo ----
set_text(P[22], "2. Objetivo")
set_text(P[24], "Diseñar y construir ResguardaLab, un gabinete con puerta para el préstamo de herramientas en laboratorios y talleres escolares, controlado por una Raspberry Pi 3 Model B+, que solo se abra con el llavero RFID de un alumno registrado, que permita una sola sesión de préstamo a la vez y que guarde quién abrió el gabinete y a qué hora, y en el que una cámara colocada dentro del gabinete, con OpenCV, identifique qué herramientas se tomaron o se regresaron, avise si una pieza no corresponde y guarde cada movimiento con su foto en una base de datos, con un costo que un laboratorio escolar pueda cubrir.")
set_text(P[29], "Integrar la cámara, la detección de herramientas con OpenCV, la base de datos SQLite, las alarmas y alertas y la página web de consulta, y comprobar su funcionamiento con las pruebas comprometidas en la propuesta.")

# ---- 6. Justificación ----
set_text(P[30], "3. Justificación")
set_text(P[33], "ResguardaLab busca cubrir ese espacio con un gabinete hecho para la escala de un laboratorio escolar, en el que cada alumno se identifica con un llavero RFID de bajo costo, la puerta solo se abre para una persona a la vez y cada movimiento queda a su nombre, sin necesidad de pegar etiquetas o pilas a las herramientas y sin pagar licencias. El costo de materiales presupuestado en la propuesta para una unidad es de $4,146 pesos, con todas las piezas compradas nuevas en tiendas mexicanas con precio publicado, lo que permite comprobar el costo y repetirlo. ResguardaLab no se presenta como una tecnología nueva, ya que las soluciones industriales realizan funciones muy parecidas, sino como una alternativa educativa, pequeña y de lista de materiales abierta. El precio público de las soluciones industriales no fue localizado, por lo que no se compara contra una cifra.")
set_text(P[34], "4. Mercado al que va dirigido el proyecto")
set_text(P[37], "El prototipo tiene cuatro lugares fijos, porque se ajustó a un gabinete de 40 × 50 × 20 cm, mientras que la versión para venta se plantea con 8 a 12 lugares. Para pasar de una versión a otra solo cambian el tamaño del gabinete y la cantidad de lugares, ya que la electrónica y el programa son los mismos.")

# ---- 7. Desarrollo: encabezado y secciones ----
nodo_dev = P[39]._p if False else None
h_dev = h1("5. Desarrollo", P[37]._p)
intro_dev = clonar(PL_TXT, "En esta sección se describe cómo se construyó y cómo funciona ResguardaLab: el boceto y la distribución del gabinete, las conexiones eléctricas, el modelo 3D, el programa que controla el sistema, las pruebas que se hicieron y las fallas que aparecieron con la forma en que se resolvieron.", h_dev._p)

# 5.1 Boceto: el H1 "4. Boceto" pasa a H2
set_text(P[40], "5.1 Boceto del gabinete")
P[40].style = d.styles['Heading 2']
set_text(P[41], "En las Figuras 1 y 2 se muestra el boceto de la maqueta terminada. Las medidas corresponden al gabinete que se construyó, de 40 cm de ancho, 50 cm de alto y 20 cm de fondo, hecho de MDF de 15 mm con la puerta metida dentro del marco.")
set_text(P[47], "Toda la electrónica va en la cara interior de la puerta, para que los cables de la cámara y los Dupont alcancen sin empalmes y el interior quede libre para las herramientas. Arriba va la tira de LEDs blancos, que da la luz para cada foto, y al centro va la cámara SainSmart IMX708 de 120° viendo hacia el fondo. Debajo están la Raspberry Pi dentro de su carcasa, la tarjeta de relevadores, la placa perforada con las resistencias, el transistor y el buzzer, la cerradura solenoide junto a la orilla libre de la puerta y el sensor magnético en la esquina superior.")
set_text(P[48], "En el fondo del gabinete están los cuatro lugares fijos para las herramientas, cada uno de 6.7 × 21 cm: un desarmador chico, un desarmador grande, unas pinzas y una llave 3/8. Cada herramienta va sujeta con tiras de cinta de tela gris acanalada atornilladas con rondana, y el lugar está marcado con lápiz en la pared, ya que se decidió no pintar el gabinete. En el techo va el imán del sensor de puerta y en la pared derecha el hoyo donde entra el pestillo. La tapa trasera solo va atornillada, para poder abrir el gabinete por atrás si se va la luz con la puerta cerrada, y en ella hay un barreno de una pulgada por donde entran los cables de las fuentes.")

# 5.2 a 5.4: los antiguos 6.1, 6.2 y 6.3
set_text(P[66], "5.2 Distribución física de los componentes")
set_text(P[71], "5.3 Diagrama de conexiones")
set_text(P[87], "5.4 Tabla de pines")
set_text(P[75], "El sistema usa tres fuentes. La fuente oficial de 5.1 V alimenta la Raspberry Pi, el eliminador de 12 V alimenta solo la cerradura y un cargador de celular de 5 V y 3 A alimenta la tira de luz y el riel de 5 V de la placa. Todas las tierras de 5 V quedan unidas en el riel GND de la placa, que a su vez va al pin 14 de la Raspberry Pi, para que las señales de los pines tengan la misma referencia.")
set_text(P[76], "El relevador 1 interrumpe solo el lado positivo de la cerradura, ya que su terminal común (COM1) recibe el positivo del eliminador de 12 V y su terminal normalmente abierta (NO1) va al cable rojo de la cerradura, mientras que el cable negro va directo al negativo del eliminador. En paralelo con la cerradura se colocó el diodo 1N4007, con la franja hacia el cable positivo, para absorber el pico de voltaje que genera la bobina al apagarse. El relevador 2 funciona igual con la tira de luz, con el positivo de la fuente de 5 V en COM2 y el positivo de la tira en NO2.")
set_text(P[77], "Durante las pruebas se midió que el voltaje de la tarjeta de relevadores bajaba de 4.7 V a 2.3 V al activar una bobina cuando se alimentaba con el eliminador de 5 V, lo que impedía que el relevador cambiara de posición, por lo que la alimentación de la tarjeta (VCC) se tomó del pin 2 de la Raspberry Pi y el riel de 5 V de la placa se pasó a un cargador de celular de 5 V y 3 A. También se encontró que los cables del eliminador de 12 V tenían la polaridad invertida respecto a sus marcas, por lo que se intercambiaron y se comprobó con el multímetro que entre COM1 y NO1 hubiera +12 V antes de conectar la cerradura.")
set_text(P[88], "La Tabla 1 resume qué se conecta en cada pin de la Raspberry Pi, usando la numeración física del conector de 40 pines.")
def pie(p, etiqueta, resto):
    rs = p.runs
    rs[0].text = etiqueta
    rs[1].text = resto
    for r in rs[2:]:
        r._r.getparent().remove(r._r)
pie(P[89], "Tabla 1.", " Conexiones en los pines de la Raspberry Pi 3 Model B+")
# fila de la cámara de la tabla de pines
for fila in T[2].rows:
    if fila.cells[0].text.strip() == "CSI":
        set_text(fila.cells[2].paragraphs[0], "Cámara SainSmart IMX708 120°")
        set_text(fila.cells[3].paragraphs[0], "Video, fotos y detección")
set_text(P[78], "Para detallar las partes que se armaron a mano, en las Figuras 5 a 8 se muestran por separado la tira de LEDs blancos, la placa de circuitos, la tarjeta de relevadores y el lector RFID, con las filas, los pines y las conexiones que se usaron en cada una.")

# helpers de tablas
def clonar_tabla(plantilla, encabezados, filas, anchos_cm, despues):
    tbl = copy.deepcopy(plantilla._tbl)
    despues.addnext(tbl)
    t = docx.table.Table(tbl, plantilla._parent)
    modelo_enc, modelo_fila = copy.deepcopy(t.rows[0]._tr), copy.deepcopy(t.rows[1]._tr)
    for r in list(t.rows):
        tbl.remove(r._tr)
    n = len(encabezados)
    def poner(tr_modelo, textos):
        tr = copy.deepcopy(tr_modelo)
        tbl.append(tr)
        fila = t.rows[-1]
        celdas = fila.cells
        for c, tx in zip(celdas, textos):
            set_text(c.paragraphs[0], tx)
        return fila
    poner(modelo_enc, encabezados)
    for f in filas:
        poner(modelo_fila, f)
    grid = tbl.find(qn('w:tblGrid'))
    for gc, w in zip(grid.findall(qn('w:gridCol')), anchos_cm):
        gc.set(qn('w:w'), str(int(w * 567)))
    for fila in t.rows:
        for c, w in zip(fila.cells, anchos_cm):
            c.width = Cm(w)
    return tbl

def parrafo(texto, despues):
    return clonar(PL_TXT, texto, despues)

def titulo2(texto, despues):
    return h2(texto, despues)

def figura(ruta, texto_pie, despues, ancho=11.5):
    p = d.add_paragraph()
    p.add_run().add_picture(ruta, width=Cm(ancho))
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    despues.addnext(p._p)
    return caption(texto_pie, p._p)

def caption(texto, despues):
    c = clonar(PL_CAP, texto[0], despues)
    c.runs[0].bold = True
    r2 = c.add_run(texto[1])
    r2.bold = False
    return c

nodo = T[2]._tbl

# 5.5 Modelo 3D y vista isométrica
n = titulo2("5.5 Modelo 3D y vista isométrica", nodo)._p
n = parrafo("Para planear el acomodo antes de pasar al montaje final y para documentar el resultado se hizo un modelo 3D del gabinete a escala real, con las medidas del prototipo: hueco interior de 37 × 47 × 16 cm, puerta de 36.6 × 46.6 cm con bisagras del lado izquierdo, la Raspberry Pi, la tarjeta de relevadores, la placa, la cerradura, el lector, la cámara, la tira de luz y las cuatro herramientas sujetas en la pared del fondo. El modelo se generó con un programa en Python que dibuja cada pieza como bloques y exporta los archivos STL y OBJ para abrirlo en cualquier visor 3D, además de las vistas isométricas de las figuras siguientes.", n)._p
n = parrafo("La Figura 9 es la vista isométrica del gabinete con la puerta cerrada, la Figura 10 la muestra con la puerta abierta para ver la electrónica de la puerta y las herramientas del fondo, y la Figura 11 es la vista isométrica del interior con las herramientas en sus lugares.", n)._p
n = figura(M3D + "vista_isometrica.png", ("Figura 9.", " Vista isométrica del gabinete con la puerta cerrada."), n, 10.5)._p
n = figura(M3D + "vista_isometrica_abierta.png", ("Figura 10.", " Vista isométrica del gabinete con la puerta abierta, con los componentes de la puerta y las herramientas."), n, 10.5)._p
n = figura(M3D + "vista_interior_isometrica.png", ("Figura 11.", " Vista isométrica del interior del gabinete con las cuatro herramientas en sus lugares."), n, 10.5)._p
n = parrafo("El modelo es tridimensional, por lo que se puede ver desde cualquier lado. La Figura 12 reúne cuatro vistas del mismo modelo, con la puerta cerrada desde el frente por la derecha, por la izquierda y desde atrás, y con la puerta abierta desde la izquierda. El modelo se puede girar, acercar y abrir la puerta desde cualquier navegador, sin instalar nada, en la página https://dg0606.github.io/resguardalab-3d/", n)._p
n = figura(M3D + "vistas_multiples.png", ("Figura 12.", " Vistas del modelo 3D desde distintos lados, con la puerta cerrada y abierta."), n, 14)._p

# 5.6 Programa y funcionamiento
n = titulo2("5.6 Programa y funcionamiento", n)._p
txt_prog = [
 "El software corre en la Raspberry Pi como dos servicios de systemd que arrancan solos al encender. El primero, resguardalab.service, es el único que controla los pines: lee el llavero, libera la cerradura, enciende la luz, maneja los LEDs y el buzzer, lee el sensor de puerta y guarda los accesos. El segundo, panel.service, es dueño de la cámara y hace la visión con OpenCV, guarda la evidencia y sirve la página web en el puerto 8000. Los dos se comunican por archivos (estado.json, comandos.txt y lugares.json), de modo que nunca hay dos procesos usando el mismo pin ni la misma cámara.",
 "El acceso funciona así. Cuando un alumno registrado acerca su llavero, se enciende el LED verde, se prende la luz interior, suena un pitido y se libera la cerradura unos segundos. La sesión sigue abierta hasta que se cierra la puerta, y mientras tanto cualquier otro llavero se rechaza y queda en el registro. Un llavero que no está registrado enciende el LED rojo, suena tres veces y también se guarda. Al abrir la sesión se toma una foto del interior y otra al cerrar la puerta, y la pareja de fotos se guarda en cada sesión, haya cambiado algo o no, con su huella sha256.",
 "La detección de herramientas se hace con OpenCV. La cámara está fija y con el enfoque manual en 6 dioptrías, de modo que cada lugar siempre se ve en la misma parte de la imagen. Cada lugar se recorta, solo en el cuerpo de la herramienta, y se compara con la función matchTemplate de OpenCV contra dos fotos de referencia: una con la herramienta puesta y otra con el lugar vacío, que se guardan desde la página. Si el lugar se parece más a la foto de la herramienta puesta por un margen suficiente se considera presente, si se parece más a la del lugar vacío se considera ausente, y si no se decide queda como dudoso, que funciona como rechazo por baja confianza: un objeto desconocido, ya sea en un lugar vacío o en lugar de una herramienta, no se parece ni a la herramienta ni al lugar vacío, por lo que queda como dudoso y genera una alerta. El estado solo cambia después de tres lecturas seguidas iguales. Al cerrar la sesión se compara lo que había al abrir con lo que hay al cerrar, y cada herramienta que pasa de presente a ausente se anota como tomada y cada una que pasa de ausente a presente como devuelta, siempre a nombre del llavero de esa sesión.",
 "La propuesta contemplaba entrenar un modelo con Teachable Machine o Edge Impulse para revisar la herramienta devuelta. Se sustituyó por la comparación con OpenCV porque cumple la misma finalidad, saber qué herramienta está en cada lugar y detectar una pieza que no corresponde, con la ventaja de que el gabinete tiene lugares fijos y una cámara fija, la comparación es ligera para una Raspberry Pi 3 y no necesita entrenamiento. Además, permite cambiar o agregar herramientas desde la página: se les pone nombre y se guardan sus fotos de referencia sin volver a entrenar nada.",
 "El llavero RC522 se usa como identificación de credencial y no como autenticación fuerte de identidad, porque el número de un llavero puede copiarse. Por eso cada acceso queda con su registro y, cuando cambia algo en las herramientas, con fotos de evidencia.",
 "Todos los registros se guardan en una base de datos SQLite (resguardalab.db) con las tablas de accesos, movimientos de herramientas, evidencias con foto, alertas y nombres de herramientas, y además se mantienen los archivos CSV como respaldo legible. Cada pareja de fotos de evidencia guarda su huella sha256 para comprobar que no se modificó.",
 "El sistema avisa de tres situaciones. Si la puerta se abre sin haber pasado un llavero, enciende la luz, suena la alarma con cinco pitidos, enciende el LED rojo, toma una foto y registra la alerta, y repite el aviso sonoro mientras la puerta siga abierta. Si la puerta permanece abierta más de dos minutos durante una sesión, suena un aviso y queda registrado. Y si al cerrar la sesión hay en un lugar un objeto desconocido o una pieza que no coincide con su herramienta, la sesión queda retenida a nombre del mismo alumno: se enciende el LED rojo, suena la alarma, se guarda una alerta de pieza distinta o mal colocada con su foto y la alarma se repite cada 30 segundos. Mientras la sesión esté retenida, cualquier otro llavero se rechaza. El mismo alumno puede abrir con su llavero para corregir la devolución, y si la pieza sigue mal la sesión se retiene de nuevo. También el encargado puede liberar la sesión desde la página después de revisar la herramienta.",
 "La página web guarda nombres, historial y fotografías, por lo que solo se entra con una contraseña. De la contraseña solo se guarda una huella con PBKDF2, no el texto, las sesiones duran 12 horas y también se guardan solo como huella. Ya dentro, la página muestra el estado en vivo de la puerta, la sesión y la luz, el video de la cámara, el estado de los cuatro lugares con la última persona que tomó o devolvió cada herramienta, los faltantes al cierre con el nombre de quien tiene cada herramienta que falta, el movimiento de herramientas, el registro de accesos con filtros, la evidencia con fotos antes y después, las últimas alertas y la lista de llaveros, que permite darlos de alta y de baja. Desde ahí también se abre la cerradura cuando no hay sesión, se enciende la luz, se guardan las fotos de referencia de cada lugar y se cambia el nombre de las herramientas.",
]
for t in txt_prog:
    n = parrafo(t, n)._p

# 5.7 Pruebas
n = titulo2("5.7 Pruebas", n)._p
n = parrafo("Las pruebas siguen lo comprometido en la propuesta. Cada movimiento consistió en abrir con el llavero, sacar o devolver una herramienta y cerrar la puerta, y el sistema lo anotó en la base de datos. Un programa de medición comparó lo que el sistema registró con lo que realmente se hizo en cada movimiento. Se planearon por escrito, antes de ejecutarlas, 500 movimientos con las cuatro herramientas y 150 devoluciones, de las cuales 75 fueron correctas y 75 equivocadas a propósito, con herramientas parecidas y objetos desconocidos, 50 intentos de sesión doble, es decir, pasar un segundo llavero mientras había una sesión abierta, y 20 aperturas sin llavero, abriendo la puerta sin sesión, ya sea jalándola o separando el imán del sensor. Durante las pruebas también se registró la latencia de cada sesión, el uso de memoria RAM y de procesador y la temperatura de la Raspberry Pi 3.", n)._p
n = parrafo("Un acierto es un movimiento anotado igual que como ocurrió. Una falsa aceptación es una devolución equivocada que el sistema da por buena, y un falso rechazo es una devolución correcta que el sistema marca como alerta. Con 75 devoluciones equivocadas no se puede demostrar que la tasa real de falsas aceptaciones sea menor a 1 %, por lo que en la Tabla 2 se reporta el número de pruebas realizadas y el número de errores observados, sin porcentajes que digan más de lo medido. Las imágenes de referencia usadas para ajustar el sistema son distintas de las de las pruebas y no se cambiaron mientras estas se ejecutaban.", n)._p
n = caption(("Tabla 2.", " Pruebas y resultados"), n)._p
filas_p = [
 ["Movimientos de herramienta (sacar o devolver)", "500", "411 aciertos, 89 errores (82.2 %)", "98 % de aciertos o más"],
 ["Devoluciones equivocadas (falsas aceptaciones)", "75", "62 falsas aceptaciones, 13 detectadas", "0 falsas aceptaciones, máximo aceptable 1 %"],
 ["Devoluciones correctas (falsos rechazos)", "75", "4 falsos rechazos; 61 sin movimiento anotado", "5 % o menos"],
 ["Intentos de sesión doble", "50", "49 rechazados, 1 error", "Todos rechazados"],
 ["Aperturas sin llavero", "20", "20 detectadas con alerta y foto, 0 errores", "Todas detectadas, con alerta y foto"],
 ["Latencia por sesión", "662 sesiones", "Promedio 0.24 s, máxima 3.13 s", "Menos de 5 s"],
 ["RAM, CPU y temperatura de la Raspberry Pi 3", "827 muestras", "RAM 296 MB (máx. 372), CPU 18.8 % (máx. 94.6), 56.0 °C (máx. 65.0)", "Solo se registra"],
]
tb = clonar_tabla(T[2], ["Prueba", "Pruebas realizadas", "Errores o valor observado", "Meta de la propuesta"], filas_p, [5.4, 3.0, 4.2, 4.6], n)
n = tb
n = parrafo("Los resultados no alcanzaron las metas de la propuesta y se reportan tal como se midieron. En los 500 movimientos hubo 411 aciertos (82.2 %), por debajo del 98 % comprometido. En el bloque de devoluciones, 62 de las 75 devoluciones equivocadas fueron aceptadas por el sistema, y en 61 de las 75 devoluciones correctas no se anotó el movimiento, por lo que ese bloque no es una medición confiable del falso rechazo (4 casos, 5.3 %). Sí se cumplieron la latencia (máxima de 3.13 s, menor a 5 s), el rechazo de la sesión doble (49 de 50) y la detección de las 20 aperturas sin llavero con alerta y foto. En los conteos físicos cada 100 pruebas hubo 2 diferencias contra el sistema en 8 conteos (pruebas 100 y 300).", n)._p
n = parrafo("Se observó un error en cadena: el estado de cada lugar se guarda al cerrar la sesión y la sesión siguiente lo toma como punto de partida, de modo que una lectura equivocada al cerrar se corrige hasta la sesión siguiente y se anota como un movimiento de esta. Esto explica que un movimiento no registrado aparezca después como un movimiento de más, y que las fallas se acumulen, sobre todo en el bloque de devoluciones, donde cada ciclo de tres pasos depende del anterior. Algunas pruebas (501 a 511 y 574 a 577) se ejecutaron más de una vez; en la tabla se cuenta el último intento de cada una. Una mejora posible es que el estado de cada lugar no dependa del guardado en la sesión anterior.", n)._p

# 5.8 Errores y recuperación
n = titulo2("5.8 Errores y recuperación", n)._p
n = parrafo("Durante el armado y las pruebas aparecieron fallas que se resolvieron una por una. La Tabla 3 reúne las principales, con lo que se observó, la causa y la forma de recuperarse. Se muestran en el video de errores y recuperación.", n)._p
n = caption(("Tabla 3.", " Fallas y recuperación"), n)._p
filas_e = [
 ["Fuente de 5 V insuficiente", "El voltaje de la tarjeta de relevadores bajaba de 4.7 V a 2.3 V al activar una bobina y el relevador no cambiaba", "El eliminador de 5 V no soportaba la corriente", "La tarjeta toma su 5 V del pin 2 de la Pi y el riel de la placa pasó a un cargador de 5 V y 3 A; se revisa con vcgencmd get_throttled, que debe dar 0x0"],
 ["Polaridad invertida en el eliminador de 12 V", "La cerradura no abría", "Los colores y marcas de los cables no coincidían", "Medir con el multímetro que entre COM1 y NO1 haya +12 V antes de conectar la cerradura"],
 ["Llavero desconocido o segundo llavero", "LED rojo y tres pitidos", "Llavero no registrado, o sesión ya abierta", "Queda en el registro y la sesión original no se afecta"],
 ["Imagen borrosa de la cámara", "Las herramientas no se veían nítidas", "El enfoque automático enfocaba a cerca de 1 m", "Enfoque manual fijo en 6 dioptrías (unos 17 cm), con el que se lee la marca de la herramienta"],
 ["Cámara desconectada o imagen oscura", "El video se cortó, o la imagen se ve negra con la luz apagada", "Cable flojo o alimentación justa; luz interior apagada", "Fijar el cable, revisar get_throttled y reiniciar panel.service; la luz se enciende sola con la sesión y sin luz se conserva el último estado"],
 ["Herramienta detectada como presente estando fuera", "El lugar mostraba la herramienta con el lugar vacío", "Comparar solo contra la foto con la herramienta puesta", "Se agregó la foto del lugar vacío con un margen entre las dos y tres lecturas seguidas"],
 ["Herramienta devuelta ligeramente movida", "Cambios falsos de estado", "La herramienta queda corrida unos píxeles", "La comparación busca hasta 8 px y 5 px de desplazamiento, y se compara solo el cuerpo de la herramienta, sin las tiras de tela"],
 ["Panel sin red", "No se podía abrir la página", "La Pi no tenía guardada la red Wi-Fi nueva", "El llavero abre igual sin red, y la red se agregó conectando la Pi por cable Ethernet a una computadora que compartió su internet, para después guardar el Wi-Fi"],
 ["Cerradura atorada o falla de luz", "La puerta no abre", "Pestillo trabado o sin corriente", "Activar el relevador de la cerradura 8 s para destrabar, o abrir el gabinete por la tapa trasera atornillada"],
]
tb = clonar_tabla(T[2], ["Falla", "Qué se observó", "Causa", "Cómo se recuperó"], filas_e, [3.4, 4.4, 3.6, 5.6], n)
n = tb

# ---- 8. Componentes principales (se mueve después de Desarrollo) ----
set_text(P[54], "6. Componentes principales")
set_text(P[55], "En la Tabla 4 se describen los componentes del proyecto con su modelo o número de parte, la cantidad que se usa y sus especificaciones principales. Todos corresponden a la lista de materiales de la propuesta aceptada, con algunos cambios, ya que en lugar de la Camera Module 3 de 75° se usó la cámara SainSmart IMX708 de 120°, que cubre los cuatro lugares desde la puerta, en lugar de los dos módulos de un relevador se usó la tarjeta Steren ARD-345 de cuatro canales, que se consiguió en tienda física y evitó esperar un envío, el eliminador de 5 V se sustituyó por un cargador de celular de 5 V y 3 A, porque el eliminador se caía con la corriente de las bobinas, se agregó un transistor 2N2222A para que la Raspberry Pi pueda activar el buzzer sin exceder la corriente de sus pines, la memoria microSD es de 64 GB, y las herramientas son las que se mencionan en la tabla.")
pie(P[56], "Tabla 4.", " Componentes de ResguardaLab")
for r in P[56].runs[1:]:
    pass
t1 = T[1]
def fila_de(num):
    for f in t1.rows:
        if f.cells[0].text.strip() == str(num) and f.cells[1].text.strip() != f.cells[0].text.strip():
            return f
def cambiar(num, col, texto):
    set_text(fila_de(num).cells[col].paragraphs[0], texto)
cambiar(5, 1, "Cámara")
cambiar(5, 2, "SainSmart IMX708, 120°")
cambiar(5, 4, "12 MP, sensor Sony IMX708 con enfoque automático (se usa fijo), ángulo de 120°, toma las fotos y el video del interior")
cambiar(13, 1, "Cargador de 5 V")
cambiar(13, 2, "Cargador de celular, 5 V y 3 A")
cambiar(13, 4, "Alimenta la tira de luz y el riel de 5 V de la placa")
cambiar(14, 4, "Forman la tira de iluminación interior, cada uno con su resistencia de 220 Ω")
cambiar(21, 2, "MDF de 15 mm")
cambiar(21, 4, "40 × 50 × 20 cm por fuera, hueco interior de 37 × 47 × 16 cm, puerta de 36.6 × 46.6 cm metida en el marco")
# filas nuevas al final: herramientas y sujeción
ultima = t1.rows[-1]
def nueva_fila(num, comp, modelo, cant, espec):
    tr = copy.deepcopy(ultima._tr)
    t1._tbl.append(tr)
    f = t1.rows[-1]
    for c, tx in zip(f.cells, [str(num), comp, modelo, cant, espec]):
        set_text(c.paragraphs[0], tx)
nueva_fila(25, "Herramientas", "Desarmador chico, desarmador grande, pinzas y llave 3/8", "4", "Las que se prestan en el gabinete, una por lugar")
nueva_fila(26, "Sujeción de herramientas", "Cinta de tela gris acanalada, rondanas y tornillos", "1 juego", "Atornillada a la pared del fondo, sostiene cada herramienta en su lugar")
# mover el bloque de componentes
bloque = [P[54]._p, P[55]._p, P[56]._p, T[1]._tbl]
ancla = n
for el in bloque:
    ancla.addnext(el)
    ancla = el

# ---- 9. Conclusión general ----
set_text(P[124], "7. Conclusión general")
set_text(P[125], "Con este proyecto el equipo pasó de la propuesta a un gabinete físico que funciona de principio a fin: un llavero RFID abre la cerradura solo a un alumno registrado y a una persona a la vez, una cámara observa los cuatro lugares de las herramientas, el sistema identifica con OpenCV cuál se tomó o se devolvió y lo guarda a nombre del alumno, con su foto, en una base de datos que se consulta desde una página web. Además, avisa cuando la puerta se abre sin llavero, cuando queda abierta demasiado tiempo o cuando una pieza no corresponde.")
set_text(P[126], "El proceso dejó varias lecciones prácticas. Las fallas del armado no se debieron al programa sino a detalles del circuito, como una fuente que no soportaba la corriente de la bobina, cables de alimentación con la polaridad invertida y una tierra con mal contacto, y solo se pudieron encontrar midiendo con el multímetro punto por punto. En la parte de visión, comparar solo contra la foto de la herramienta puesta daba falsos positivos, y la solución fue usar también la foto del lugar vacío, un margen entre las dos y varias lecturas seguidas. También se confirmó que separar en dos programas el control de los pines y el de la cámara evita conflictos entre ellos.")
set_text(P[127], "La versión actual tiene cuatro lugares y se puede ampliar a 8 o 12 cambiando el tamaño del gabinete y el número de zonas, ya que la electrónica y el programa son los mismos.")

# ---- 10. Bibliografía: se quitan las fuentes del modelo entrenado y se agregan SQLite y Picamera2 ----
set_text(P[129], "8. Bibliografía")
for i in (134, 135):
    borrar(P[i]._p)
clonar(P[144], "Raspberry Pi Ltd. (s. f.). The Picamera2 library. Raspberry Pi documentation. https://www.raspberrypi.com/documentation/computers/camera_software.html#picamera2", P[144]._p)
clonar(P[147], "SQLite. (s. f.). SQLite documentation. https://www.sqlite.org/docs.html", P[147]._p)

d.save(SALIDA)
print("guardado")
