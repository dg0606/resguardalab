import sys, os
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak, ListFlowable, ListItem, Table, TableStyle, Image, KeepTogether
from reportlab.lib import colors
from PIL import Image as PI

PROY = "/Volumes/luis_externo/proyectos_uni/compint/PIA"
out = sys.argv[1]
ss = getSampleStyleSheet()
B = ParagraphStyle("b", parent=ss["BodyText"], fontName="Helvetica", fontSize=10.5, leading=14.5, spaceAfter=5)
H1 = ParagraphStyle("h1", parent=ss["Heading1"], fontName="Helvetica-Bold", fontSize=17, spaceAfter=8)
H2 = ParagraphStyle("h2", parent=ss["Heading2"], fontName="Helvetica-Bold", fontSize=13, spaceBefore=10, spaceAfter=4)
H3 = ParagraphStyle("h3", parent=ss["Heading3"], fontName="Helvetica-Bold", fontSize=11, spaceBefore=8, spaceAfter=3)
BOX = ParagraphStyle("box", parent=B, fontSize=10, leading=13.5, leftIndent=6, rightIndent=6)
CAP = ParagraphStyle("cap", parent=B, fontSize=9, leading=12, alignment=1)

def P(t, s=B): return Paragraph(t, s)
def L(items): return ListFlowable([ListItem(P(i), leftIndent=14) for i in items], bulletType="bullet", start="-", leftIndent=14)
def caja(t):
    tb = Table([[P(t, BOX)]], colWidths=[17 * cm])
    tb.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.8, colors.black), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    return tb
def img(ruta, ancho_cm, pie):
    w, h = PI.open(ruta).size
    im = Image(ruta, width=ancho_cm * cm, height=ancho_cm * cm * h / w)
    return KeepTogether([im, P(pie, CAP), Spacer(1, 6)])

M = PROY + "/02-modelo-3d/"
FOTO = PROY + "/06-fotos/encuadre-2026-11-20.jpg"

S = []
MARK = []
S += [P("ResguardaLab: guiones y contexto para los videos del PIA", H1),
      P("Equipo 6, Cómputo Integrado, FIME-UANL, grupo 006. Profesor: Carlos Adrián Pérez Cortez."),
      P("Fecha límite para subir los videos y el PDF: domingo 22 de noviembre. Revisión presencial: lunes 30 de noviembre, 6:30 p. m."),
      P("Cómo funciona el reparto", H2),
      L(["Son 4 videos y cada integrante graba 4 clips, uno para cada video: pruebas, montaje, errores y conclusiones.",
         "Luis graba sus clips en la caja (lo que se ve físicamente), junta y edita los 4 videos y los sube.",
         "Victor, Jose Luis, Angel y Esteban graban sus 4 clips desde su casa, a cámara, sin la caja a la mano.",
         "Como no tienen la caja ni la página, este documento trae <b>cómo se ve y cómo suena todo</b>, fotos y modelos, y un <b>guion completo sugerido</b> para cada clip. Léanlo, entiéndanlo y díganlo con sus palabras, pero sin inventar nada que no esté aquí."]),
      P("Cómo grabar el clip", H2),
      L(["Celular en horizontal, con buena luz de frente y sin ruido de fondo.",
         "Duración de 30 a 60 segundos por clip. Al inicio decir: \"Soy [nombre], del equipo 6, y voy a explicar...\".",
         "Mandar a Luis cada clip con nombre claro: <b>v1_pruebas_victor.mp4</b>, <b>v2_montaje_victor.mp4</b>, <b>v3_errores_victor.mp4</b>, <b>v4_conclusiones_victor.mp4</b>.",
         "Pueden tener este PDF abierto en la compu o imprimido junto al celular y mostrar la foto o el modelo de este documento mientras hablan.",
         "Si algo no se entiende, hablar más despacio y repetir la toma. No usar música."]),
      P("Cómo usar este documento con una IA", H2),
      P("Si no saben cómo explicar su tema, copien las secciones \"Contexto general\", \"Cómo se ve y cómo suena\" y la suya, péguenlas en una IA y escriban:"),
      caja("Este es el contexto de mi proyecto escolar y mi parte. Ayúdame a escribir un guion de 40 segundos, en español sencillo y natural, para decirlo a cámara en mi clip de [pruebas / montaje / errores]. Usa solo la información que te di, no inventes nada. Que suene como hablaría un estudiante y que tenga una frase de inicio y una de cierre."),
      P("Si la IA dice algo distinto a este documento, manda lo de este documento."),
      PageBreak()]

