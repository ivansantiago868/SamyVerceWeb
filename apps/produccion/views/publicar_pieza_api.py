"""
views/publicar_pieza_api.py
POST /api/v1/importar/pieza-local/   (JWT o X-Pieza-Local-Key, multipart)

Publica en el catálogo una pieza diseñada en local con /pieza-nueva.

Campos: nombre, descripcion, categoria, gramos, horas, tiempo_postproceso_horas,
        empaques, insumo_id, impresora_id, imagenes (1 a 10 archivos), archivo_3mf.

Respuestas: 201 creada · 400 datos inválidos · 401 sin sesión · 403 sin permiso
            · 424 sin Variables Fijas.

PUT /api/v1/importar/pieza-local/<figura_id>/3mf/   (JWT o X-Pieza-Local-Key, multipart)

Reemplaza los 3MF de una figura ya publicada por uno nuevo (campo archivo_3mf).
Respuestas: 200 reemplazado · 400 no es 3MF · 401 · 403 · 404 figura inexistente.
"""
from __future__ import annotations

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from apps.produccion.authentication import LlavePiezaLocalAuthentication
from apps.produccion.controllers.cotizador_controller import CotizadorController
from apps.produccion.models import Figura
from apps.produccion.services.importador_modelo import OpcionesCotizacion, guardar_archivo_3mf
from apps.produccion.services.publicar_pieza import PiezaLocal, publicar_pieza_local

MAX_IMAGENES = 10


class PublicarPiezaLocalSerializer(serializers.Serializer):
    nombre = serializers.CharField(max_length=255)
    descripcion = serializers.CharField(required=False, allow_blank=True, default="")
    categoria = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    gramos = serializers.FloatField(min_value=0.01)
    horas = serializers.FloatField(min_value=0.01)
    tiempo_postproceso_horas = serializers.FloatField(min_value=0, default=0.0)
    empaques = serializers.FloatField(min_value=0, default=0.0)
    insumo_id = serializers.IntegerField(required=False, allow_null=True, default=None)
    impresora_id = serializers.IntegerField(required=False, allow_null=True, default=None)
    imagenes = serializers.ListField(child=serializers.ImageField(), min_length=1, max_length=MAX_IMAGENES)
    archivo_3mf = serializers.FileField()


class PublicarPiezaLocalView(APIView):
    authentication_classes = [LlavePiezaLocalAuthentication, JWTAuthentication]
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser]

    def post(self, request):
        if not request.user.has_perm("produccion.add_figura"):
            return Response({"error": "No tienes permiso para crear figuras."},
                            status=status.HTTP_403_FORBIDDEN)
        serializer = PublicarPiezaLocalSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        datos = serializer.validated_data

        empresa = CotizadorController._get_empresa_from_user(request.user)
        try:
            variables = CotizadorController._get_variables(empresa)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_424_FAILED_DEPENDENCY)
        opciones = OpcionesCotizacion(
            variables=variables,
            impresora=CotizadorController._get_impresora(datos["impresora_id"], empresa),
            insumo=CotizadorController._get_insumo(datos["insumo_id"], empresa),
            postproceso_horas=datos["tiempo_postproceso_horas"],
            empaques=datos["empaques"],
        )
        pieza = PiezaLocal(nombre=datos["nombre"], descripcion=datos["descripcion"],
                           categoria=datos["categoria"].strip(), gramos=datos["gramos"], horas=datos["horas"])
        try:
            resultado = publicar_pieza_local(pieza, empresa=empresa, opciones=opciones,
                                             imagenes=datos["imagenes"], archivo_3mf=datos["archivo_3mf"])
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        cotizacion = resultado.cotizacion
        return Response({
            "figura_id": resultado.figura.pk,
            "pieza_id": resultado.pieza.pk,
            "imagenes_creadas": len(datos["imagenes"]),
            "costo_total": cotizacion.costo_total_real,
            "precio_venta": cotizacion.precio_venta_sugerido,
        }, status=status.HTTP_201_CREATED)


class ReemplazarArchivo3MFView(APIView):
    authentication_classes = [LlavePiezaLocalAuthentication, JWTAuthentication]
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser]

    def put(self, request, figura_id: int):
        if not request.user.has_perm("produccion.change_figura"):
            return Response({"error": "No tienes permiso para cambiar figuras."},
                            status=status.HTTP_403_FORBIDDEN)
        figura = get_object_or_404(Figura, pk=figura_id)
        archivo = request.FILES.get("archivo_3mf")
        if archivo is None:
            return Response({"archivo_3mf": ["Falta el archivo."]}, status=status.HTTP_400_BAD_REQUEST)

        anteriores = list(figura.archivos_3mf.all())
        try:
            with transaction.atomic():
                nuevo = guardar_archivo_3mf(figura, archivo.read(), archivo.name)
                for viejo in anteriores:
                    viejo.delete()
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"figura_id": figura.pk, "archivo_3mf_id": nuevo.pk, "nombre": nuevo.nombre,
                         "reemplazados": len(anteriores)})
