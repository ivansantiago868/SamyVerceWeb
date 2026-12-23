"""
Guarda los códigos de acceso de las impresoras y comprueba que funcionen.

    python3 configurar.py 172.168.0.90 172.168.0.91

El código se ve en la pantalla de la impresora: Ajustes → Red (WLAN) → Código de acceso.
No hace falta activar "Solo LAN" ni el modo desarrollador.
"""
from __future__ import annotations

import json
import os
import sys
import time
from getpass import getpass

from conexion import Impresora, leer_identidad
from puente import CONFIG

URL = "https://www.samyverce.com"
LLAVE = CONFIG.with_name("llave")
ESPERA = 20


def probar(datos: dict) -> bool:
    impresora = Impresora(**datos)
    impresora.iniciar()
    try:
        for _ in range(ESPERA):
            time.sleep(1)
            visto = impresora.reporte()
            if impresora.rechazada:
                print("  ✗ La impresora no aceptó ese código.")
                return False
            if visto and visto["estado"] != "apagada":
                print(f"  ✓ Conectada: {visto['estado']}, {visto['avance']}%.")
                return True
        print("  ✗ Conectó, pero no mandó su estado." if visto is None else "  ✗ No se pudo conectar.")
        return False
    finally:
        impresora.detener()


def pedir(ip: str) -> dict:
    certificado, serie = leer_identidad(ip)
    print(f"\nImpresora en {ip} (serie termina en {serie[-4:]})")
    while True:
        numero = input("  Número de la impresora en el panel del taller: ").strip()
        codigo = getpass("  Código de acceso (no se ve al escribir): ").strip()
        if not numero.isdigit() or not codigo:
            print("  Faltó el número o el código.")
            continue
        datos = {"numero": int(numero), "ip": ip, "serie": serie, "codigo": codigo, "certificado": certificado}
        if probar(datos):
            return datos


def main() -> None:
    ips = sys.argv[1:]
    if not ips:
        sys.exit(__doc__)
    llave = LLAVE.read_text().strip()
    impresoras = [pedir(ip) for ip in ips]
    grupo = CONFIG.parent.stat().st_gid
    temporal = CONFIG.with_suffix(".tmp")
    descriptor = os.open(temporal, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o640)
    with os.fdopen(descriptor, "w") as archivo:
        json.dump({"url": URL, "llave": llave, "impresoras": impresoras}, archivo)
    os.chown(temporal, -1, grupo)
    temporal.replace(CONFIG)
    print("\nListo. Configuración guardada.")


if __name__ == "__main__":
    main()