S += [P("Contexto general del proyecto", H1),
      P("Qué es ResguardaLab", H2),
      P("Es un gabinete de préstamo de herramientas controlado por una Raspberry Pi 3 B+. Cada persona registrada tiene un llavero RFID. Al acercarlo al lector, el gabinete reconoce a la persona, se abre una cerradura eléctrica y se puede tomar o devolver una herramienta. Solo puede haber una sesión a la vez, así se sabe quién tiene las herramientas. Todo queda guardado en un registro y también se ve en un panel web con la cámara."),
      P("Flujo normal, paso a paso", H2),
      L(["La persona acerca el llavero al lector, que está del lado de afuera de la puerta.",
         "La Raspberry Pi lee el código del llavero y lo busca en la lista de usuarios registrados.",
         "Si está registrado: se enciende el LED verde, suena un pitido corto, se enciende la luz interior y la cerradura se libera unos segundos.",
         "La persona abre, toma o devuelve una herramienta y cierra la puerta.",
         "El sensor de puerta avisa que ya se cerró. La sesión termina y el sistema anota acceso y cierre, con fecha, hora y nombre.",
         "La cámara compara las 4 posiciones de herramientas antes y después, y anota qué herramienta se tomó o se devolvió y quién fue.",
         "Si el lugar de una herramienta devuelta no coincide con su foto de referencia (otra pieza u objeto desconocido), el sistema lo marca como alerta, enciende el LED rojo, suena la alarma, guarda la foto y deja la sesión retenida a nombre de la misma persona: solo ella puede abrir con su llavero para corregir, o el encargado la libera desde la página.",
         "Cada sesión se guarda en una base de datos SQLite con el nombre, las herramientas, la fecha, la hora y la foto de evidencia, y se anota qué herramientas faltan al cerrar.",
         "Si la puerta se abre sin una sesión válida o se queda abierta más de 2 minutos, suena la alarma y el evento se guarda con foto.",
         "Si el llavero no está registrado: LED rojo, el buzzer suena 3 veces y la cerradura no se abre. Si alguien pasa otro llavero con una sesión abierta, se rechaza por sesión ocupada."]),
      P("Componentes principales y para qué sirve cada uno", H2),
      L(["<b>Raspberry Pi 3 B+:</b> la computadora que controla todo. Va atornillada a la puerta.",
         "<b>Lector RFID RC522 y llaveros:</b> identifican a la persona. El lector se conecta por SPI.",
         "<b>Cerradura solenoide de 12 V:</b> mantiene la puerta cerrada. Sin corriente, queda cerrada. Lleva un diodo 1N4007 para proteger el circuito del pico de voltaje de la bobina.",
         "<b>Tarjeta de relevadores (Steren ARD-345):</b> la Pi no puede mover la cerradura de 12 V directamente, así que activa un relevador que sí puede. Se usan 2 relevadores: cerradura y luz.",
         "<b>LEDs rojo y verde y buzzer:</b> avisan si fue aceptado o rechazado. El buzzer se maneja con un transistor 2N2222A.",
         "<b>Sensor magnético de puerta:</b> sabe si la puerta está abierta o cerrada.",
         "<b>Tira de luz de LEDs blancos:</b> ilumina el interior para que la cámara vea.",
         "<b>Cámara SainSmart IMX708 de 120 grados:</b> ve las 4 herramientas desde la puerta, con enfoque fijo.",
         "<b>Fuentes:</b> la Pi con su fuente propia, un eliminador de 12 V para la cerradura y un cargador de 5 V 3 A para la placa de la electrónica.",
         "<b>Herramientas:</b> 4 lugares en la pared del fondo, sujetas con tiras de cinta de tela gris atornilladas."]),
      P("Software", H2),
      L(["Dos programas que arrancan solos al encender la Pi y trabajan por separado: <b>resguardalab</b> (llavero, cerradura, luces, sensor y registro) y <b>panel</b> (página web con cámara, registro y herramientas).",
         "Se comunican por archivos, así que si uno falla el otro sigue funcionando.",
         "El panel usa OpenCV para comparar cada lugar de herramienta con fotos de referencia (herramienta puesta y lugar vacío) y decidir si está, si falta o si hay otra pieza.",
         "Desde el panel se puede cambiar el nombre de la herramienta de cada lugar y guardar sus fotos de referencia, así se registran otras herramientas sin tocar el código ni entrenar nada.",
         "Los registros se guardan en una base de datos SQLite (resguardalab.db): sesiones, accesos, alertas, movimientos de herramientas y fotos de evidencia.",
         "El panel pide contraseña y se abre desde el navegador de una compu o celular en la misma red."]),
      P("Palabras que conviene saber", H2),
      L(["<b>RFID:</b> identificación por radio. El llavero tiene un código único que el lector lee sin tocarlo.",
         "<b>Relevador:</b> interruptor eléctrico que se activa con una señal pequeña y mueve cosas de más voltaje.",
         "<b>Solenoide:</b> bobina que al recibir corriente mueve el pestillo de la cerradura.",
         "<b>GPIO:</b> pines de la Raspberry Pi para conectar LEDs, sensores y relevadores.",
         "<b>OpenCV:</b> librería para analizar imágenes. Aquí compara fotos de cada lugar de herramienta.",
         "<b>Servicio (systemd):</b> programa que arranca solo con la Raspberry Pi."]),
      PageBreak()]

