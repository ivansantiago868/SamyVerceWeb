"""
services/importador_modelo.py
Crea Pieza + Figura a partir de un ModeloImportado (MakerWorld o manual),
reutilizando la lógica de costos de services/cotizador.py.

Las descargas (imágenes y 3MF) pueden ir en segundo plano para no superar el
timeout de gunicorn (120 s) cuando se suben muchos archivos a Google Drive.
"""
from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field

import requests
from django.core.files.base import ContentFile
from django.db import close_old_connections, transaction

from apps.produccion.models import (
    CategoriaFigura, EtiquetaFigura, Figura, FiguraArchivo3MF, FiguraImagen, FiguraPieza,
    InventarioPieza,
)
from apps.produccion.services.cotizador import ResultadoCotizacion, cotizar
from apps.produccion.services.makerworld import (
    ArchivoRemoto, ModeloImportado, url_descarga_permitida, url_referencia,
)

logger = logging.getLogger(__name__)

CAMPOS_COSTO = (
    "costo_material", "costo_energia", "costo_tiempo", "subtotal_produccion",
    "amortizacion_fallos", "depreciacion_pieza", "mantenimiento_preventivo",
    "costo_total_real", "precio_venta_sugerido",
)
TIMEOUT_DESCARGA_SEG = 30
MAX_REDIRECCIONES = 3
MAX_BYTES_IMAGEN = 10 * 1024 * 1024
MAX_BYTES_3MF = 150 * 1024 * 1024
FIRMA_ZIP = b"PK\x03\x04"  # un .3mf es un ZIP
# El formato se reconoce por los primeros bytes del archivo y no por el
# Content-Type: el CDN de MakerWorld responde "application/octet-stream".
FIRMAS_IMAGEN = (
    (b"\x89PNG\r\n\x1a\n", "png"),
    (b"\xff\xd8\xff", "jpg"),
    (b"GIF87a", "gif"),
    (b"GIF89a", "gif"),
)


def extension_imagen(contenido: bytes) -> str | None:
    """Extensión según la firma del archivo, o None si no es una imagen admitida."""
    if contenido[:4] == b"RIFF" and contenido[8:12] == b"WEBP":
        return "webp"
    return next((ext for firma, ext in FIRMAS_IMAGEN if contenido.startswith(firma)), None)


class ModeloDuplicadoError(ValueError):
    """El modelo/perfil ya fue importado para esta empresa."""

    def __init__(self, pieza: InventarioPieza):
        self.pieza = pieza
        super().__init__(f"Este modelo ya fue importado como la pieza «{pieza.nombre}» (#{pieza.pk}).")


@dataclass(frozen=True)
class OpcionesCotizacion:
    variables: object
    impresora: object = None
    insumo: object = None
    postproceso_horas: float = 0.0
    empaques: float = 0.0


@dataclass(frozen=True)
class ResultadoDescargas:
    imagenes_creadas: int = 0
    archivos_3mf_creados: int = 0
    errores: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class ResultadoImportacion:
    figura: Figura
    pieza: InventarioPieza
    cotizacion: ResultadoCotizacion
    descargas: ResultadoDescargas = field(default_factory=ResultadoDescargas)
    descargas_en_segundo_plano: bool = False


def cotizar_modelo(modelo: ModeloImportado, opciones: OpcionesCotizacion) -> ResultadoCotizacion:
    return cotizar(
        nombre_pieza=modelo.titulo,
        peso_gramos=modelo.gramos,
        tiempo_impresion_horas=modelo.tiempo_horas,
        tiempo_postproceso_horas=opciones.postproceso_horas,
        costo_empaque_override=opciones.empaques,
        variables=opciones.variables,
        impresora=opciones.impresora,
        insumo=opciones.insumo,
    )


def buscar_duplicado(modelo: ModeloImportado, empresa) -> InventarioPieza | None:
    url_ref = url_referencia(modelo)
    if not url_ref:
        return None
    return InventarioPieza.objects.filter(empresa=empresa, url_referencia=url_ref).first()


