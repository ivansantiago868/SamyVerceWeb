"""Impresoras en vivo del panel del taller (/taller/impresoras/)."""
from django.shortcuts import render

from apps.produccion.services.impresoras_en_vivo import tarjetas_de_impresoras
from apps.produccion.views.taller import requiere_permiso


@requiere_permiso("view_impresora")
def impresoras(request):
    return render(request, "taller/impresoras.html",
                  {"pestana": "impresoras", "impresoras": tarjetas_de_impresoras(request.user)})


@requiere_permiso("view_impresora")
def tarjetas(request):
    """Solo las tarjetas: taller.js las pide cada pocos segundos."""
    return render(request, "taller/_impresoras.html", {"impresoras": tarjetas_de_impresoras(request.user)})