S += [P("Cómo se ve y cómo suena (para no inventar)", H1),
      P("La caja por fuera", H2),
      L(["Es una caja de madera de color claro, de unos 40 x 50 cm y 16 cm de fondo, con una puerta al frente que abre con bisagras del lado izquierdo.",
         "No tiene pantalla ni teclado. En la puerta, por fuera, solo hay una ranura donde se acerca el llavero, un LED verde y debajo un LED rojo. Detrás de la ranura está el lector.",
         "Cuando se acepta un llavero: LED verde, un pitido corto y se oye el clic de la cerradura al liberarse. Cuando se rechaza: LED rojo y 3 pitidos."]),
      img(M + "vista_isometrica.png", 9.5, "Figura 1. Vista isométrica de la caja con la puerta cerrada (modelo 3D). El rectángulo azul es el lector, el cuadro verde el LED verde y el rojo el LED rojo."),
      P("Por dentro de la puerta", H2),
      L(["Raspberry Pi en su case negro, atornillada en el centro de la puerta.",
         "Una placa perforada vertical con la electrónica (verde en el modelo), la tarjeta de relevadores (azul), una tira blanca de 4 LEDs arriba, la cámara pequeña y negra en el centro, la cerradura (gris, del lado del pestillo) y el sensor de puerta arriba, junto al imán del techo.",
         "Del lado de la puerta salen cables que van a la fuente por un agujero en la tapa trasera."]),
      img(M + "vista_isometrica_abierta.png", 11.5, "Figura 2. Caja con la puerta abierta (modelo 3D). A la izquierda la cara interior de la puerta con sus componentes y a la derecha el interior con las herramientas."),
      P("Las herramientas por dentro", H2),
      L(["Pared del fondo de la caja, 4 lugares de izquierda a derecha: 1) desarmador chico negro con amarillo (marca Stanley), 2) desarmador grande naranja con negro, 3) pinzas naranja dentro de una bolsa de cinta gris, 4) llave española (de 3/8) con dos tiras.",
         "Todas van sujetas con tiras de cinta de tela gris acanalada, atornilladas con rondana. Las tiras se quedan en la pared aunque falte la herramienta."]),
      img(M + "vista_interior_herramientas.png", 8.5, "Figura 3. Pared del fondo con las 4 herramientas y sus tiras (modelo 3D)."),
      img(FOTO, 15, "Figura 4. Foto real, tal como la ve la cámara desde la puerta: los 4 lugares con sus herramientas y tiras. Arriba a la derecha se ve una mancha de luz."),
      P("Cómo se ve el panel web (pantalla por pantalla)", H2),
      P("La página tiene un tema de color madera claro, para que combine con la caja:"),
      L(["<b>Entrada:</b> una pantalla con un candado y un campo de contraseña (con casilla \"Mostrar contraseña\").",
         "<b>Cabecera:</b> una barra café oscuro (color nogal) con el nombre del proyecto y un menú: Inicio, Herramientas, Movimientos, Accesos, Evidencia, Rendimiento y Llaveros. El fondo es crema y las tarjetas color papel, con botones café.",
         "<b>Inicio:</b> el estado en vivo (si hay sesión, puerta, luz y cerradura), el video en vivo de la cámara y botones para abrir la cerradura (de 1 a 8 segundos, solo si no hay sesión) y para encender o apagar la luz.",
         "<b>Herramientas:</b> el resumen \"N de 4 herramientas en su lugar\" y 4 tarjetas, una por lugar, que dicen el nombre de la herramienta, si está presente o ausente, y \"Tomada por NOMBRE\" o \"Devuelta por NOMBRE\" con fecha y hora. Cada tarjeta tiene \"Detalles y calibración\" con los botones Guardar puesta y Guardar vacío.",
         "<b>Movimientos:</b> una tabla con lo más nuevo arriba: fecha, hora, quién, qué herramienta y si la tomó o la devolvió. Muestra 10 filas y un botón Mostrar más.",
         "<b>Accesos:</b> el registro de accesos con filtros. Cada evento tiene una etiqueta de color: acceso, cierre, rechazado o no abrió.",
         "<b>Evidencia:</b> parejas de fotos \"antes\" y \"después\" de cada sesión, haya cambiado algo o no dentro de la caja.",
         "<b>Llaveros:</b> la lista de personas registradas, con el botón para dar de alta uno nuevo (cuenta regresiva en la que se acerca el llavero) y para dar de baja."]),
      P("Lo que NO tiene (no lo digan)", H2),
      L(["No tiene pantalla ni teclado en la caja, ni app de celular, ni huella digital.",
         "No necesita internet para funcionar (el panel se abre en la misma red local). Sin internet solo puede salir desfasada la hora del registro.",
         "No usa una red neuronal ni inteligencia artificial entrenada: compara fotos de referencia con OpenCV, que es más práctico porque permite cambiar o agregar herramientas desde el panel sin volver a entrenar nada.",
         "No manda correos ni mensajes. No graba video guardado: muestra el video en vivo y guarda fotos de evidencia."]),
      PageBreak()]

