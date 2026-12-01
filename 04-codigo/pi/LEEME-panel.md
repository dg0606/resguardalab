# Panel web de ResguardaLab: archivos y pasos (pendientes en la Pi)

Estado: escrito y probado en la Mac (lógica, API HTTP y sesión simulada). Sin probar en la Pi.

## Archivos de esta carpeta
- panel.py: panel web (estado, video, registro, llaveros, lugares, botones). Puerto 8000.
- resguardalab.py: programa principal modificado. Escribe estado.json y lee comandos.txt. El original está en ../07-respaldos/respaldo-pi-antes-del-panel/.
- panel.service: servicio de systemd del panel.
- resguardalab.service: servicio de systemd del programa principal (del avance).

## Pasos cuando la Pi esté encendida (en orden)
1. Respaldo de lo que hay en la Pi: copiar resguardalab.py, usuarios.csv y registro.csv a ../respaldo-pi-hoy/ (con scp).
2. Detener resguardalab.py y video.py en la Pi (Ctrl+C).
3. Desde esta carpeta: scp panel.py panel.service resguardalab.py equipo6_n5@resguardalab.local:~/
4. En la Pi: head -3 ~/usuarios.csv ~/registro.csv (confirmar el formato uid,nombre y fecha,hora,uid,nombre,evento).
5. En la Pi: python3 -m py_compile ~/panel.py ~/resguardalab.py && sync
6. En la Pi: python3 panel.py --crear-clave (la contraseña no se guarda en texto).
7. Pestaña 1: ~/rfid/bin/python resguardalab.py. Pestaña 2 (Cmd+T): python3 panel.py.
8. Probar en http://resguardalab.local:8000 (puerta, luz, abrir con confirmación, video, alta y baja).
9. Solo si todo lo anterior funciona: sudo cp ~/resguardalab.service ~/panel.service /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl enable --now resguardalab panel
   Después no correr los programas a mano: dos procesos pelean por los pines.

## Puntos a revisar en la Pi
- Imagen de la cámara: si sale de cabeza o derecha, ajustar transform=Transform(hflip=1, vflip=1) en panel.py.
- Si la Pi tiene una versión de resguardalab.py distinta a la de 5207 bytes, revisar antes de reemplazarla.
