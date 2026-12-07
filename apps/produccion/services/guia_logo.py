"""
services/guia_logo.py
Logo de la empresa para el sticker de guía de envío.

El navegador no puede leer los píxeles de una imagen de otro dominio (Google Drive)
para pasarla a blanco y negro, así que el servidor la descarga, la achica y la
entrega como data URI PNG embebida en la página.
"""
from __future__ import annotations

import base64
import io
import logging

import requests
from PIL import Image, ImageOps

from apps.produccion.models import Empresa

logger = logging.getLogger(__name__)

MAX_ANCHO_LOGO_PX = 480   # 60 mm a 203 dpi: de sobra para el sticker
MAX_ALTO_LOGO_PX = 240
MAX_BYTES_LOGO = 5 * 1024 * 1024
TIMEOUT_DESCARGA_S = 10


def _bytes_logo(empresa: Empresa) -> bytes:
    """Lee el archivo del logo desde el almacenamiento (local o Drive)."""
    try:
        with empresa.logo.open("rb") as archivo:
            return archivo.read(MAX_BYTES_LOGO + 1)
    except Exception:
        url = empresa.logo.url
        if not url.startswith(("http://", "https://")):
            raise
        respuesta = requests.get(url, timeout=TIMEOUT_DESCARGA_S)
        respuesta.raise_for_status()
        return respuesta.content


def _a_png_gris(datos: bytes) -> bytes:
    with Image.open(io.BytesIO(datos)) as original:
        imagen = ImageOps.exif_transpose(original)
        if imagen.mode in ("RGBA", "LA", "P"):
            imagen = imagen.convert("RGBA")
            fondo = Image.new("RGBA", imagen.size, (255, 255, 255, 255))
            imagen = Image.alpha_composite(fondo, imagen)
        imagen = imagen.convert("L")
        imagen.thumbnail((MAX_ANCHO_LOGO_PX, MAX_ALTO_LOGO_PX))
        salida = io.BytesIO()
        imagen.save(salida, format="PNG", optimize=True)
        return salida.getvalue()


def logo_data_uri(empresa: Empresa | None) -> str:
    """Logo de la empresa como data URI PNG en escala de grises, o "" si no hay o falla."""
    if empresa is None or not empresa.logo:
        return ""
    try:
        datos = _bytes_logo(empresa)
        if len(datos) > MAX_BYTES_LOGO:
            logger.warning("Logo de la empresa %s demasiado grande para la guía", empresa.pk)
            return ""
        png = _a_png_gris(datos)
    except Exception:
        logger.exception("No se pudo preparar el logo de la empresa %s para la guía", empresa.pk)
        return ""
    return "data:image/png;base64," + base64.b64encode(png).decode("ascii")
