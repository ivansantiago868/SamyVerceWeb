"""
authentication.py
Llave de API para publicar piezas desde el Mac del taller (/pieza-nueva) sin usuario ni clave.

El cliente manda el encabezado `X-Pieza-Local-Key`. Si coincide con `PIEZA_LOCAL_API_KEY`, la
petición queda autenticada como el usuario `PIEZA_LOCAL_USUARIO`, con sus permisos de siempre.
Si `PIEZA_LOCAL_API_KEY` está vacía, esta vía queda apagada.
"""
from __future__ import annotations

import hmac
import logging

from django.conf import settings
from django.contrib.auth import get_user_model
from rest_framework import exceptions
from rest_framework.authentication import BaseAuthentication

logger = logging.getLogger(__name__)

ENCABEZADO = "HTTP_X_PIEZA_LOCAL_KEY"
LARGO_MINIMO_LLAVE = 32


class LlavePiezaLocalAuthentication(BaseAuthentication):
    """Autentica con la llave del encabezado X-Pieza-Local-Key."""

    def authenticate(self, request):
        recibida = request.META.get(ENCABEZADO)
        if not recibida:
            return None  # que lo intenten las demás autenticaciones (JWT)

        esperada = getattr(settings, "PIEZA_LOCAL_API_KEY", "") or ""
        if len(esperada) < LARGO_MINIMO_LLAVE:
            logger.warning("Llegó X-Pieza-Local-Key pero PIEZA_LOCAL_API_KEY no está configurada.")
            raise exceptions.AuthenticationFailed("La llave de publicación no está habilitada.")
        if not hmac.compare_digest(recibida.encode(), esperada.encode()):
            logger.warning("X-Pieza-Local-Key inválida desde %s", request.META.get("REMOTE_ADDR"))
            raise exceptions.AuthenticationFailed("Llave de publicación inválida.")

        usuario = get_user_model().objects.filter(
            username=getattr(settings, "PIEZA_LOCAL_USUARIO", ""), is_active=True,
        ).first()
        if usuario is None:
            logger.error("PIEZA_LOCAL_USUARIO no existe o está inactivo.")
            raise exceptions.AuthenticationFailed("El usuario de publicación no existe.")
        return usuario, None

    def authenticate_header(self, request):
        return "X-Pieza-Local-Key"
