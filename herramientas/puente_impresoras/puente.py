"""Puente del taller: lee las Bambu por la red local y reporta su estado a samyverce.com."""
from __future__ import annotations

import json
import logging
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from conexion import Impresora

CONFIG = Path("/etc/puente-impresoras/config.json")
CADA_SEGUNDOS = 30       # reporte normal
REVISAR_SEGUNDOS = 5     # un cambio de estado sale de inmediato
ESPERA_INICIAL = 20      # antes de dar por apagada una impresora que aún está conectando

logger = logging.getLogger("puente")


def toca_enviar(actual: dict, anterior: dict | None, transcurrido: float) -> bool:
    if anterior is None or transcurrido >= CADA_SEGUNDOS:
        return True
    return any(actual.get(c) != anterior.get(c) for c in ("estado", "codigo_error", "trabajo"))


def enviar(url: str, llave: str, numero: int, datos: dict) -> bool:
    peticion = urllib.request.Request(
        f"{url}/api/v1/puente/impresoras/{numero}/", data=json.dumps(datos).encode(), method="POST",
        headers={"Content-Type": "application/json", "X-Puente-Key": llave, "User-Agent": "puente-impresoras"})
    try:
        with urllib.request.urlopen(peticion, timeout=20):
            return True
    except urllib.error.HTTPError as e:
        logger.error("La página rechazó el reporte de la impresora %s: %s %s", numero, e.code, e.read(300))
    except OSError as e:
        logger.warning("No se pudo reportar la impresora %s: %s", numero, e)
    return False


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stdout)
    config = json.loads(CONFIG.read_text())
    impresoras = [Impresora(**datos) for datos in config["impresoras"]]
    for impresora in impresoras:
        impresora.iniciar()
    time.sleep(ESPERA_INICIAL)
    enviados: dict[int, tuple[dict | None, float]] = {}
    while True:
        for impresora in impresoras:
            actual, ahora = impresora.reporte(), time.monotonic()
            anterior, cuando = enviados.get(impresora.numero, (None, 0.0))
            if actual is None or not toca_enviar(actual, anterior, ahora - cuando):
                continue
            # Si falla, se marca igual para no insistir cada 5 s; sale en la próxima vuelta normal.
            enviar(config["url"], config["llave"], impresora.numero, actual)
            enviados[impresora.numero] = (actual, ahora)
        time.sleep(REVISAR_SEGUNDOS)


if __name__ == "__main__":
    main()
