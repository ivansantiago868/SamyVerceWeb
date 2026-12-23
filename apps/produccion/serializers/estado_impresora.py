from rest_framework import serializers

from apps.produccion.models import EstadoImpresora

MAX_RANURAS = 20


class FilamentoSerializer(serializers.Serializer):
    ranura   = serializers.IntegerField(min_value=1, max_value=99)
    tipo     = serializers.CharField(max_length=30, allow_blank=True)
    color    = serializers.RegexField(r"^#[0-9A-Fa-f]{6}\Z")
    restante = serializers.IntegerField(min_value=0, max_value=100, allow_null=True)
    en_uso   = serializers.BooleanField()


class ReporteImpresoraSerializer(serializers.Serializer):
    """Cada reporte es la foto completa: lo que no venga vuelve a su valor vacío."""
    estado            = serializers.ChoiceField(choices=EstadoImpresora.Estado.choices)
    trabajo           = serializers.CharField(max_length=200, allow_blank=True, default="")
    avance            = serializers.IntegerField(min_value=0, max_value=100, default=0)
    minutos_restantes = serializers.IntegerField(min_value=0, max_value=100_000, allow_null=True, default=None)
    capa              = serializers.IntegerField(min_value=0, max_value=1_000_000, allow_null=True, default=None)
    capas             = serializers.IntegerField(min_value=0, max_value=1_000_000, allow_null=True, default=None)
    temp_boquilla     = serializers.IntegerField(min_value=0, max_value=1000, allow_null=True, default=None)
    temp_cama         = serializers.IntegerField(min_value=0, max_value=1000, allow_null=True, default=None)
    codigo_error      = serializers.CharField(max_length=20, allow_blank=True, default="")
    filamentos        = FilamentoSerializer(many=True, max_length=MAX_RANURAS, default=list)
