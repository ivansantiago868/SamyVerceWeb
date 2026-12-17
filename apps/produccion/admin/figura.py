from django import forms
from django.contrib import admin
from django.contrib.admin.views.autocomplete import AutocompleteJsonView
from django.contrib.admin.widgets import AutocompleteSelect
from django.core.exceptions import PermissionDenied
from django.db.models import Sum
from django.contrib import messages
from django.http import HttpResponseNotAllowed, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import path, reverse
from django.utils.html import format_html, format_html_join, mark_safe
from django.forms.models import BaseInlineFormSet
from apps.produccion.models import CategoriaFigura, EtiquetaFigura, Figura, FiguraImagen, FiguraPieza, FiguraPiezaMaterial, FiguraArchivo3MF, FiguraColor, FiguraTipo, InventarioPieza
from apps.produccion.admin.mixins import EmpresaMixin, DragDropImageWidget, DragDropFileWidget


class FiguraAutocompleteJsonView(AutocompleteJsonView):
    """Agrega la miniatura (primera imagen del carrusel) a cada resultado del autocomplete."""

    def serialize_result(self, obj, to_field_name):
        result = super().serialize_result(obj, to_field_name)
        result["img"] = obj.primera_imagen_url
        return result


class InsumoColorTipoAutocompleteJsonView(AutocompleteJsonView):
    """Muestra "Color — Tipo de material" en vez del producto/CUUI: el descuento de
    stock se hace por color+tipo (contra el insumo marcado como activo), no por lote.
    Solo ofrece insumos con stock disponible, agrupados por tipo de material, con
    una sola entrada por combinación tipo+color (aunque existan varios lotes)."""

    def get_queryset(self):
        return super().get_queryset().filter(cantidad_final__gt=0).order_by("-activo", "-cantidad_final")

    def serialize_result(self, obj, to_field_name):
        result = super().serialize_result(obj, to_field_name)
        color = obj.color or "Sin color"
        tipo = obj.material.tipo.nombre if obj.material_id else "Sin tipo"
        result["text"] = f"{color} — {tipo}"
        return result

    def get(self, request, *args, **kwargs):
        self.term, self.model_admin, self.source_field, to_field_name = self.process_request(request)

        if not self.has_perm(request):
            raise PermissionDenied

        self.object_list = self.get_queryset()
        context = self.get_context_data()

        grupos = {}
        orden = []
        colores_vistos = {}
        for obj in context["object_list"]:
            tipo = obj.material.tipo.nombre if obj.material_id else "Sin tipo"
            color = obj.color or "Sin color"
            if tipo not in grupos:
                grupos[tipo] = []
                orden.append(tipo)
                colores_vistos[tipo] = set()
            if color in colores_vistos[tipo]:
                continue  # ya hay un lote de este tipo+color representando al grupo
            colores_vistos[tipo].add(color)
            grupos[tipo].append(self.serialize_result(obj, to_field_name))

        return JsonResponse({
            "results": [{"text": tipo, "children": grupos[tipo]} for tipo in orden],
            "pagination": {"more": context["page_obj"].has_next()},
        })


class InsumoColorTipoAutocompleteSelect(AutocompleteSelect):
    def get_url(self):
        return reverse("admin:figura_insumo_color_tipo_autocomplete")


@admin.register(CategoriaFigura)
class CategoriaFiguraAdmin(EmpresaMixin, admin.ModelAdmin):
    grupos_empresa = {"Maker"}
    list_display   = ("nombre",)
    search_fields  = ("nombre",)


@admin.register(EtiquetaFigura)
class EtiquetaFiguraAdmin(EmpresaMixin, admin.ModelAdmin):
    grupos_empresa = {"Maker"}
    list_display   = ("nombre",)
    search_fields  = ("nombre",)


class FiguraImagenInlineForm(forms.ModelForm):
    procesar_con_ia = forms.BooleanField(
        required=False,
        initial=True,
        label="Procesar con IA",
        widget=forms.CheckboxInput(attrs={"title": "Marcar para generar imagen IA automáticamente"}),
    )

    class Meta:
        model   = FiguraImagen
        fields  = ("imagen", "orden", "modo_carrusel")
        widgets = {"imagen": DragDropImageWidget()}