R = PROY + "/03-material-equipo/laminas/"
LAM = {"Victor": [["Victor_v1_pruebas.png"], ["Victor_v2_montaje.png"], ["Victor_v3_errores.png"]],
       "Jose": [["JoseLuis_v1_pruebas.png"], ["JoseLuis_v2_montaje.png"], ["JoseLuis_v3_errores.png"]],
       "Angel": [["Angel_v1_pruebas.png"], ["Angel_v2_montaje.png"], ["Angel_v3_errores.png"]],
       "Esteban": [["Esteban_v1a_inicio_herramientas.png", "Esteban_v1b_movimientos_accesos.png", "Esteban_v1c_evidencia_llaveros.png"], ["Esteban_v2_montaje.png", "Esteban_v2b_opencv.png"], ["Esteban_v3_errores.png"]]}


def persona(nombre, tema, clips, v4):
    out = [P(nombre, H1), P(tema)]
    for i, (titulo, contexto, vera, puntos, guion) in enumerate(clips):
        out += [P(titulo, H2), P(contexto), P("Cómo se ve o suena (para que lo describas bien)", H3), L(vera), P("De qué hablar", H3), L(puntos), P("Guion sugerido (unos 40 segundos)", H3), caja(guion)]
        out += [PageBreak(), P("Lámina de apoyo (muéstrala en pantalla o impresa mientras hablas)", H3)]
        for k, nom in enumerate(LAM[nombre.split()[0]][i]):
            out.append(img(R + nom, 16.5, "Lámina " + str(k + 1) + " de apoyo para tu clip " + str(i + 1) + (" (captura de la página real del panel, con datos de ejemplo)" if nombre.startswith("Esteban") and i == 0 else "")))
        out.append(PageBreak())
    out += [P("Clip 4: conclusiones (v4_conclusiones)", H2),
            P("Contesta con tus palabras: qué aprendí, qué fue lo más difícil, en qué participé y qué aprendizaje me llevo. " + v4),
            PageBreak()]
    return out

