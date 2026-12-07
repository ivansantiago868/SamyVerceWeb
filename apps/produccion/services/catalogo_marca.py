"""
services/catalogo_marca.py
Qué logo muestra el catálogo (web y PDF).

Catálogo de un cliente (?cliente= o portal): su logo si lo tiene; si no, el de
la empresa. Catálogo general: el de la empresa.
"""
from __future__ import annotations

from apps.produccion.models import Cliente, Empresa


def empresa_catalogo() -> Empresa | None:
    """Empresa dueña del catálogo público: la primera con logo, o la primera."""
    return (Empresa.objects.exclude(logo="").exclude(logo__isnull=True).first()
            or Empresa.objects.first())


def url_logo(obj: Empresa | Cliente | None) -> str:
    """URL del logo de una empresa o cliente, o "" si no tiene."""
    if obj is None or not obj.logo:
        return ""
    return obj.logo.url


def logo_catalogo(cliente: Cliente | None = None, empresa: Empresa | None = None) -> str:
    """Logo del cliente si tiene; si no, el de la empresa (la del cliente o la del catálogo)."""
    if url_logo(cliente):
        return url_logo(cliente)
    if empresa is None and cliente is not None:
        empresa = cliente.empresa
    return url_logo(empresa or empresa_catalogo())
