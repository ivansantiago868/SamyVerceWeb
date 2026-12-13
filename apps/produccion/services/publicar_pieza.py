"""
services/publicar_pieza.py
Publica en el catálogo una pieza diseñada en local con /pieza-nueva:
crea Pieza + Figura con la cotización real y guarda los renders y el 3MF subidos.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

from django.db import transaction

from apps.produccion.models import FiguraImagen
from apps.produccion.services.importador_modelo import (
    OpcionesCotizacion, ResultadoImportacion, crear_figura_desde_modelo, es_3mf_valido,
)
from apps.produccion.services.makerworld import modelo_manual


@dataclass(frozen=True)
class PiezaLocal:
    nombre: str
    descripcion: str
    categoria: str
    gramos: float
    horas: float


def _guardar_render(figura, archivo, indice: int) -> FiguraImagen:
    """Los renders ya salen con fondo de estudio: no pasan por el procesamiento IA."""
    imagen = FiguraImagen(figura=figura, modo_carrusel=FiguraImagen.NORMAL)
    imagen._skip_ia = True
    extension = (archivo.name.rsplit(".", 1)[-1] or "png").lower()
    imagen.imagen.save(f"render_{indice}.{extension}", archivo, save=False)
    imagen.save()
    return imagen


def publicar_pieza_local(pieza: PiezaLocal, *, empresa, opciones: OpcionesCotizacion,
                         imagenes: list, archivo_3mf) -> ResultadoImportacion:
    """Todo o nada: si falla un render o el 3MF, no queda la figura a medias."""
    contenido_3mf = archivo_3mf.read()
    if not es_3mf_valido(contenido_3mf):
        raise ValueError("El archivo 3MF no es válido.")
    archivo_3mf.seek(0)

    modelo = replace(
        modelo_manual(pieza.nombre, pieza.gramos, pieza.horas),
        descripcion=pieza.descripcion,
        categorias=(pieza.categoria,) if pieza.categoria else (),
    )
    with transaction.atomic():
        resultado = crear_figura_desde_modelo(
            modelo, empresa=empresa, opciones=opciones,
            descargar_imagenes=False, archivo_3mf_subido=archivo_3mf,
        )
        for indice, archivo in enumerate(imagenes):
            _guardar_render(resultado.figura, archivo, indice)
    return resultado