MARK.append(len(S)); S += persona("Victor Manuel Pacheco Martinez", "Tema: lector RFID y llaveros, Raspberry Pi, llavero desconocido.", [
    ("Clip 1: pruebas (v1_pruebas_victor.mp4)",
     "Cada llavero tiene un código único (UID). El lector RC522 lo lee por radio a 13.56 MHz. El programa compara ese código con la lista de usuarios registrados (usuarios.csv). Si coincide, abre sesión.",
     ["Se acerca el llavero a la ranura de la puerta, sin tocarla.", "Se enciende el LED verde, suena un pitido corto y se oye el clic de la cerradura."],
     ["Qué se probó: acercar un llavero registrado.", "Qué ocurre: LED verde, pitido, luz interior y cerradura libre unos segundos.", "Por qué importa: solo entra quien está registrado."],
     "Soy Victor, del equipo 6. En las pruebas acercamos un llavero registrado a la ranura de la puerta. El lector RFID lee el código único del llavero y la Raspberry Pi lo busca en la lista de usuarios. Como sí está registrado, se enciende el LED verde, suena un pitido corto y la cerradura se libera unos segundos para poder abrir. Así comprobamos que solo entra quien está registrado."),
    ("Clip 2: montaje (v2_montaje_victor.mp4)",
     "La Raspberry Pi 3 B+ está atornillada en la puerta con su case. El lector va detrás de una ranura de la puerta para leer el llavero desde afuera. Se conecta a la Pi por SPI y funciona a 3.3 V.",
     ["La Pi es la pieza negra grande del centro de la puerta (Figura 2).", "El lector es una tarjeta chica azul pegada por detrás de la ranura (Figura 1)."],
     ["Qué es la Raspberry Pi y qué controla.", "Dónde está el lector y por qué va en la puerta.", "Qué cables lleva el lector: alimentación, datos, reloj y reinicio."],
     "Soy Victor, del equipo 6. La Raspberry Pi 3 B+ es el cerebro del gabinete. Está atornillada en la puerta y de ahí controla el lector, la cerradura, las luces y el sensor. El lector RFID va detrás de una ranura en la puerta, para leer el llavero desde afuera, y se conecta a la Pi por una comunicación llamada SPI. Todo esto se ve en el modelo 3D que muestro."),
    ("Clip 3: errores y recuperación (v3_errores_victor.mp4)",
     "Pueden pasar llaveros que no están registrados. El sistema debe negar el acceso y dejar constancia.",
     ["Se enciende el LED rojo y suena el buzzer 3 veces seguidas.", "La cerradura no hace clic: sigue cerrada."],
     ["Qué pasa con un llavero desconocido.", "Queda anotado en el registro como rechazado.", "Cómo se recupera: no hay que hacer nada. Para agregar a alguien nuevo se da de alta desde el panel."],
     "Soy Victor, del equipo 6. Si alguien pasa un llavero que no está registrado, el sistema lo rechaza: se enciende el LED rojo, el buzzer suena tres veces y la cerradura no se abre. Además, el intento queda guardado en el registro como rechazado. No hay nada que reiniciar, el sistema queda listo para el siguiente llavero. Si esa persona debe tener acceso, se da de alta desde el panel."),
  ], "Ideas: lo que aprendiste de RFID y Raspberry Pi, cómo cuesta que todo funcione junto, la importancia de probar cada parte por separado.")

