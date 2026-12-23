"""
POST /api/v1/puente/impresoras/<pk>/
El puente del taller (herramientas/puente_impresoras) reporta el estado de cada
impresora. Su llave solo abre este endpoint: no da acceso a nada más de la API.
"""
import hmac
import logging

from django.conf import settings
from django.contrib.auth.models import AnonymousUser
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import exceptions, status
from rest_framework.authentication import BaseAuthentication
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.produccion.models import EstadoImpresora, Impresora
from apps.produccion.serializers.estado_impresora import ReporteImpresoraSerializer

logger = logging.getLogger(__name__)
LARGO_MINIMO_LLAVE = 32


class LlavePuenteAuthentication(BaseAuthentication):
    def authenticate(self, request):
        esperada = getattr(settings, "PUENTE_IMPRESORAS_KEY", "") or ""
        recibida = request.META.get("HTTP_X_PUENTE_KEY", "")
        if len(esperada) < LARGO_MINIMO_LLAVE or not hmac.compare_digest(recibida.encode(), esperada.encode()):
            logger.warning("Reporte de impresora rechazado: llave inválida o puente apagado.")
            raise exceptions.AuthenticationFailed("Llave del puente inválida.")
        return AnonymousUser(), "puente"

    def authenticate_header(self, request):
        return "X-Puente-Key"


class ReporteImpresoraView(APIView):
    authentication_classes = [LlavePuenteAuthentication]
    permission_classes = [AllowAny]

    def post(self, request, pk: int):
        impresora = get_object_or_404(Impresora, pk=pk)
        reporte = ReporteImpresoraSerializer(data=request.data)
        reporte.is_valid(raise_exception=True)
        EstadoImpresora.objects.update_or_create(
            impresora=impresora, defaults={**reporte.validated_data, "reportado_en": timezone.now()})
        return Response(status=status.HTTP_204_NO_CONTENT)
