"""
views/importar_makerworld_api.py
POST /api/v1/importar/makerworld/   (JWT)

Body:
  modelo            → objeto JSON del marcador (o, en su lugar, nombre/url/gramos/horas)
  insumo_id, impresora_id, tiempo_postproceso_horas, empaques
  descargar_imagenes (true), procesar_ia (false), confirmo_licencia (false)
  solo_cotizar      → true: devuelve la cotización sin crear nada

Respuestas: 200 cotización · 201 creada · 400 datos inválidos · 403 sin permiso
            · 409 ya importado · 424 sin Variables Fijas.
"""
from __future__ import annotations

from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.produccion.controllers.cotizador_controller import CotizadorController
from apps.produccion.services.importador_modelo import (
    ModeloDuplicadoError, OpcionesCotizacion, buscar_duplicado, cotizar_modelo,
    crear_figura_desde_modelo,
)
from apps.produccion.services.makerworld import modelo_manual, parsear_payload


class ImportarModeloApiSerializer(serializers.Serializer):
    modelo = serializers.DictField(required=False)
    nombre = serializers.CharField(max_length=255, required=False)
    url = serializers.URLField(max_length=500, required=False, allow_blank=True, default="")
    gramos = serializers.FloatField(min_value=0.01, required=False)
    horas = serializers.FloatField(min_value=0.01, required=False)
    insumo_id = serializers.IntegerField(required=False, allow_null=True, default=None)
    impresora_id = serializers.IntegerField(required=False, allow_null=True, default=None)
    tiempo_postproceso_horas = serializers.FloatField(min_value=0, default=0.0)
    empaques = serializers.FloatField(min_value=0, default=0.0)
    descargar_imagenes = serializers.BooleanField(default=True)
    procesar_ia = serializers.BooleanField(default=False)
    confirmo_licencia = serializers.BooleanField(default=False)
    solo_cotizar = serializers.BooleanField(default=False)

    def validate(self, attrs):
        if attrs.get("modelo"):
            return attrs
        faltantes = [c for c in ("nombre", "gramos", "horas") if attrs.get(c) in (None, "")]
        if faltantes:
            raise serializers.ValidationError(
                f"Envía 'modelo' (datos de MakerWorld) o los campos: {', '.join(faltantes)}."
            )
        return attrs


def _construir_modelo(datos: dict):
    if datos.get("modelo"):
        return parsear_payload(datos["modelo"])
    return modelo_manual(datos["nombre"], datos["gramos"], datos["horas"], datos.get("url", ""))


class ImportarMakerWorldView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ImportarModeloApiSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        datos = serializer.validated_data
        empresa = CotizadorController._get_empresa_from_user(request.user)

        try:
            modelo = _construir_modelo(datos)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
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
        if datos["solo_cotizar"]:
            return self._respuesta_cotizacion(modelo, opciones, empresa)
        return self._crear(request, modelo, opciones, empresa, datos)

    @staticmethod
    def _respuesta_cotizacion(modelo, opciones, empresa):
        duplicado = buscar_duplicado(modelo, empresa)
        return Response({
            "modelo": {"titulo": modelo.titulo, "gramos": modelo.gramos,
                       "tiempo_horas": modelo.tiempo_horas, "licencia": modelo.licencia},
            "cotizacion": cotizar_modelo(modelo, opciones).to_dict(),
            "duplicado": {"pieza_id": duplicado.pk, "nombre": duplicado.nombre} if duplicado else None,
        }, status=status.HTTP_200_OK)

    @staticmethod
    def _crear(request, modelo, opciones, empresa, datos):
        if not request.user.has_perm("produccion.add_figura"):
            return Response({"error": "No tienes permiso para crear figuras."},
                            status=status.HTTP_403_FORBIDDEN)
        if modelo.licencia and not datos["confirmo_licencia"]:
            return Response(
                {"error": f"El modelo tiene licencia «{modelo.licencia}». "
                          "Envía confirmo_licencia=true tras revisarla."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            resultado = crear_figura_desde_modelo(
                modelo, empresa=empresa, opciones=opciones,
                descargar_imagenes=datos["descargar_imagenes"], procesar_ia=datos["procesar_ia"],
                en_segundo_plano=True,
            )
        except ModeloDuplicadoError as exc:
            return Response({"error": str(exc), "pieza_id": exc.pieza.pk},
                            status=status.HTTP_409_CONFLICT)
        return Response({
            "figura_id": resultado.figura.pk,
            "pieza_id": resultado.pieza.pk,
            "imagenes_por_descargar": len(modelo.imagenes) if datos["descargar_imagenes"] else 0,
            "archivo_3mf_por_descargar": modelo.archivo_3mf is not None,
            "descargas_en_segundo_plano": resultado.descargas_en_segundo_plano,
            "cotizacion": resultado.cotizacion.to_dict(),
        }, status=status.HTTP_201_CREATED)
