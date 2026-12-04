"""
views/importar_makerworld.py
Vista del admin: /admin/produccion/figura/importar-makerworld/

GET ?d=<base64>  → vista previa con los datos enviados por el marcador + cotización.
GET sin datos    → formulario manual (nombre, URL, gramos, horas).
POST accion=recalcular → recalcula la cotización con las opciones elegidas.
POST accion=crear      → crea Pieza + Figura y redirige a la figura.
"""
from __future__ import annotations

import dataclasses

from django import forms
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render
from django.urls import reverse

from apps.produccion.controllers.cotizador_controller import CotizadorController
from apps.produccion.models import Figura, Impresora, Insumo
from apps.produccion.services.importador_modelo import (
    FIRMA_ZIP, MAX_BYTES_3MF, ModeloDuplicadoError, OpcionesCotizacion, buscar_duplicado,
    cotizar_modelo, crear_figura_desde_modelo, es_3mf_valido,
)
from apps.produccion.services.makerworld import (
    ModeloImportado, construir_bookmarklet, decodificar_payload, modelo_manual, parsear_payload,
)

ACCION_CREAR = "crear"
ACCION_CARGAR = "cargar"
# Las descargas a Google Drive pueden superar el timeout de gunicorn (120 s).
EN_SEGUNDO_PLANO = True
TEMPLATE = "admin/produccion/figura/importar_makerworld.html"


class ImportarModeloForm(forms.Form):
    payload = forms.CharField(widget=forms.HiddenInput, required=False)
    nombre = forms.CharField(max_length=255, label="Nombre de la figura")
    url = forms.URLField(max_length=500, required=False, label="URL de referencia")
    gramos = forms.DecimalField(min_value=0.01, max_digits=10, decimal_places=2, label="Peso (g)")
    horas = forms.DecimalField(min_value=0.01, max_digits=8, decimal_places=2,
                               label="Tiempo de impresión (h)")
    insumo = forms.ModelChoiceField(queryset=Insumo.objects.none(), required=False,
                                    label="Insumo / filamento",
                                    help_text="Vacío = precio del rollo de Variables Fijas.")
    impresora = forms.ModelChoiceField(queryset=Impresora.objects.none(), required=False,
                                       label="Impresora",
                                       help_text="Vacío = valores de Variables Fijas.")
    postproceso_horas = forms.DecimalField(min_value=0, max_digits=8, decimal_places=2,
                                           initial=0, label="Post-proceso (h)")
    empaques = forms.DecimalField(min_value=0, max_digits=6, decimal_places=2, initial=0,
                                  label="Cantidad de empaques")
    archivo_3mf = forms.FileField(
        required=False, label="Archivo 3MF (opcional)",
        help_text="Si el marcador no trajo el 3MF, descárgalo de MakerWorld y súbelo aquí "
                  "justo antes de «Crear» (al recalcular hay que volver a elegirlo).",
        widget=forms.ClearableFileInput(attrs={"accept": ".3mf"}),
    )
    descargar_imagenes = forms.BooleanField(required=False, initial=True,
                                            label="Descargar imágenes del modelo")
    procesar_ia = forms.BooleanField(required=False, initial=False,
                                     label="Procesar imágenes con IA (tiene costo)")
    confirmo_licencia = forms.BooleanField(required=False,
                                           label="Revisé la licencia y puedo vender esta impresión")

    def __init__(self, *args, empresa=None, **kwargs):
        super().__init__(*args, **kwargs)
        insumos = Insumo.objects.select_related("material").order_by("-activo", "producto")
        impresoras = Impresora.objects.filter(activa=True)
        if empresa is not None:
            insumos = insumos.filter(empresa=empresa)
            impresoras = impresoras.filter(empresa=empresa)
        self.fields["insumo"].queryset = insumos
        self.fields["impresora"].queryset = impresoras

    def clean_archivo_3mf(self):
        archivo = self.cleaned_data.get("archivo_3mf")
        if not archivo:
            return None
        if not archivo.name.lower().endswith(".3mf"):
            raise forms.ValidationError("El archivo debe tener extensión .3mf.")
        if archivo.size > MAX_BYTES_3MF:
            raise forms.ValidationError("El archivo 3MF supera 150 MB.")
        cabecera = archivo.read(len(FIRMA_ZIP))
        archivo.seek(0)
        if not es_3mf_valido(cabecera):
            raise forms.ValidationError("El archivo no parece un 3MF válido.")
        return archivo


def _empresa(request):
    if request.user.is_superuser:
        return None
    try:
        return request.user.perfil.empresa
    except Exception:
        return None


def _datos_iniciales(base: ModeloImportado, payload_texto: str) -> dict:
    return {
        "payload": payload_texto,
        "nombre": base.titulo,
        "url": base.url,
        "gramos": base.gramos,
        "horas": base.tiempo_horas,
        "postproceso_horas": 0,
        "empaques": 0,
        "descargar_imagenes": "on",
    }