def _obtener_o_crear(modelo_cls, empresa, nombre: str):
    existente = modelo_cls.objects.filter(empresa=empresa, nombre__iexact=nombre).first()
    return existente or modelo_cls.objects.create(empresa=empresa, nombre=nombre)


@transaction.atomic
def _crear_registros(modelo: ModeloImportado, empresa, opciones: OpcionesCotizacion,
                     cotizacion: ResultadoCotizacion) -> tuple[Figura, InventarioPieza]:
    pieza = InventarioPieza.objects.create(
        empresa=empresa,
        nombre=modelo.titulo,
        peso_gramos=modelo.gramos,
        tiempo_impresion_horas=modelo.tiempo_horas,
        tiempo_postproceso_horas=opciones.postproceso_horas,
        costo_empaque=cotizacion.costo_empaque_final,
        url_referencia=url_referencia(modelo) or None,
        **{campo: getattr(cotizacion, campo) for campo in CAMPOS_COSTO},
    )
    figura = Figura.objects.create(empresa=empresa, nombre=modelo.titulo,
                                   descripcion=modelo.descripcion)
    FiguraPieza.objects.create(figura=figura, pieza=pieza, insumo=opciones.insumo, cantidad=1)
    figura.categorias.set([_obtener_o_crear(CategoriaFigura, empresa, n) for n in modelo.categorias])
    figura.etiquetas.set([_obtener_o_crear(EtiquetaFigura, empresa, n) for n in modelo.tags])
    return figura, pieza


def crear_figura_desde_modelo(modelo: ModeloImportado, *, empresa, opciones: OpcionesCotizacion,
                              descargar_imagenes: bool = True, procesar_ia: bool = False,
                              archivo_3mf_subido=None,
                              en_segundo_plano: bool = False) -> ResultadoImportacion:
    """Cotiza, crea Pieza + Figura (transacción) y luego guarda imágenes y 3MF."""
    duplicado = buscar_duplicado(modelo, empresa)
    if duplicado:
        raise ModeloDuplicadoError(duplicado)

    cotizacion = cotizar_modelo(modelo, opciones)
    figura, pieza = _crear_registros(modelo, empresa, opciones, cotizacion)

    if archivo_3mf_subido is not None:
        # El archivo ya viene en el request: se guarda de inmediato.
        guardar_archivo_3mf(figura, archivo_3mf_subido.read(), archivo_3mf_subido.name)

    imagenes = modelo.imagenes if descargar_imagenes else ()
    remoto = modelo.archivo_3mf if archivo_3mf_subido is None else None
    if not imagenes and remoto is None:
        return ResultadoImportacion(figura, pieza, cotizacion)

    if en_segundo_plano:
        hilo = threading.Thread(
            target=_descargar_en_hilo, args=(figura.pk, imagenes, remoto, procesar_ia), daemon=True,
        )
        hilo.start()
        return ResultadoImportacion(figura, pieza, cotizacion, descargas_en_segundo_plano=True)

    descargas = descargar_adjuntos(figura, imagenes, remoto, procesar_ia)
    return ResultadoImportacion(figura, pieza, cotizacion, descargas)


# ── Descargas ─────────────────────────────────────────────────────

def _descargar(url: str, max_bytes: int) -> tuple[bytes, str]:
    """Descarga siguiendo redirecciones solo hacia dominios permitidos."""
    actual = url
    for _ in range(MAX_REDIRECCIONES + 1):
        if not url_descarga_permitida(actual):
            raise ValueError("dominio no permitido")
        resp = requests.get(actual, timeout=TIMEOUT_DESCARGA_SEG, allow_redirects=False, stream=True)
        if resp.status_code in (301, 302, 303, 307, 308) and resp.headers.get("Location"):
            actual = requests.compat.urljoin(actual, resp.headers["Location"])
            continue
        resp.raise_for_status()
        contenido = resp.raw.read(max_bytes + 1, decode_content=True)
        if len(contenido) > max_bytes:
            raise ValueError(f"el archivo supera {max_bytes // (1024 * 1024)} MB")
        tipo = resp.headers.get("Content-Type", "").split(";")[0].strip().lower()
        return contenido, tipo
    raise ValueError("demasiadas redirecciones")


