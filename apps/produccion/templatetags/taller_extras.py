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


@register.filter
def duracion(minutos) -> str:
    """95 → "1 h 35 min"."""
    horas, resto = divmod(int(minutos or 0), 60)
    if not horas:
        return f"{resto} min"
    return f"{horas} h {resto} min" if resto else f"{horas} h"
