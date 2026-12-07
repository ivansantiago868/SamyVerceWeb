"""
views/marketplace_figura.py
Páginas del admin para publicar una figura a mano en Facebook Marketplace:
la ficha para copiar y pegar, y un ZIP con sus fotos listas para subir.
"""
import io
import logging
import zipfile

import requests
from django.http import Http404, HttpResponse
from django.template.response import TemplateResponse

from apps.produccion.services.marketplace import ficha_marketplace

logger = logging.getLogger(__name__)

URL_CREAR_MARKETPLACE = "https://www.facebook.com/marketplace/create/item"
TIMEOUT_FOTO = 15
EXTENSIONES = {"image/png": "png", "image/webp": "webp"}


def ficha_marketplace_view(request, figura, contexto_admin):
    ficha = ficha_marketplace(figura, request.build_absolute_uri)
    return TemplateResponse(request, "admin/produccion/figura/marketplace.html", {
        **contexto_admin,
        "title": f"Publicar en Marketplace — {figura.nombre}",
        "figura": figura,
        "ficha": ficha,
        "url_crear": URL_CREAR_MARKETPLACE,
    })


def _descargar(url):
    """Devuelve (bytes, extensión) de una foto, o None si no se pudo bajar."""
    try:
        resp = requests.get(url, timeout=TIMEOUT_FOTO)
        resp.raise_for_status()
    except requests.RequestException:
        logger.warning("No se pudo descargar la foto %s para Marketplace", url, exc_info=True)
        return None
    tipo = resp.headers.get("Content-Type", "").split(";")[0].strip()
    return resp.content, EXTENSIONES.get(tipo, "jpg")


def fotos_marketplace_zip(request, figura):
    ficha = ficha_marketplace(figura, request.build_absolute_uri)
    descargadas = [d for d in map(_descargar, ficha.fotos) if d]
    if not descargadas:
        raise Http404("Esta figura no tiene fotos para descargar.")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for i, (contenido, ext) in enumerate(descargadas, start=1):
            zf.writestr(f"foto_{i:02d}.{ext}", contenido)

    nombre = "".join(c if c.isalnum() else "_" for c in figura.nombre).lower()
    resp = HttpResponse(buf.getvalue(), content_type="application/zip")
    resp["Content-Disposition"] = f'attachment; filename="{nombre}_marketplace.zip"'
    return resp
