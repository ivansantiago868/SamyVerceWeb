"""
Publica en samyverce.com una pieza terminada con /pieza-nueva (después del GO #2).

  python3 publicar.py ~/SamyVerce_piezas/<slug> --usuario <usuario> --si-publicar

Lee entrega/ficha.json, sube los renders y el 3MF y deja entrega/publicado.json.
Si publicado.json ya existe, no vuelve a publicar.

La clave se lee del llavero de macOS (nunca se escribe en el chat ni en archivos).
Guardarla una vez, escribiéndola cuando la pida:
  security add-generic-password -s samyverce.com -a <usuario> -w
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import subprocess
import sys
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

BASE = os.environ.get("SAMYVERCE_URL", "https://samyverce.com")
URL_TOKEN = f"{BASE}/api/auth/token/"
URL_PUBLICAR = f"{BASE}/api/v1/importar/pieza-local/"
SERVICIO_LLAVERO = "samyverce.com"
SERVICIO_LLAVE_API = "samyverce.com-pieza-local"   # llave X-Pieza-Local-Key (cuenta "llave")
CUENTA_LLAVE_API = "llave"
TIMEOUT_SEGUNDOS = 120
CAMPOS_FICHA = ("nombre", "gramos", "horas", "imagenes", "archivo_3mf")


def leer_ficha(carpeta: Path) -> dict:
    ruta = carpeta / "entrega" / "ficha.json"
    ficha = json.loads(ruta.read_text())
    faltantes = [c for c in CAMPOS_FICHA if not ficha.get(c)]
    if faltantes:
        raise ValueError(f"A {ruta} le faltan: {', '.join(faltantes)}")
    archivos = [carpeta / p for p in (*ficha["imagenes"], ficha["archivo_3mf"])]
    no_existen = [str(a) for a in archivos if not a.is_file()]
    if no_existen:
        raise FileNotFoundError(f"No existen: {', '.join(no_existen)}")
    return ficha


def clave_del_llavero(usuario: str) -> str:
    resultado = subprocess.run(
        ["security", "find-generic-password", "-s", SERVICIO_LLAVERO, "-a", usuario, "-w"],
        capture_output=True, text=True,
    )
    if resultado.returncode != 0:
        raise RuntimeError(
            f"No hay clave de '{usuario}' en el llavero. Guárdala una vez con:\n"
            f"  security add-generic-password -s {SERVICIO_LLAVERO} -a {usuario} -w"
        )
    return resultado.stdout.rstrip("\n")


def llave_api_del_llavero() -> str | None:
    """Llave del endpoint de publicación, si está guardada. Nunca se imprime."""
    resultado = subprocess.run(
        ["security", "find-generic-password", "-s", SERVICIO_LLAVE_API, "-a", CUENTA_LLAVE_API, "-w"],
        capture_output=True, text=True,
    )
    llave = resultado.stdout.strip()
    return llave if resultado.returncode == 0 and llave else None


def encabezado_autenticacion(usuario: str | None) -> dict:
    """Prefiere la llave de API; si no hay, inicia sesión con usuario y clave del llavero."""
    llave = llave_api_del_llavero()
    if llave:
        return {"X-Pieza-Local-Key": llave}
    if not usuario:
        raise RuntimeError("No hay llave de API en el llavero; pasa --usuario para usar usuario y clave.")
    return {"Authorization": f"Bearer {obtener_token(usuario, clave_del_llavero(usuario))}"}


def obtener_token(usuario: str, clave: str) -> str:
    cuerpo = json.dumps({"username": usuario, "password": clave}).encode()
    peticion = urllib.request.Request(URL_TOKEN, data=cuerpo, method="POST",
                                      headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(peticion, timeout=TIMEOUT_SEGUNDOS) as respuesta:
            return json.load(respuesta)["access"]
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"No se pudo iniciar sesión (HTTP {e.code}). Revisa usuario y clave.") from e


def armar_multipart(campos: dict, archivos: list[tuple[str, Path]]) -> tuple[bytes, str]:
    """Cuerpo multipart/form-data con la librería estándar."""
    limite = uuid.uuid4().hex
    partes: list[bytes] = []
    for nombre, valor in campos.items():
        partes.append(
            f'--{limite}\r\nContent-Disposition: form-data; name="{nombre}"\r\n\r\n{valor}\r\n'.encode()
        )
    for nombre, ruta in archivos:
        tipo = mimetypes.guess_type(ruta.name)[0] or "application/octet-stream"
        cabecera = (f'--{limite}\r\nContent-Disposition: form-data; name="{nombre}"; '
                    f'filename="{ruta.name}"\r\nContent-Type: {tipo}\r\n\r\n').encode()
        partes.append(cabecera + ruta.read_bytes() + b"\r\n")
    partes.append(f"--{limite}--\r\n".encode())
    return b"".join(partes), f"multipart/form-data; boundary={limite}"


def campos_de_ficha(ficha: dict, insumo_id: int | None, impresora_id: int | None) -> dict:
    campos = {
        "nombre": ficha["nombre"],
        "descripcion": ficha.get("descripcion", ""),
        "categoria": ficha.get("categoria", ""),
        "gramos": ficha["gramos"],
        "horas": ficha["horas"],
        "tiempo_postproceso_horas": ficha.get("postproceso_horas", 0),
        "empaques": ficha.get("empaques", 0),
    }
    if insumo_id is not None:
        campos["insumo_id"] = insumo_id
    if impresora_id is not None:
        campos["impresora_id"] = impresora_id
    return campos


def publicar(carpeta: Path, *, usuario: str | None, insumo_id: int | None, impresora_id: int | None) -> dict:
    destino = carpeta / "entrega" / "publicado.json"
    if destino.exists():
        raise RuntimeError(f"Ya se publicó: {destino.read_text()}")
    ficha = leer_ficha(carpeta)
    autenticacion = encabezado_autenticacion(usuario)

    archivos = [("imagenes", carpeta / p) for p in ficha["imagenes"]]
    archivos.append(("archivo_3mf", carpeta / ficha["archivo_3mf"]))
    cuerpo, tipo = armar_multipart(campos_de_ficha(ficha, insumo_id, impresora_id), archivos)
    peticion = urllib.request.Request(URL_PUBLICAR, data=cuerpo, method="POST", headers={
        "Content-Type": tipo, **autenticacion,
    })
    try:
        with urllib.request.urlopen(peticion, timeout=TIMEOUT_SEGUNDOS) as respuesta:
            resultado = json.load(respuesta)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"samyverce.com respondió {e.code}: {e.read().decode()[:500]}") from e

    publicado = {**resultado, "publicado_en": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    destino.write_text(json.dumps(publicado, indent=2, ensure_ascii=False))
    return publicado


def main() -> int:
    parser = argparse.ArgumentParser(description="Publica una pieza de /pieza-nueva en samyverce.com.")
    parser.add_argument("carpeta", type=Path, help="Carpeta de la pieza (~/SamyVerce_piezas/<slug>)")
    parser.add_argument("--usuario", default=os.environ.get("SAMYVERCE_USUARIO"), help="Usuario de samyverce.com")
    parser.add_argument("--insumo-id", type=int, help="Rollo del inventario para el costo real")
    parser.add_argument("--impresora-id", type=int, help="Impresora del inventario")
    parser.add_argument("--si-publicar", action="store_true", help="Confirma que hubo GO #2")
    args = parser.parse_args()

    if not args.si_publicar:
        print("Falta --si-publicar: solo se publica después del GO #2.", file=sys.stderr)
        return 2
    try:
        publicado = publicar(args.carpeta.expanduser().resolve(), usuario=args.usuario,
                             insumo_id=args.insumo_id, impresora_id=args.impresora_id)
    except (OSError, ValueError, RuntimeError, KeyError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    print(f"Publicada: figura #{publicado['figura_id']}, precio ${publicado['precio_venta']:,}".replace(",", "."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