MARK.append(len(S)); S += persona("Jose Luis Ramirez Espinosa", "Tema: sesión única, relevadores y alimentación (12 V y 5 V).", [
    ("Clip 1: pruebas (v1_pruebas_joseluis.mp4)",
     "Solo puede haber una sesión a la vez. Mientras alguien tiene la caja abierta, el sistema no acepta otro llavero. Así siempre se sabe quién tiene las herramientas. Esta prueba forma parte del plan de pruebas: se definió por escrito qué intento se hace y qué resultado se espera, y un programa compara lo esperado con lo que hizo el sistema (aciertos, falsas aceptaciones, falsos rechazos y error acumulado).",
     ["Con la sesión abierta, al pasar otro llavero registrado suena el rechazo y la cerradura no cambia.", "En el panel aparece como \"rechazado, sesión ocupada\"."],
     ["Qué se probó: con una sesión abierta, pasar otro llavero.", "Qué ocurre: se rechaza y queda en el registro.", "Por qué importa: evita que dos personas tomen herramientas a la vez."],
     "Soy Jose Luis, del equipo 6. En esta prueba abrimos una sesión con un llavero y, sin cerrar la puerta, pasamos un segundo llavero. El sistema lo rechazó como sesión ocupada y quedó anotado en el registro. Esto es importante porque solo puede haber una persona con la caja a la vez, y así siempre se sabe quién tiene las herramientas."),
    ("Clip 2: montaje (v2_montaje_joseluis.mp4)",
     "La Pi trabaja con señales pequeñas (3.3 V), por eso la cerradura de 12 V se maneja con un relevador. La tarjeta tiene 4 relevadores y se usan 2: cerradura y luz. Se activa en bajo, o sea cuando la Pi manda 0 V. Hay un eliminador de 12 V para la cerradura y un cargador de 5 V 3 A para la placa.",
     ["La tarjeta de relevadores es la placa azul de la puerta, con 4 cubitos (relevadores) y bornes para los cables (Figura 2).", "La placa perforada es la verde, parada, con LEDs y componentes soldados."],
     ["Para qué sirve el relevador.", "Qué es la placa perforada y qué lleva.", "Las dos fuentes y por qué son distintas.", "El diodo en la cerradura: protege del pico de voltaje."],
     "Soy Jose Luis, del equipo 6. La Raspberry Pi trabaja con señales muy pequeñas, así que no puede mover directamente la cerradura de 12 voltios. Para eso usamos una tarjeta de relevadores, que funcionan como interruptores que la Pi controla. Usamos dos: uno para la cerradura y otro para la luz. La electrónica va en una placa perforada y tenemos dos fuentes: un eliminador de 12 voltios para la cerradura y un cargador de 5 voltios para la placa."),
    ("Clip 3: errores y recuperación (v3_errores_joseluis.mp4)",
     "El eliminador de 5 V original se caía a 1.2 V cuando el buzzer o una bobina pedían corriente. Se cambió por un cargador de celular de 5 V 3 A y quedó estable. Los relevadores arrancan apagados para que la cerradura nunca se abra sola.",
     ["Si la fuente se cae, el buzzer o la luz dejan de funcionar o fallan.", "Con el multímetro en voltaje DC, 5 V debe leer entre 4.8 y 5.3."],
     ["Qué falla: se cae la fuente de 5 V.", "Cómo se detecta: con el multímetro.", "Cómo se recupera: revisar conexiones o cambiar la fuente por una con más corriente."],
     "Soy Jose Luis, del equipo 6. Un problema que tuvimos fue que la fuente de 5 voltios se caía cuando el buzzer o una bobina pedían corriente. Lo detectamos con el multímetro, que bajaba a más o menos 1.2 voltios en lugar de 5. La solución fue cambiarla por un cargador de celular de 5 voltios y 3 amperes, y el sistema quedó estable. Además, los relevadores arrancan apagados para que la cerradura nunca se abra sola."),
  ], "Ideas: aprender a medir con multímetro, la diferencia entre 12 V y 5 V, depurar fallas eléctricas, cuidar polaridad y conexiones.")

MARK.append(len(S)); S += persona("Angel Israel Moreno González", "Tema: sensor de puerta, registro, cámara y luz.", [
    ("Clip 1: pruebas (v1_pruebas_angel.mp4)",
     "Un sensor magnético detecta si la puerta está cerrada. La sesión termina cuando se cierra la puerta. Cada acceso y cada cierre se guardan en la base de datos del sistema (SQLite) con fecha, hora y nombre. También se registran los rechazos. Si la puerta se abre sin una sesión válida o se queda abierta más de 2 minutos, suena la alarma y el evento se guarda con foto.",
     ["El sensor es una pieza chica y blanca arriba de la puerta, que se junta con un imán en el techo de la caja.", "En el panel, en Accesos, aparecen filas con etiquetas de color: acceso, cierre, rechazado."],
     ["Qué hace el sensor de puerta.", "Qué se anota en el registro.", "La alarma: si abren sin llavero o dejan la puerta abierta más de 2 minutos, suena el buzzer y queda el evento con foto.", "Por qué importa: es la evidencia de quién abrió y cuándo."],
     "Soy Angel, del equipo 6. Un sensor magnético en la puerta sabe cuándo está cerrada. Con eso el sistema termina la sesión y anota en el registro el acceso y el cierre, con la fecha, la hora y el nombre de la persona. También se anotan los rechazos. Y si alguien abre sin llavero, o deja la puerta abierta más de dos minutos, suena la alarma y el evento se guarda con una foto. Así queda evidencia de quién abrió la caja y cuándo."),
    ("Clip 2: montaje (v2_montaje_angel.mp4)",
     "La cámara de 120 grados va en el centro de la puerta, a unos 16 cm de las herramientas, y ve los 4 lugares. Tiene enfoque fijo para que la imagen salga nítida. La tira de LEDs blancos ilumina el interior, porque sin luz la imagen sale negra.",
     ["La cámara es una placa pequeña y negra en el centro de la puerta (Figura 2). Mira hacia la pared del fondo.", "La tira de luz es una barra blanca con 4 LEDs en la parte alta de la puerta.", "La foto real de la cámara es la Figura 4."],
     ["Dónde está la cámara y qué ve.", "Por qué se eligió un ángulo de 120 grados: para que quepan los 4 lugares estando tan cerca.", "Para qué sirve la tira de luz."],
     "Soy Angel, del equipo 6. La cámara va en el centro de la puerta y mira hacia la pared del fondo, donde están las cuatro herramientas. Elegimos una cámara de 120 grados porque está muy cerca y con un ángulo menor no cabrían los cuatro lugares. Como dentro de la caja está oscuro, usamos una tira de LEDs blancos que se enciende cuando alguien abre. Sin esa luz, la imagen sale casi negra."),
    ("Clip 3: errores y recuperación (v3_errores_angel.mp4)",
     "La cámara se llegó a desconectar una vez. El cable plano de 15 pines debe estar bien metido, con los contactos plateados hacia el HDMI. Aunque la cámara falle, el llavero, la cerradura y el registro siguen funcionando.",
     ["Si la cámara falla, el video del panel se queda negro o no aparece.", "Si la luz está apagada, la imagen sale negra."],
     ["Qué falla: cámara desconectada, imagen negra o borrosa.", "Cómo se revisa: el cable, la luz y el enfoque fijo.", "Qué sigue funcionando: el acceso con llavero y el registro."],
     "Soy Angel, del equipo 6. Una falla que tuvimos fue que la cámara se desconectó mientras transmitía video. Se revisa que el cable plano esté bien conectado y que la alimentación sea estable. Si la imagen sale negra, normalmente es porque la luz está apagada. Lo importante es que aunque la cámara falle, el llavero, la cerradura y el registro siguen funcionando, porque son un programa aparte."),
  ], "Ideas: lo que aprendiste de cámaras y sensores, cómo la luz cambia todo en visión, lo difícil de colocar y fijar bien cada pieza.")

