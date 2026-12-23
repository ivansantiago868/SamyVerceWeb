"""Conexión MQTT local con una Bambu. Solo escucha: el único mensaje que manda pide el estado."""
from __future__ import annotations

import json
import logging
import socket
import ssl
import threading

import paho.mqtt.client as mqtt

from traducir import combinar, reporte

PUERTO = 8883
USUARIO = "bblp"  # el mismo en todas las Bambu
PEDIR_ESTADO = json.dumps({"pushing": {"sequence_id": "0", "command": "pushall"}})

logger = logging.getLogger("puente")


def contexto_tls(certificado_pem: str) -> ssl.SSLContext:
    """Solo acepta el certificado guardado al configurar: el código no se le manda a nadie más."""
    contexto = ssl.create_default_context(cadata=certificado_pem)
    contexto.check_hostname = False  # el certificado lleva el número de serie, no la IP
    contexto.verify_flags &= ~ssl.VERIFY_X509_STRICT
    contexto.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    return contexto


def leer_identidad(ip: str) -> tuple[str, str]:
    """Certificado y número de serie de la impresora que responde en esa IP."""
    pem = ssl.get_server_certificate((ip, PUERTO), timeout=10)
    with socket.create_connection((ip, PUERTO), timeout=10) as crudo, contexto_tls(pem).wrap_socket(crudo) as seguro:
        sujeto = {clave: valor for grupo in seguro.getpeercert()["subject"] for clave, valor in grupo}
    return pem, sujeto["commonName"]


class Impresora:
    def __init__(self, numero: int, ip: str, serie: str, codigo: str, certificado: str) -> None:
        self.numero, self.ip, self.serie = numero, ip, serie
        self.rechazada = False  # código de acceso equivocado
        self._datos: dict = {}
        self._conectada = False
        self._candado = threading.Lock()
        self._cliente = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        self._cliente.username_pw_set(USUARIO, codigo)
        self._cliente.tls_set_context(contexto_tls(certificado))
        self._cliente.reconnect_delay_set(min_delay=5, max_delay=60)
        self._cliente.on_connect = self._al_conectar
        self._cliente.on_disconnect = self._al_desconectar
        self._cliente.on_message = self._al_recibir

    def iniciar(self) -> None:
        self._cliente.connect_async(self.ip, PUERTO, keepalive=30)
        self._cliente.loop_start()

    def detener(self) -> None:
        self._cliente.disconnect()
        self._cliente.loop_stop()

    def reporte(self) -> dict | None:
        with self._candado:
            if self.rechazada:
                return None
            return reporte(self._datos) if self._conectada else {"estado": "apagada"}

    def _al_conectar(self, cliente, _datos, _banderas, codigo, _propiedades) -> None:
        with self._candado:
            self.rechazada = codigo.is_failure
            self._conectada = not codigo.is_failure
            self._datos = {}
        if codigo.is_failure:
            logger.error("La impresora %s rechazó la conexión (%s). ¿Cambió su código de acceso?", self.numero, codigo)
            return
        logger.info("Impresora %s conectada.", self.numero)
        cliente.subscribe(f"device/{self.serie}/report")
        cliente.publish(f"device/{self.serie}/request", PEDIR_ESTADO)

    def _al_desconectar(self, _cliente, _datos, _banderas, codigo, _propiedades) -> None:
        with self._candado:
            self._conectada = False
        logger.info("Impresora %s desconectada (%s).", self.numero, codigo)

    def _al_recibir(self, _cliente, _datos, mensaje) -> None:
        try:
            novedades = json.loads(mensaje.payload).get("print")
        except (ValueError, AttributeError):
            logger.warning("Impresora %s mandó un mensaje que no se entiende.", self.numero)
            return
        if isinstance(novedades, dict):
            with self._candado:
                self._datos = combinar(self._datos, novedades)
