"""
services/marketplace.py
Ficha lista para copiar y pegar al publicar una figura en Facebook Marketplace.

Marketplace no tiene API para vendedores comunes, así que la publicación es
manual: aquí se arma el texto, el precio y las fotos con el mismo criterio
del catálogo público (fotos según "Mostrar en carrusel", precio de venta).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.produccion.models import Figura
from apps.produccion.serializers.figura import _imagenes_aplanadas

MAX_FOTOS = 10          # Marketplace admite hasta 10 fotos por publicación
MAX_TITULO = 100
ESTADO_NUEVO = "Nuevo"


@dataclass(frozen=True)
class FichaMarketplace:
    titulo: str
    precio: int
    estado: str
    categoria: str
    descripcion: str
    link: str
    fotos: tuple[str, ...]


def _descripcion(figura: Figura, link: str) -> str:
    partes = [figura.descripcion.strip() or figura.nombre]
    colores = [c.nombre for c in figura.colores.all()]
    if colores:
        partes.append(f"Colores disponibles: {', '.join(colores)}")
    partes.append(f"Más fotos y pedidos: {link}")
    return "\n\n".join(partes)


def ficha_marketplace(figura: Figura, url_absoluta: Callable[[str], str]) -> FichaMarketplace:
    """Arma la ficha; `url_absoluta` convierte rutas relativas en URLs completas."""
    link = url_absoluta(f"/?figura={figura.pk}")
    fotos = tuple(url_absoluta(i["imagen"]) for i in _imagenes_aplanadas(figura, None))
    categoria = next((c.nombre for c in figura.categorias.all()), "")
    return FichaMarketplace(
        titulo=figura.nombre[:MAX_TITULO],
        precio=round(figura.precio_total),
        estado=ESTADO_NUEVO,
        categoria=categoria,
        descripcion=_descripcion(figura, link),
        link=link,
        fotos=fotos[:MAX_FOTOS],
    )


# Acepta el link de la publicación tal como lo da Facebook (con o sin "www."/"m.",
# con o sin parámetros) y lo guarda limpio: https://www.facebook.com/marketplace/item/<id>/
PATRON_PUBLICACION = re.compile(
    r"^https?://(?:www\.|m\.|web\.)?facebook\.com/marketplace/item/(\d+)", re.IGNORECASE,
)
URL_PUBLICACION = "https://www.facebook.com/marketplace/item/{}/"


def normalizar_url_publicacion(url: str) -> str:
    """Devuelve el link limpio, "" si viene vacío, o lanza ValidationError."""
    url = (url or "").strip()
    if not url:
        return ""
    coincidencia = PATRON_PUBLICACION.match(url)
    if not coincidencia:
        raise ValidationError(
            "Pega el link de la publicación de Marketplace "
            "(https://www.facebook.com/marketplace/item/…)."
        )
    return URL_PUBLICACION.format(coincidencia.group(1))


def registrar_publicacion(figura: Figura, url: str) -> Figura:
    """
    Guarda (o borra, si url viene vacío) la publicación de Marketplace de la figura.
    La fecha de publicación se conserva si solo se corrige el link.
    """
    url_limpia = normalizar_url_publicacion(url)
    if not url_limpia:
        publicado_en = None
    else:
        publicado_en = figura.marketplace_publicado_en or timezone.now()
    Figura.objects.filter(pk=figura.pk).update(
        marketplace_url=url_limpia, marketplace_publicado_en=publicado_en,
    )
    return Figura.objects.get(pk=figura.pk)