MARK.append(len(S)); S += persona("Esteban Arreola Gonzalez", "Tema: panel web, software y detección de herramientas con OpenCV.", [
    ("Clip 1: pruebas (v1_pruebas_esteban.mp4)",
     "El panel se abre desde el navegador en resguardalab.local:8000 con contraseña. Muestra el estado en vivo, el video de la cámara, el registro de accesos, los llaveros y qué herramienta se tomó o devolvió y quién fue.",
     ["Muestra las 3 láminas de apoyo: son capturas de la página real del panel (con datos de ejemplo).", "Tema madera claro: barra café arriba con el menú, fondo crema, tarjetas color papel."],
     ["Qué se ve en el panel.", "Cómo se sabe quién tomó una herramienta.", "Se puede abrir la cerradura y encender la luz desde el panel.", "En Herramientas se cambia el nombre de la herramienta de cada lugar y se guardan sus fotos de referencia, así se registran otras herramientas desde la web."],
     "Soy Esteban, del equipo 6. El panel web se abre desde el navegador con una contraseña. En el inicio vemos el estado en vivo y el video de la cámara. En Herramientas vemos cuántas de las cuatro están en su lugar y quién tomó o devolvió cada una. También tenemos el registro de accesos, las fotos de evidencia de antes y después, y la lista de llaveros registrados, donde se pueden dar de alta o de baja. Y si queremos otra herramienta, le cambiamos el nombre al lugar y guardamos su foto de referencia, todo desde la web."),
    ("Clip 2: montaje (v2_montaje_esteban.mp4)",
     "Hay dos programas que arrancan solos con la Pi. Uno controla llavero, cerradura y sensores. El otro es el panel y es el dueño de la cámara. Se comunican por archivos (estado, comandos y lugares), así que si uno falla el otro sigue. Para ver si una herramienta está en su lugar, OpenCV compara cada espacio con una foto de referencia con la herramienta puesta y otra con el lugar vacío. Si el lugar tiene otra pieza u objeto desconocido, no coincide con ninguna y el sistema lo marca como alerta. Todo se guarda en una base de datos SQLite.",
     ["La Figura 4 es lo que ve la cámara; sobre cada lugar se compara una zona.", "En el panel, cada tarjeta de lugar muestra números de parecido contra la foto \"puesta\" y la foto \"vacío\"."],
     ["Por qué son dos programas separados.", "Cómo se detecta una herramienta con OpenCV, sin entrenar una red neuronal.", "Cómo se calibra: se guardan las fotos de referencia desde la página."],
     "Soy Esteban, del equipo 6. El software son dos programas que arrancan solos con la Raspberry Pi. Uno controla el llavero, la cerradura y el sensor. El otro es el panel web y es el que usa la cámara. Se comunican por archivos, así que si uno falla el otro sigue. Para saber si una herramienta está en su lugar usamos OpenCV: cada lugar se compara con una foto de referencia con la herramienta puesta y otra del lugar vacío, y así se decide si está o no. Si aparece otra pieza que no corresponde, se marca una alerta. Todo queda guardado en una base de datos SQLite."),
    ("Clip 3: errores y recuperación (v3_errores_esteban.mp4)",
     "Si el panel se cae, el llavero y la cerradura siguen funcionando porque son otro programa. El panel se reinicia con un comando. Sin internet todo funciona igual, solo la hora del registro puede salir desfasada porque la Pi no tiene reloj propio. Con la luz apagada la detección no corre y queda el último estado guardado.",
     ["Si el panel se cae, la página no abre pero la caja sigue abriendo con llavero.", "Al volver a abrir el panel pide otra vez la contraseña."],
     ["Qué falla: panel caído, sin internet, luz apagada.", "Cómo se recupera: se reinicia el panel y se vuelve a entrar con la contraseña.", "Por qué no se pierde el control de acceso."],
     "Soy Esteban, del equipo 6. Si el panel web se cae, el control de acceso sigue funcionando, porque la cerradura, el llavero y el registro son otro programa. El panel se reinicia con un comando y se vuelve a entrar con la contraseña. Si no hay internet todo funciona igual, solo la hora del registro puede salir desfasada, porque la Raspberry Pi no tiene reloj propio. Y con la luz apagada la detección no corre, así que se conserva el último estado guardado."),
  ], "Ideas: aprender a programar un servidor web y visión con OpenCV, separar el sistema en servicios, lo difícil de calibrar una cámara con luz distinta.")