class FiguraImagenInline(admin.TabularInline):
    model           = FiguraImagen
    form            = FiguraImagenInlineForm
    extra           = 1
    fields          = ("imagen", "orden", "procesar_con_ia", "modo_carrusel", "preview_ia")
    readonly_fields = ("preview_ia",)

    @admin.display(description="Vista IA")
    def preview_ia(self, obj):
        if obj.imagen_procesada:
            return format_html(
                '<img src="{}" style="height:72px;border-radius:6px;'
                'object-fit:cover;box-shadow:0 1px 4px rgba(0,0,0,.2)">',
                obj.imagen_procesada.url,
            )
        if getattr(obj, "ia_error", ""):
            return format_html(
                '<span style="color:#c0392b;font-size:11px" title="{}">✗ {}</span>',
                obj.ia_error, obj.ia_error,
            )
        return format_html('<span style="color:#aaa;font-size:11px">⏳ procesando…</span>')


class FiguraArchivo3MFInlineForm(forms.ModelForm):
    class Meta:
        model   = FiguraArchivo3MF
        fields  = ("archivo", "nombre", "orden")
        widgets = {"archivo": DragDropFileWidget()}


class FiguraArchivo3MFInline(admin.TabularInline):
    model  = FiguraArchivo3MF
    form   = FiguraArchivo3MFInlineForm
    extra  = 1
    fields = ("archivo", "nombre", "orden")
    verbose_name_plural = "Archivos 3MF"


class FiguraColorInlineForm(forms.ModelForm):
    # Declarado explícito (no solo en Meta.widgets) para fijar `initial`: un
    # <input type="color"> nunca se envía vacío (el navegador manda "#000000"
    # por defecto), así que sin este initial coincidiendo, Django considera
    # "modificada" cualquier fila extra en blanco y exige nombre/imagen.
    color_hex = forms.CharField(
        required=False,
        initial="#000000",
        widget=forms.TextInput(attrs={"type": "color", "style": "width:52px;height:32px;padding:2px"}),
    )

    class Meta:
        model   = FiguraColor
        fields  = ("nombre", "color_hex", "imagen", "orden")
        widgets = {"imagen": DragDropImageWidget()}


class FiguraColorInline(admin.TabularInline):
    model           = FiguraColor
    form            = FiguraColorInlineForm
    extra           = 1
    fields          = ("nombre", "color_hex", "imagen", "orden", "preview")
    readonly_fields = ("preview",)
    verbose_name_plural = "Colores disponibles"

    @admin.display(description="Vista previa")
    def preview(self, obj):
        if obj.pk and obj.imagen:
            return format_html(
                '<img src="{}" style="height:56px;border-radius:6px;'
                'object-fit:cover;box-shadow:0 1px 4px rgba(0,0,0,.2)">',
                obj.imagen.url,
            )
        return format_html('<span style="color:#aaa;font-size:11px">—</span>')


class FiguraTipoInlineForm(forms.ModelForm):
    class Meta:
        model   = FiguraTipo
        fields  = ("nombre", "descripcion", "imagen", "orden")
        widgets = {"imagen": DragDropImageWidget()}


class FiguraTipoInline(admin.TabularInline):
    model           = FiguraTipo
    form            = FiguraTipoInlineForm
    extra           = 1
    fields          = ("nombre", "descripcion", "imagen", "orden", "preview")
    readonly_fields = ("preview",)
    verbose_name_plural = "Tipos / variantes (ej. \"Para NES\", \"Para Super Nintendo\")"

    @admin.display(description="Vista previa")
    def preview(self, obj):
        if obj.pk and obj.imagen:
            return format_html(
                '<img src="{}" style="height:56px;border-radius:6px;'
                'object-fit:cover;box-shadow:0 1px 4px rgba(0,0,0,.2)">',
                obj.imagen.url,
            )
        return format_html('<span style="color:#aaa;font-size:11px">—</span>')


