"""
admin/logos.py
Validación común de los logos que se suben desde el admin (empresa y cliente).
"""
from django import forms

MAX_BYTES_LOGO = 2 * 1024 * 1024
FORMATOS_LOGO = {"PNG", "JPEG", "WEBP"}
AYUDA_LOGO = ("PNG, JPG o WEBP de hasta 2 MB. Funciona mejor con fondo blanco o "
              "transparente y buen contraste.")


def validar_logo(logo):
    """Valida tamaño y formato de un logo recién subido; los ya guardados pasan tal cual."""
    nuevo = getattr(logo, "image", None)   # solo los archivos recién subidos traen .image
    if not logo or nuevo is None:
        return logo
    if logo.size > MAX_BYTES_LOGO:
        raise forms.ValidationError("El logo supera 2 MB. Usa una imagen más liviana.")
    if (nuevo.format or "").upper() not in FORMATOS_LOGO:
        raise forms.ValidationError("Formato no admitido: usa PNG, JPG o WEBP.")
    return logo