def _descargar_imagen(url: str) -> tuple[bytes, str]:
    contenido, tipo = _descargar(url, MAX_BYTES_IMAGEN)
    extension = extension_imagen(contenido)
    if not extension:
        raise ValueError(f"el archivo no es una imagen PNG, JPG, WEBP o GIF ({tipo or 'sin tipo'})")
    return contenido, extension


def es_3mf_valido(contenido: bytes) -> bool:
    return contenido.startswith(FIRMA_ZIP)


def guardar_archivo_3mf(figura: Figura, contenido: bytes, nombre: str) -> FiguraArchivo3MF:
    """Guarda un 3MF (subido o descargado) validando que sea un ZIP."""
    if not es_3mf_valido(contenido):
        raise ValueError("el archivo no es un 3MF válido")
    nombre = (nombre or "modelo.3mf").strip()[:150]
    registro = FiguraArchivo3MF(figura=figura, nombre=nombre)
    registro.archivo.save(nombre, ContentFile(contenido), save=False)
    registro.save()
    return registro


def descargar_adjuntos(figura: Figura, imagenes: tuple[str, ...],
                       archivo_3mf: ArchivoRemoto | None,
                       procesar_ia: bool = False) -> ResultadoDescargas:
    creadas, archivos, errores, fallidas = 0, 0, [], []
    if archivo_3mf is not None:
        try:
            contenido, _tipo = _descargar(archivo_3mf.url, MAX_BYTES_3MF)
            guardar_archivo_3mf(figura, contenido, archivo_3mf.nombre)
            archivos = 1
        except Exception as exc:  # un 3MF fallido no debe tumbar la importación
            logger.warning("No se pudo importar el 3MF de la figura %s: %s", figura.pk, exc)
            errores.append(f"Archivo 3MF: {exc}")
    for indice, url in enumerate(imagenes):
        try:
            contenido, extension = _descargar_imagen(url)
            imagen = FiguraImagen(figura=figura)
            imagen._skip_ia = not procesar_ia
            imagen.imagen.save(f"importada_{indice}.{extension}", ContentFile(contenido), save=False)
            imagen.save()
            creadas += 1
        except Exception as exc:  # una imagen fallida no debe tumbar la importación
            logger.warning("No se pudo importar la imagen %s de la figura %s: %s", url, figura.pk, exc)
            errores.append(f"Imagen {indice + 1}: {exc}")
            fallidas.append(url)
    if imagenes:
        # Lo que falló queda guardado para reintentarlo con el botón de la ficha.
        Figura.objects.filter(pk=figura.pk).update(imagenes_pendientes=fallidas)
    return ResultadoDescargas(creadas, archivos, tuple(errores))


def reintentar_imagenes_pendientes(figura: Figura, en_segundo_plano: bool = False) -> ResultadoDescargas:
    """Vuelve a descargar las imágenes que fallaron al importar la figura."""
    pendientes = tuple(Figura.objects.values_list("imagenes_pendientes", flat=True).get(pk=figura.pk))
    if not pendientes:
        return ResultadoDescargas()
    if en_segundo_plano:
        threading.Thread(
            target=_descargar_en_hilo, args=(figura.pk, pendientes, None, False), daemon=True,
        ).start()
        return ResultadoDescargas()
    return descargar_adjuntos(figura, pendientes, None)


def _descargar_en_hilo(figura_pk: int, imagenes: tuple[str, ...],
                       archivo_3mf: ArchivoRemoto | None, procesar_ia: bool) -> None:
    close_old_connections()
    try:
        figura = Figura.objects.get(pk=figura_pk)
        resultado = descargar_adjuntos(figura, imagenes, archivo_3mf, procesar_ia)
        logger.info("Figura %s: %s imágenes y %s 3MF importados (%s errores)", figura_pk,
                    resultado.imagenes_creadas, resultado.archivos_3mf_creados, len(resultado.errores))
    except Exception as exc:
        logger.error("Error importando adjuntos de la figura %s: %s", figura_pk, exc)
    finally:
        close_old_connections()