class FiguraPiezaInlineForm(forms.ModelForm):
    """Permite corregir el nombre de la pieza sin salir de la figura."""
    puede_renombrar = False  # lo fija FiguraPiezaInline.get_formset según los permisos

    nombre_pieza = forms.CharField(
        required=False, max_length=255, label="Nombre de la pieza",
        widget=forms.TextInput(attrs={"style": "width:260px"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        campo = self.fields["nombre_pieza"]
        if self.instance.pk:
            self.initial = {**self.initial, "nombre_pieza": self.instance.pieza.nombre}
            campo.disabled = not self.puede_renombrar
            return
        campo.disabled = True
        campo.widget.attrs["placeholder"] = "Guarda la pieza para editar su nombre"

    def clean(self):
        datos = super().clean()
        if self._cambio_solo_el_nombre() and not datos.get("nombre_pieza"):
            self.add_error("nombre_pieza", "El nombre de la pieza no puede quedar vacío.")
        return datos

    def _cambio_solo_el_nombre(self) -> bool:
        """Si en la misma fila se eligió otra pieza, el nombre escrito era de la anterior."""
        return "nombre_pieza" in self.changed_data and "pieza" not in self.changed_data

    @property
    def nuevo_nombre_pieza(self) -> str | None:
        return self.cleaned_data["nombre_pieza"] if self._cambio_solo_el_nombre() else None


class FiguraPiezaInline(admin.TabularInline):
    model               = FiguraPieza
    form                = FiguraPiezaInlineForm
    extra               = 1
    can_delete          = True
    verbose_name_plural = "Piezas de la figura  (marca ✓ Eliminar + Guardar para quitar una pieza)"
    fields              = ("pieza", "nombre_pieza", "cantidad", "gramos_display", "subtotal_costo_display", "subtotal_precio_display")
    readonly_fields     = ("gramos_display", "subtotal_costo_display", "subtotal_precio_display")
    autocomplete_fields = ["pieza"]

    def get_formset(self, request, obj=None, **kwargs):
        formset = super().get_formset(request, obj, **kwargs)
        # formset.form es una clase nueva por petición: no comparte estado entre usuarios.
        formset.form.puede_renombrar = request.user.has_perm("produccion.change_inventariopieza")
        return formset

    @admin.display(description="Gramos configurados")
    def gramos_display(self, obj):
        if not obj.pk:
            return "—"
        configurados = FiguraPiezaMaterial.objects.filter(
            figura=obj.figura, pieza=obj.pieza,
        ).aggregate(total=Sum("gramos"))["total"] or 0
        peso = obj.pieza.peso_gramos or 0
        if configurados == peso:
            return format_html('<span style="color:#0a7d2c">{}g / {}g ✓</span>', configurados, peso)
        return format_html('<span style="color:#b91c1c">{}g / {}g</span>', configurados, peso)

    def subtotal_costo_display(self, obj):
        return f"${obj.subtotal_costo:,.0f}" if obj.pk else "—"
    subtotal_costo_display.short_description = "Subtotal costo"

    def subtotal_precio_display(self, obj):
        return f"${obj.subtotal_precio:,.0f}" if obj.pk else "—"
    subtotal_precio_display.short_description = "Subtotal precio"


class FiguraPiezaMaterialFormSet(BaseInlineFormSet):
    """Valida que, por cada pieza con reparto multi-material, los gramos sumen su peso total."""

    def clean(self):
        super().clean()
        por_pieza = {}
        for form in self.forms:
            if not hasattr(form, "cleaned_data") or not form.cleaned_data:
                continue
            if form.cleaned_data.get("DELETE"):
                continue
            pieza  = form.cleaned_data.get("pieza")
            gramos = form.cleaned_data.get("gramos")
            if pieza is None or gramos is None:
                continue
            por_pieza.setdefault(pieza, 0)
            por_pieza[pieza] += gramos

        for pieza, total in por_pieza.items():
            if pieza.peso_gramos and total != pieza.peso_gramos:
                raise forms.ValidationError(
                    f"Los gramos de materiales de «{pieza.nombre}» suman {total}g, "
                    f"pero el peso de la pieza es {pieza.peso_gramos}g. Deben coincidir."
                )


class FiguraPiezaMaterialInline(admin.TabularInline):
    model               = FiguraPiezaMaterial
    formset             = FiguraPiezaMaterialFormSet
    extra               = 1
    can_delete          = True
    verbose_name_plural = ("Materiales por pieza (uno o varios insumos por pieza — "
                           "la suma de gramos de cada pieza debe igualar su peso total)")
    fields              = ("pieza", "insumo", "gramos")
    autocomplete_fields = ["pieza", "insumo"]

    class Media:
        js = ("admin/js/insumo_color_swatch.js",)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "insumo":
            kwargs["widget"] = InsumoColorTipoAutocompleteSelect(db_field, self.admin_site, using=kwargs.get("using"))
        formfield = super().formfield_for_foreignkey(db_field, request, **kwargs)
        if db_field.name == "insumo" and formfield is not None:
            formfield.label_from_instance = lambda obj: (
                f"{obj.color or 'Sin color'} — {obj.material.tipo.nombre if obj.material_id else 'Sin tipo'}"
            )
        return formfield


class FiguraAdminForm(forms.ModelForm):
    prompt_ia = forms.CharField(
        required=False,
        label="Tema / palabras clave para IA",
        widget=forms.TextInput(attrs={
            "id": "id_prompt_ia",
            "placeholder": "Ej: figura retro gaming, colores vivos, para niños…",
            "style": "width:100%;max-width:600px",
        }),
        help_text="Describe el producto en pocas palabras. La IA redactará la descripción.",
    )

    class Meta:
        model   = Figura
        fields  = "__all__"


class EnMarketplaceFilter(admin.SimpleListFilter):
    title = "En Marketplace"
    parameter_name = "en_marketplace"

    def lookups(self, request, model_admin):
        return (("si", "Publicadas"), ("no", "Sin publicar"))

    def queryset(self, request, queryset):
        if self.value() == "si":
            return queryset.exclude(marketplace_url="")
        if self.value() == "no":
            return queryset.filter(marketplace_url="")
        return queryset


@admin.register(Figura)
class FiguraAdmin(EmpresaMixin, admin.ModelAdmin):
    grupos_empresa     = {"Maker"}
    form               = FiguraAdminForm
    list_display       = ("miniatura_ia", "nombre", "categorias_display", "etiquetas_display", "total_piezas", "costo_total_display", "precio_total_display", "marketplace_estado", "descargar_3mf", "btn_regenerar_ia", "actualizado_en")
    list_display_links = ("miniatura_ia", "nombre")
    list_filter        = ("categorias", "etiquetas", EnMarketplaceFilter)
    filter_horizontal  = ("categorias", "etiquetas")
    search_fields      = ("nombre", "descripcion")
    readonly_fields    = ("costo_total_display", "precio_total_display", "creado_en", "actualizado_en", "carrusel_ia", "boton_generar_ia", "boton_marketplace", "boton_imagenes_pendientes")
    inlines           = [FiguraImagenInline, FiguraColorInline, FiguraTipoInline, FiguraArchivo3MFInline, FiguraPiezaInline, FiguraPiezaMaterialInline]
    fieldsets = (
        ("Galería", {
            "fields": ("carrusel_ia", "boton_imagenes_pendientes", "boton_marketplace"),
            "description": "Respeta lo elegido en \"Mostrar en carrusel\" por cada imagen (Solo IA / "
                           "Solo original / Ambas). Se actualiza al guardar.",
        }),
        (None, {
            "fields": ("nombre", "categorias", "etiquetas", "prompt_ia", "boton_generar_ia", "descripcion"),
        }),
        ("Totales", {
            "fields": ("costo_total_display", "precio_total_display"),
            "classes": ("collapse",),
        }),
        ("Fechas", {
            "fields": ("creado_en", "actualizado_en"),
            "classes": ("collapse",),
        }),
    )

    class Media:
        js = ("admin/js/figura_ia_descripcion.js",)

    def get_urls(self):
        from apps.produccion.views.pdf_catalogo_figuras import exportar_catalogo_pdf
        from apps.produccion.views.zip_catalogo_figuras import exportar_zip_precios
        from apps.produccion.views.ia_descripcion import generar_descripcion_ia
        from apps.produccion.views.importar_makerworld import importar_makerworld_view
        from apps.produccion.views.reintentar_ia import (
            reintentar_ia_fallidas, conteo_ia_fallidas, estado_ia_reintento, regenerar_ia_figura,
        )
        return [
            path("catalogo-pdf/",
                 self.admin_site.admin_view(exportar_catalogo_pdf),
                 name="figuras_catalogo_pdf"),
            path("descargar-zip-precios/",
                 self.admin_site.admin_view(exportar_zip_precios),
                 name="figuras_zip_precios"),
            path("importar-makerworld/",
                 self.admin_site.admin_view(importar_makerworld_view),
                 name="figuras_importar_makerworld"),
            path("generar-descripcion-ia/",
                 self.admin_site.admin_view(generar_descripcion_ia),
                 name="figuras_generar_descripcion_ia"),
            path("reintentar-ia-fallidas/",
                 self.admin_site.admin_view(reintentar_ia_fallidas),
                 name="figuras_reintentar_ia_fallidas"),
            path("conteo-ia-fallidas/",
                 self.admin_site.admin_view(conteo_ia_fallidas),
                 name="figuras_conteo_ia_fallidas"),
            path("estado-ia-reintento/",
                 self.admin_site.admin_view(estado_ia_reintento),
                 name="figuras_estado_ia_reintento"),
            path("<int:figura_id>/regenerar-ia/",
                 self.admin_site.admin_view(regenerar_ia_figura),
                 name="figuras_regenerar_ia"),
            path("<int:figura_id>/marketplace/",
                 self.admin_site.admin_view(self.marketplace_view),
                 name="figura-marketplace"),
            path("<int:figura_id>/marketplace/fotos.zip",
                 self.admin_site.admin_view(self.marketplace_fotos_view),
                 name="figura-marketplace-fotos"),
            path("<int:figura_id>/reintentar-imagenes/",
                 self.admin_site.admin_view(self.reintentar_imagenes_view),
                 name="figura-reintentar-imagenes"),
            path("insumo-color-tipo-autocomplete/",
                 self.admin_site.admin_view(InsumoColorTipoAutocompleteJsonView.as_view(admin_site=self.admin_site)),
                 name="figura_insumo_color_tipo_autocomplete"),
        ] + super().get_urls()

    def marketplace_view(self, request, figura_id):
        from apps.produccion.views.marketplace_figura import ficha_marketplace_view
        figura = get_object_or_404(self.get_queryset(request), pk=figura_id)
        contexto = {**self.admin_site.each_context(request), "opts": self.model._meta}
        return ficha_marketplace_view(request, figura, contexto)

    def marketplace_fotos_view(self, request, figura_id):
        from apps.produccion.views.marketplace_figura import fotos_marketplace_zip
        return fotos_marketplace_zip(request, get_object_or_404(self.get_queryset(request), pk=figura_id))

    def reintentar_imagenes_view(self, request, figura_id):
        from apps.produccion.services.importador_modelo import reintentar_imagenes_pendientes
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        figura = get_object_or_404(self.get_queryset(request), pk=figura_id)
        cantidad = len(figura.imagenes_pendientes)
        reintentar_imagenes_pendientes(figura, en_segundo_plano=True)
        if cantidad:
            messages.info(request, f"Descargando {cantidad} imagen(es) de MakerWorld. "
                                   "Recarga la página en un minuto para verlas.")
        return redirect("admin:produccion_figura_change", figura.pk)

    @admin.display(description="Imágenes importadas")
    def boton_imagenes_pendientes(self, obj):
        cantidad = len(obj.imagenes_pendientes or []) if obj and obj.pk else 0
        if not cantidad:
            return "—"
        texto = "1 imagen no se pudo descargar" if cantidad == 1 else f"{cantidad} imágenes no se pudieron descargar"
        # El botón envía el formulario de la ficha a otra URL (POST con su CSRF);
        # no guarda los cambios de la figura.
        return format_html(
            '<span style="color:#b45309;font-weight:600">⚠️ {}</span> '
            '<button type="submit" formaction="{}" formmethod="post" formnovalidate'
            ' style="margin-left:8px;background:#417690;color:#fff;border:none;'
            'padding:6px 14px;border-radius:4px;font-weight:bold;cursor:pointer">'
            '🔄 Volver a cargar imágenes</button>',
            texto, reverse("admin:figura-reintentar-imagenes", args=[obj.pk]),
        )

    @admin.display(description="Marketplace")
    def boton_marketplace(self, obj):
        if not obj or not obj.pk:
            return "Guarda la figura para prepararla para Marketplace."
        boton = format_html(
            '<a href="{}" target="_blank" rel="noopener noreferrer"'
            ' style="display:inline-block;background:#1877f2;color:#fff;'
            'padding:7px 16px;border-radius:4px;text-decoration:none;'
            'font-size:13px;font-weight:bold">🛒 Preparar para Marketplace</a>',
            reverse("admin:figura-marketplace", args=[obj.pk]),
        )
        if not obj.marketplace_url:
            return boton
        return format_html(
            '{} <span style="margin-left:10px">✅ Publicada —'
            ' <a href="{}" target="_blank" rel="noopener noreferrer">ver publicación ↗</a></span>',
            boton, obj.marketplace_url,
        )

    @admin.display(description="Marketplace", ordering="marketplace_publicado_en")
    def marketplace_estado(self, obj):
        if not obj.marketplace_url:
            return "—"
        return format_html(
            '<a href="{}" target="_blank" rel="noopener noreferrer" title="Ver en Marketplace">✅</a>',
            obj.marketplace_url,
        )

    def save_formset(self, request, form, formset, change):
        from apps.produccion.models.figura import FiguraImagen
        from django.db.models import Max
        instances = formset.save(commit=False)

        # Auto-asignar orden solo a imágenes nuevas que no tienen orden explícito (>0)
        nuevas_sin_orden = [
            o for o in instances
            if not o.pk and isinstance(o, FiguraImagen) and o.orden == 0
        ]
        if nuevas_sin_orden:
            figura = form.instance
            max_o = FiguraImagen.objects.filter(figura=figura).aggregate(m=Max("orden"))["m"]
            siguiente = (max_o + 1) if max_o is not None else 0
            for obj in nuevas_sin_orden:
                obj.orden = siguiente
                siguiente += 1

        for f, obj in zip(formset.saved_forms, instances):
            procesar = f.cleaned_data.get("procesar_con_ia", True)
            obj._skip_ia = not procesar
            obj.save()
            self._renombrar_pieza(request, f)
        formset.save_m2m()
        for obj in formset.deleted_objects:
            obj.delete()

    def _renombrar_pieza(self, request, form) -> None:
        nombre = getattr(form, "nuevo_nombre_pieza", None)
        if not nombre:
            return
        # El queryset del admin de piezas ya limita a la empresa del usuario.
        piezas = self.admin_site._registry[InventarioPieza].get_queryset(request)
        pieza = piezas.filter(pk=form.instance.pieza_id).first()
        if pieza is None:
            messages.warning(request, "No se cambió el nombre: la pieza no es de tu empresa.")
            return
        pieza.nombre = nombre
        pieza.save(update_fields=["nombre", "actualizado_en"])

    def change_view(self, request, object_id, form_url="", extra_context=None):
        extra_context = extra_context or {}
        extra_context["show_delete"] = False  # Evita borrar la figura desde el formulario de edición
        return super().change_view(request, object_id, form_url, extra_context)

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("imagenes", "categorias", "etiquetas", "archivos_3mf", "colores", "tipos")

    @admin.display(description="3MF")
    def descargar_3mf(self, obj):
        archivos = [a for a in obj.archivos_3mf.all() if a.descarga_url]
        if not archivos:
            return "—"
        return format_html_join(
            "",
            '<a href="{}" target="_blank" rel="noopener noreferrer"'
            ' onclick="event.stopPropagation()"'
            ' style="display:inline-block;background:#417690;color:#fff;'
            'padding:4px 10px;border-radius:4px;text-decoration:none;'
            'font-size:12px;font-weight:bold;white-space:nowrap;margin:2px 4px 2px 0">'
            '⬇ {}</a>',
            (
                (archivo.descarga_url, archivo.nombre or f"3MF #{i}")
                for i, archivo in enumerate(archivos, start=1)
            ),
        )

    @admin.display(description="Imágenes IA")
    def btn_regenerar_ia(self, obj):
        url = reverse("admin:figuras_regenerar_ia", args=[obj.pk])
        # Sin stopPropagation: el manejador de clic vive en document (delegación
        # de eventos, ver change_list.html) y necesita que el evento burbujee.
        return format_html(
            '<button type="button" class="btn-regenerar-ia-figura" '
            'data-url="{}" data-nombre="{}" '
            'style="display:inline-block;background:#8e44ad;color:#fff;border:none;'
            'padding:4px 10px;border-radius:4px;font-size:12px;font-weight:bold;'
            'white-space:nowrap;cursor:pointer">🔄 Regenerar IA</button>',
            url, obj.nombre,
        )

    @admin.display(description="Generar descripción")
    def boton_generar_ia(self, obj):
        return mark_safe(
            '<div style="display:flex;align-items:center;gap:10px;margin:4px 0">'
            '<button type="button" id="btn-generar-descripcion"'
            ' style="background:#1a4b8c;color:#fff;border:none;border-radius:4px;'
            'padding:7px 16px;font-size:13px;font-weight:bold;cursor:pointer;">'
            '✨ Generar con IA'
            '</button>'
            '<span id="ia-status" style="font-size:12px"></span>'
            '</div>'
        )
    boton_generar_ia.short_description = ""

    @admin.display(description="Imagen IA")
    def miniatura_ia(self, obj):
        primera = next(iter(obj.imagenes.all()), None)
        if not primera:
            return format_html('<span style="color:#ccc;font-size:18px">⏳</span>')

        if primera.imagen_procesada:
            return format_html(
                '<img src="{}" style="height:90px;max-width:120px;border-radius:8px;'
                'object-fit:contain;background:#f5f5f5;box-shadow:0 1px 6px rgba(0,0,0,.15)">',
                primera.imagen_procesada.url,
            )

        if not primera.imagen:
            if primera.ia_error:
                return format_html(
                    '<span style="color:#c0392b;font-size:11px" title="{}">✗ {}</span>',
                    primera.ia_error, primera.ia_error,
                )
            return format_html('<span style="color:#ccc;font-size:18px">⏳</span>')

        # Sin imagen IA todavía: mostrar la foto normal, pero sin ocultar si sigue
        # procesando o si el procesamiento falló (el campo "imagen" siempre existe,
        # así que este estado debe mostrarse aparte, no en lugar de la miniatura).
        if primera.ia_error:
            estado = format_html(
                '<div style="color:#c0392b;font-size:10px" title="{}">✗ Error IA</div>',
                primera.ia_error,
            )
        else:
            estado = format_html('<div style="color:#999;font-size:10px">⏳ Generando IA…</div>')

        return format_html(
            '<div style="text-align:center">'
            '<img src="{}" style="height:90px;max-width:120px;border-radius:8px;'
            'object-fit:contain;background:#f5f5f5;box-shadow:0 1px 6px rgba(0,0,0,.15)">'
            '{}'
            '</div>',
            primera.imagen.url, estado,
        )

    @admin.display(description="Categorías")
    def categorias_display(self, obj):
        return ", ".join(c.nombre for c in obj.categorias.all()) or "—"

    @admin.display(description="Etiquetas")
    def etiquetas_display(self, obj):
        return ", ".join(e.nombre for e in obj.etiquetas.all()) or "—"

    def carrusel_ia(self, obj):
        if not obj or not obj.pk:
            return mark_safe('<p style="color:#6c757d;font-style:italic">Guarda la figura primero.</p>')

        def _urls_mostrar(img):
            url_ia = img.imagen_procesada.url if img.imagen_procesada else None
            url_normal = img.imagen.url if img.imagen else None
            if img.modo_carrusel == FiguraImagen.AMBAS:
                return [u for u in (url_ia, url_normal) if u]
            if img.modo_carrusel == FiguraImagen.NORMAL:
                return [url_normal] if url_normal else []
            # IA (default): usar la IA si existe, si no caer a la normal.
            return [url_ia] if url_ia else ([url_normal] if url_normal else [])

        disponibles = []
        for img in obj.imagenes.all():
            for url in _urls_mostrar(img):
                disponibles.append((url, None))
        for tipo in obj.tipos.all():
            if tipo.imagen:
                disponibles.append((tipo.imagen.url, tipo.nombre))

        if not disponibles:
            con_error = [img for img in obj.imagenes.all() if img.ia_error]
            if con_error:
                errores_html = "".join(
                    format_html('<li>{}</li>', img.ia_error) for img in con_error
                )
                return format_html(
                    '<p style="color:#c0392b;font-style:italic">✗ Error procesando imágenes IA:</p>'
                    '<ul style="color:#c0392b;font-size:12px">{}</ul>',
                    mark_safe(errores_html),
                )
            return mark_safe('<p style="color:#6c757d;font-style:italic">⏳ Sin imágenes aún. Agrega imágenes en el panel inferior.</p>')

        count = len(disponibles)
        slides = "".join(
            format_html(
                '<div class="pc-slide">'
                '<img src="{}" alt="{}" style="cursor:zoom-in;max-width:100%;height:auto" '
                'onclick="window._svLightbox&&window._svLightbox.open(this.src)">'
                '</div>',
                url, etiqueta or f"Imagen {i + 1}",
            )
            for i, (url, etiqueta) in enumerate(disponibles)
        )
        dots = "".join(
            format_html(
                '<button type="button" class="pc-dot{}" data-index="{}"></button>',
                " active" if i == 0 else "", i,
            )
            for i in range(count)
        )
        descargas = "".join(
            format_html(
                '<a href="{}" download style="display:inline-flex;align-items:center;gap:.3rem;'
                'background:#f8f9fa;border:1px solid #dee2e6;border-radius:4px;'
                'padding:4px 10px;font-size:12px;color:#495057;text-decoration:none;margin:2px">'
                '⬇ {}</a>',
                url, etiqueta or f"Imagen {i + 1}",
            )
            for i, (url, etiqueta) in enumerate(disponibles)
        )
        boton_zip = format_html(
            '<a href="/api/v1/figuras/{}/descargar-imagenes-ia/" '
            'style="display:inline-flex;align-items:center;gap:.4rem;'
            'background:#417690;color:#fff;border-radius:4px;padding:6px 14px;'
            'font-size:13px;font-weight:bold;text-decoration:none;margin-bottom:8px">'
            '⬇ Descargar todas ({} imágenes)</a>',
            obj.pk, count,
        )
        return format_html(
            '{}'
            '<div class="pieza-carousel" data-count="{}">'
            '<div class="pc-track">{}</div>'
            '<button class="pc-btn pc-prev" type="button">&#8249;</button>'
            '<button class="pc-btn pc-next" type="button">&#8250;</button>'
            '<div class="pc-dots">{}</div>'
            '</div>'
            '<div style="margin-top:8px;display:flex;flex-wrap:wrap;gap:4px">{}</div>',
            boton_zip, count,
            mark_safe(slides), mark_safe(dots), mark_safe(descargas),
        )
    carrusel_ia.short_description = "Carrusel de imágenes"

    def costo_total_display(self, obj):
        return f"${obj.costo_total:,.0f}" if obj.pk else "—"
    costo_total_display.short_description = "Costo total"

    def precio_total_display(self, obj):
        return f"${obj.precio_total:,.0f}" if obj.pk else "—"
    precio_total_display.short_description = "Precio total"
