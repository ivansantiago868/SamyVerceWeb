"""
views/feed_meta.py
Feed CSV del catálogo público para Meta (Commerce Manager de Facebook / Instagram).

Meta lee esta URL de forma programada y crea/actualiza los productos del
catálogo. Solo expone lo que ya muestra el catálogo público: nombre,
descripción, precio de venta, fotos y categoría (nunca costos).
Figuras sin foto o sin precio se omiten porque Meta las rechaza.
"""
import csv

from django.http import HttpResponse

from apps.produccion.models import Figura
from apps.produccion.serializers.figura import _imagenes_aplanadas

COLUMNAS = ["id", "title", "description", "availability", "condition", "price",
            "link", "image_link", "brand", "additional_image_link", "product_type"]
MONEDA = "COP"
MAX_TITULO = 150
MAX_DESCRIPCION = 9999
MAX_IMAGENES_EXTRA = 20


def _precio(figura: Figura) -> int:
    """Mismo cálculo que Figura.precio_total, usando las piezas ya precargadas."""
    return round(sum(fp.subtotal_precio for fp in figura.figura_piezas.all()))


def _fila(figura: Figura, request) -> dict | None:
    imagenes = [i["imagen"] for i in _imagenes_aplanadas(figura, request)]
    precio = _precio(figura)
    if not imagenes or precio <= 0:
        return None
    categorias = [c.nombre for c in figura.categorias.all()]
    return {
        "id": figura.pk,
        "title": figura.nombre[:MAX_TITULO],
        "description": (figura.descripcion.strip() or figura.nombre)[:MAX_DESCRIPCION],
        "availability": "in stock",
        "condition": "new",
        "price": f"{precio} {MONEDA}",
        "link": request.build_absolute_uri(f"/?figura={figura.pk}"),
        "image_link": imagenes[0],
        "brand": figura.empresa.nombre if figura.empresa else "",
        "additional_image_link": ",".join(imagenes[1:1 + MAX_IMAGENES_EXTRA]),
        "product_type": categorias[0] if categorias else "",
    }


def feed_meta_csv(request):
    figuras = (
        Figura.objects
        .select_related("empresa")
        .prefetch_related("imagenes", "categorias", "figura_piezas__pieza")
        .order_by("nombre")
    )
    resp = HttpResponse(content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = 'inline; filename="catalogo_meta.csv"'
    escritor = csv.DictWriter(resp, fieldnames=COLUMNAS)
    escritor.writeheader()
    for figura in figuras:
        fila = _fila(figura, request)
        if fila:
            escritor.writerow(fila)
    return resp
