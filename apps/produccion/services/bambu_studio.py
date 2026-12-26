"""
Enlace que abre un 3MF en Bambu Studio (Mac).

Bambu Studio parte el enlace en "&name=": lo de antes es la descarga y lo de
después el nombre con que guarda el archivo, que debe terminar en ".3mf".
"""
from dataclasses import dataclass
from pathlib import PurePosixPath
from urllib.parse import quote

from django.utils.text import slugify

from apps.produccion.models import Figura, FiguraArchivo3MF, Pedido

ESQUEMA_MAC = "bambustudioopen://"
EXTENSION = ".3mf"
MAX_NOMBRE = 80
ESTADOS_POR_IMPRIMIR = (Pedido.Estado.PENDIENTE, Pedido.Estado.EN_COLA, Pedido.Estado.IMPRIMIENDO)


@dataclass(frozen=True)
class ArchivoParaImprimir:
    nombre: str
    enlace: str


def enlace_bambu_studio(url: str, nombre: str) -> str:
    base = slugify(PurePosixPath(nombre).stem if nombre.lower().endswith(EXTENSION) else nombre)[:MAX_NOMBRE]
    # El separador es "&name=", así que la descarga tiene que llevar ya un "?".
    descarga = url if "?" in url else f"{url}?"
    return ESQUEMA_MAC + quote(f"{descarga}&name={base or 'modelo'}{EXTENSION}", safe="")


def archivos_para_imprimir(pedido: Pedido) -> tuple[ArchivoParaImprimir, ...]:
    """Los 3MF de la figura del pedido, mientras todavía falte imprimirlo."""
    if pedido.figura is None or pedido.estado not in ESTADOS_POR_IMPRIMIR:
        return ()
    return tuple(_para_imprimir(a, pedido.figura) for a in pedido.figura.archivos_3mf.all() if a.descarga_url)


def _para_imprimir(archivo: FiguraArchivo3MF, figura: Figura) -> ArchivoParaImprimir:
    nombre = archivo.nombre or figura.nombre
    return ArchivoParaImprimir(nombre, enlace_bambu_studio(archivo.descarga_url, nombre))