MARK.append(len(S)); S += [P("Luis Gerardo Delgado Garza (en la caja)", H1),
      P("Tema: las tomas físicas y el armado de los videos. Luis también graba 4 clips, uno por video."),
      P("Tomas que graba Luis", H2),
      L(["<b>Video 1, pruebas:</b> llavero registrado abre (LED verde, pitido); sacar una herramienta, cerrar y devolverla; llavero desconocido rechazado; segundo llavero con sesión abierta; abrir la puerta sin llavero (suena la alarma); devolver una pieza equivocada (alerta en el panel); cambiar el nombre de una herramienta y guardar su referencia desde el panel; el panel mostrando el movimiento y la base de datos. Antes de grabar, hacer una sesión completa de prueba.",
         "<b>Video 2, montaje:</b> recorrido con la puerta abierta: cerradura, Raspberry Pi, placa, relevadores, cámara, tira de luz y las 4 herramientas con sus tiras. Enseñar también la foto o el modelo 3D de este documento.",
         "<b>Video 3, errores:</b> llavero desconocido, sesión ocupada, cerradura atorada y cómo se destraba, cámara desconectada."]),
      P("Armado", H2),
      L(["Juntar los clips de los 4 compañeros con las tomas de la caja en cada video, en este orden: Luis, Victor, Jose Luis, Angel, Esteban.",
         "Subir sin comprimir los 4 videos y el PDF de documentación a la carpeta que comparte el profesor, a más tardar el domingo 22.",
         "Mandar el mensaje al profesor con la evidencia de que la propuesta fue aceptada."]),
      P("Clip 4: conclusiones", H2),
      P("Responde: qué aprendí, qué fue lo más difícil, en qué participé (caja física, armado de electrónica, pruebas, modelo 3D) y qué aprendizaje me llevo.")]

MARK.append(len(S))
COMUN = S[:MARK[0]]
nombres = ["Victor", "JoseLuis", "Angel", "Esteban", "Luis"]
import copy
for i, n in enumerate(nombres):
    parte = S[MARK[i]:MARK[i + 1]]
    d = SimpleDocTemplate(out + "Guion-y-laminas-" + n + ".pdf", pagesize=letter, leftMargin=2*cm, rightMargin=2*cm, topMargin=2*cm, bottomMargin=2*cm,
                          title="ResguardaLab: guion y láminas de " + n, author="Equipo 6")
    d.build(copy.deepcopy(COMUN) + copy.deepcopy(parte))
print("ok")
