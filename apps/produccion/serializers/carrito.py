from rest_framework import serializers

from apps.produccion.services.whatsapp import es_telefono

MAX_CANTIDAD = 1000
MAX_PRODUCTOS = 50


class CarritoItemSerializer(serializers.Serializer):
    """Un producto del carrito: figura + cantidad, con color/tipo opcionales
    (solo si la figura los tiene definidos)."""
    figura_id = serializers.IntegerField()
    cantidad  = serializers.IntegerField(min_value=1, max_value=MAX_CANTIDAD)
    color_id  = serializers.IntegerField(required=False, allow_null=True)
    tipo_id   = serializers.IntegerField(required=False, allow_null=True)


class CarritoCheckoutSerializer(serializers.Serializer):
    """Datos del checkout público (sin pago): nombre, WhatsApp y
    dirección de quien recibe, una nota opcional y los productos elegidos."""
    nombre_recibe = serializers.CharField(max_length=255, trim_whitespace=True)
    telefono      = serializers.CharField(max_length=20, trim_whitespace=True)
    direccion     = serializers.CharField(max_length=500, trim_whitespace=True)
    notas         = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    items         = CarritoItemSerializer(many=True)

    def validate_nombre_recibe(self, value):
        if len(value.strip()) < 2:
            raise serializers.ValidationError("El nombre debe tener al menos 2 caracteres.")
        return value.strip()

    def validate_telefono(self, value):
        if not es_telefono(value):
            raise serializers.ValidationError("Escribe un número de WhatsApp válido.")
        return value

    def validate_direccion(self, value):
        if len(value.strip()) < 5:
            raise serializers.ValidationError("Ingresa una dirección válida.")
        return value.strip()

    def validate_items(self, value):
        if not value:
            raise serializers.ValidationError("El carrito está vacío.")
        if len(value) > MAX_PRODUCTOS:
            raise serializers.ValidationError("El carrito tiene demasiados productos.")
        return value
