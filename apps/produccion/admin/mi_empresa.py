"""
admin/mi_empresa.py
"Mi empresa": cada empresa edita su nombre, NIT, contacto, dirección y logo.

El logo y los datos se usan en la guía de envío y en los catálogos. El admin de
"Empresas" (admin/empresa.py) es de plataforma: crea empresas y usuarios.
"""
from django import forms
from django.contrib import admin
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.html import format_html

from apps.produccion.models import MiEmpresa

GRUPOS_EDITAN_EMPRESA = {"Admin Empresa"}
MAX_BYTES_LOGO = 2 * 1024 * 1024
FORMATOS_LOGO = {"PNG", "JPEG", "WEBP"}


class MiEmpresaForm(forms.ModelForm):
    class Meta:
        model = MiEmpresa
        fields = ("nombre", "nit", "email", "telefono", "direccion", "logo")
        help_texts = {
            "logo": "PNG, JPG o WEBP de hasta 2 MB. En la guía térmica se imprime en blanco y negro: "
                    "funciona mejor con fondo blanco o transparente y buen contraste.",
        }

    def clean_logo(self):
        logo = self.cleaned_data.get("logo")
        nuevo = getattr(logo, "image", None)   # solo los archivos recién subidos traen .image
        if not logo or nuevo is None:
            return logo
        if logo.size > MAX_BYTES_LOGO:
            raise forms.ValidationError("El logo supera 2 MB. Usa una imagen más liviana.")
        if (nuevo.format or "").upper() not in FORMATOS_LOGO:
            raise forms.ValidationError("Formato no admitido: usa PNG, JPG o WEBP.")
        return logo


@admin.register(MiEmpresa)
class MiEmpresaAdmin(admin.ModelAdmin):
    form = MiEmpresaForm
    list_display = ("nombre", "nit", "telefono", "logo_miniatura")
    readonly_fields = ("logo_actual",)
    fieldsets = (
        ("Datos de la empresa", {"fields": ("nombre", "nit", "email", "telefono", "direccion")}),
        ("Logo", {
            "fields": ("logo_actual", "logo"),
            "description": "Aparece en la guía de envío y en los catálogos.",
        }),
    )

    # ── Quién puede verla / editarla ──────────────────────────
    @staticmethod
    def _empresa_usuario(request):
        try:
            return request.user.perfil.empresa
        except Exception:
            return None

    def _puede_editar(self, request):
        if request.user.is_superuser:
            return True
        grupos = set(request.user.groups.values_list("name", flat=True))
        return bool(grupos & GRUPOS_EDITAN_EMPRESA) and self._empresa_usuario(request) is not None

    def get_model_perms(self, request):
        if not self._puede_editar(request):
            return {}
        return {"add": False, "change": True, "delete": False, "view": True}

    def has_module_permission(self, request):
        return self._puede_editar(request)

    def has_view_permission(self, request, obj=None):
        return self._puede_editar(request)

    def has_change_permission(self, request, obj=None):
        return self._puede_editar(request)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs
        empresa = self._empresa_usuario(request)
        return qs.filter(pk=empresa.pk) if empresa else qs.none()

    # ── Sin listado para las empresas: directo a su ficha ─────
    def changelist_view(self, request, extra_context=None):
        empresa = self._empresa_usuario(request)
        if not request.user.is_superuser and empresa is not None and self._puede_editar(request):
            return redirect(reverse("admin:produccion_miempresa_change", args=[empresa.pk]))
        return super().changelist_view(request, extra_context)

    # ── Vista del logo ────────────────────────────────────────
    def logo_actual(self, obj):
        if not obj or not obj.logo:
            return "Sin logo: la guía de envío usa un encabezado negro."
        return format_html(
            '<img src="{}" alt="Logo de {}" style="max-height:90px;max-width:260px;'
            'background:#fff;border:1px solid #ddd;border-radius:6px;padding:6px">',
            obj.logo.url, obj.nombre,
        )
    logo_actual.short_description = "Logo actual"

    def logo_miniatura(self, obj):
        if not obj.logo:
            return "—"
        return format_html('<img src="{}" alt="" style="max-height:32px;max-width:90px">', obj.logo.url)
    logo_miniatura.short_description = "Logo"
