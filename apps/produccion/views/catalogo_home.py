"""
views/catalogo_home.py
Página del catálogo público (dominio raíz) con el logo de la empresa.
El logo del cliente (?cliente= o portal) lo pone el navegador con la API pública.
"""
from django.shortcuts import render

from apps.produccion.services.catalogo_marca import logo_catalogo


def catalogo_home(request):
    return render(request, "catalogo/index.html", {"logo_defecto": logo_catalogo()})
