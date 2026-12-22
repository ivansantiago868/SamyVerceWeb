"""Filtros de plantilla del panel del taller."""
from django import template

register = template.Library()


@register.filter
def pesos(valor) -> str:
    """12345.6 → "$12.346" (formato colombiano, sin decimales)."""
    try:
        numero = round(float(valor or 0))
    except (TypeError, ValueError):
        return "$0"
    return "$" + f"{numero:,}".replace(",", ".")
