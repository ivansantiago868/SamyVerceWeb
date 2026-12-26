"""Arranque del servidor web en Fly (lo usa el CMD del Dockerfile).

Con los procesos `sync` de antes, cada visitante con mala conexión ocupaba uno
de los dos procesos hasta que Gunicorn lo mataba a los 120 s, y el resto del
sitio esperaba. Con hilos, esa conexión solo ocupa uno de varios puestos.
"""

import socket
import struct

bind = "0.0.0.0:8000"
workers = 2
worker_class = "gthread"
threads = 6
timeout = 120
limit_request_line = 8190

# Con hilos, `timeout` ya no corta una respuesta trabada: vigila el proceso, no
# cada hilo, y los hilos ocupados se irían acumulando. Este límite lo pone el
# sistema operativo y solo cuenta el tiempo SIN avance: una descarga lenta que
# sigue avanzando no se corta. Un envío que alcanzó a empezar puede gastar el
# límite dos veces, así que un puesto trabado se libera en 60 s como máximo.
SEGUNDOS_SIN_AVANCE = 30


def limitar_conexiones_trabadas(sock, segundos=SEGUNDOS_SIN_AVANCE):
    """Pone el límite de envío y recepción; en Linux lo heredan las conexiones aceptadas."""
    limite = struct.pack("ll", segundos, 0)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDTIMEO, limite)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVTIMEO, limite)


def when_ready(server):
    for listener in server.LISTENERS:
        limitar_conexiones_trabadas(listener.sock)
