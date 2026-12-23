"""Enlaces wa.me con el mensaje ya escrito; el mensaje siempre lo envía la persona."""
import re
from urllib.parse import quote

INDICATIVO_COLOMBIA = "57"
LARGO_CELULAR = 10
LARGO_MINIMO, LARGO_MAXIMO = 7, 15


def solo_digitos(telefono: str) -> str:
    return re.sub(r"\D", "", telefono or "")


def es_telefono(telefono: str) -> bool:
    return LARGO_MINIMO <= len(solo_digitos(telefono)) <= LARGO_MAXIMO


def enlace_whatsapp(telefono: str, texto: str) -> str:
    """URL de WhatsApp, o "" si el teléfono no sirve."""
    if not es_telefono(telefono):
        return ""
    numero = solo_digitos(telefono)
    if len(numero) == LARGO_CELULAR and numero.startswith("3"):
        numero = INDICATIVO_COLOMBIA + numero
    return f"https://wa.me/{numero}?text={quote(texto)}"