def _modelo_final(base: ModeloImportado | None, datos: dict) -> ModeloImportado:
    """Aplica al modelo los valores (posiblemente editados) del formulario."""
    if base is None:
        return modelo_manual(datos["nombre"], datos["gramos"], datos["horas"], datos["url"])
    return dataclasses.replace(
        base,
        titulo=datos["nombre"].strip(),
        gramos=round(float(datos["gramos"]), 2),
        tiempo_horas=round(float(datos["horas"]), 2),
    )


def _opciones(datos: dict, variables) -> OpcionesCotizacion:
    return OpcionesCotizacion(
        variables=variables,
        impresora=datos.get("impresora"),
        insumo=datos.get("insumo"),
        postproceso_horas=float(datos.get("postproceso_horas") or 0),
        empaques=float(datos.get("empaques") or 0),
    )


def _cargar_base(payload_texto: str) -> tuple[ModeloImportado | None, str]:
    if not payload_texto:
        return None, ""
    try:
        return parsear_payload(decodificar_payload(payload_texto)), ""
    except ValueError as exc:
        return None, str(exc)


def _crear(request, form, modelo, empresa, opciones):
    datos = form.cleaned_data
    if modelo.licencia and not datos["confirmo_licencia"]:
        form.add_error("confirmo_licencia", "Confirma que revisaste la licencia del modelo.")
        return None
    try:
        resultado = crear_figura_desde_modelo(
            modelo, empresa=empresa, opciones=opciones,
            descargar_imagenes=datos["descargar_imagenes"], procesar_ia=datos["procesar_ia"],
            archivo_3mf_subido=datos.get("archivo_3mf"), en_segundo_plano=EN_SEGUNDO_PLANO,
        )
    except ModeloDuplicadoError as exc:
        form.add_error(None, str(exc))
        return None
    precio = f"{resultado.cotizacion.precio_venta_sugerido:,.0f}".replace(",", ".")
    messages.success(request, f"Figura «{resultado.figura.nombre}» creada con precio sugerido "
                              f"${precio} COP.")
    if resultado.descargas_en_segundo_plano:
        partes = []
        if datos["descargar_imagenes"] and modelo.imagenes:
            partes.append(f"{len(modelo.imagenes)} imagen(es)")
        if modelo.archivo_3mf and not datos.get("archivo_3mf"):
            partes.append("el archivo 3MF")
        messages.info(request, f"Descargando {' y '.join(partes)} en segundo plano: "
                               "recarga esta página en unos segundos para verlos.")
    for error in resultado.descargas.errores:
        messages.warning(request, error)
    if not modelo.archivo_3mf and not datos.get("archivo_3mf"):
        messages.warning(request, "La figura quedó sin archivo 3MF. "
                                  "Puedes agregarlo abajo en «Archivos 3MF de figura».")
    return redirect("admin:produccion_figura_change", resultado.figura.pk)


def importar_makerworld_view(request):
    if not request.user.has_perm("produccion.add_figura"):
        raise PermissionDenied
    empresa = _empresa(request)
    payload_texto = (request.POST.get("payload") if request.method == "POST"
                     else request.GET.get("d", "")) or ""
    base, error_payload = _cargar_base(payload_texto.strip())

    # "cargar" = datos recién llegados del marcador (vía #d=) o pegados: vista previa nueva.
    es_carga = request.method == "POST" and request.POST.get("accion") == ACCION_CARGAR
    if request.method == "POST" and not es_carga:
        form = ImportarModeloForm(request.POST, request.FILES, empresa=empresa)
    elif base:
        form = ImportarModeloForm(_datos_iniciales(base, payload_texto), empresa=empresa)
    else:
        form = ImportarModeloForm(empresa=empresa)

    modelo = cotizacion = duplicado = None
    if form.is_bound and form.is_valid():
        try:
            modelo = _modelo_final(base, form.cleaned_data)
            opciones = _opciones(form.cleaned_data, CotizadorController._get_variables(empresa))
            cotizacion = cotizar_modelo(modelo, opciones)
            duplicado = buscar_duplicado(modelo, empresa)
        except ValueError as exc:
            form.add_error(None, str(exc))
            modelo = None
        if modelo and request.POST.get("accion") == ACCION_CREAR:
            respuesta = _crear(request, form, modelo, empresa, opciones)
            if respuesta:
                return respuesta

    url_vista = request.build_absolute_uri(reverse("admin:figuras_importar_makerworld"))
    contexto = {
        **admin.site.each_context(request),
        "title": "Importar figura desde MakerWorld",
        "opts": Figura._meta,
        "form": form,
        "base": base,
        "modelo": modelo,
        "cotizacion": cotizacion.to_dict() if cotizacion else None,
        "duplicado": duplicado,
        "error_payload": error_payload,
        "bookmarklet": construir_bookmarklet(url_vista),
    }
    return render(request, TEMPLATE, contexto)
