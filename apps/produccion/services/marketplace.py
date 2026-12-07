"""
services/marketplace.py
Ficha lista para copiar y pegar al publicar una figura en Facebook Marketplace.

Marketplace no tiene API para vendedores comunes, así que la publicación es
manual: aquí se arma el texto, el precio y las fotos con el mismo criterio
del catálogo público (fotos según "Mostrar en carrusel", precio de venta).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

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
