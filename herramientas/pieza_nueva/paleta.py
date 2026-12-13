"""
Paleta de colores Bambu Lab PLA Basic (valores hex aproximados del fabricante).
Se usa para el laminado (color del filamento) y para el render final.
"""
from __future__ import annotations


PLA_BASIC: dict[str, str] = {
    "blanco": "#FFFFFF",
    "negro": "#000000",
    "gris": "#8E9089",
    "gris_claro": "#D1D3D5",
    "gris_oscuro": "#545454",
    "plata": "#A6A9AA",
    "rojo": "#C12E1F",
    "naranja": "#FF6A13",
    "amarillo": "#F4EE2A",
    "dorado": "#E4BD68",
    "verde": "#00AE42",
    "verde_oscuro": "#3F8E43",
    "azul": "#0A2989",
    "cian": "#0086D6",
    "morado": "#5E43B7",
    "magenta": "#EC008C",
    "rosado": "#F55A74",
    "beige": "#F7E6DE",
    "cafe": "#9D432C",
    "cafe_oscuro": "#6F5034",
}

COLOR_POR_DEFECTO = "gris"


def resolver_color(valor: str) -> str:
    """Devuelve el hex '#RRGGBB' de un nombre de la paleta o de un hex directo."""
    limpio = valor.strip().lower()
    if limpio in PLA_BASIC:
        return PLA_BASIC[limpio]
    hex_ = limpio if limpio.startswith("#") else f"#{limpio}"
    if len(hex_) == 7 and all(c in "0123456789abcdef" for c in hex_[1:]):
        return hex_.upper()
    disponibles = ", ".join(sorted(PLA_BASIC))
    raise ValueError(f"Color desconocido '{valor}'. Usa un hex o uno de: {disponibles}")


def hex_a_rgb_lineal(valor: str) -> tuple[float, float, float]:
    """Convierte un color (nombre o hex sRGB) a RGB lineal 0..1, que es lo que usa Blender."""
    def canal(c: int) -> float:
        s = c / 255
        return s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4
    h = resolver_color(valor).lstrip("#")
    return tuple(canal(int(h[i:i + 2], 16)) for i in (0, 2, 4))


def parsear_pieza(arg: str) -> tuple[str, str]:
    """'ruta.stl:rojo' → ('ruta.stl', '#C12E1F'). Sin ':color' usa el color por defecto."""
    ruta, separador, color = arg.rpartition(":")
    if not separador or not ruta:
        return arg, resolver_color(COLOR_POR_DEFECTO)
    return ruta, resolver_color(color)
