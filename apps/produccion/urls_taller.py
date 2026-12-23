"""Rutas del panel del taller (/taller/)."""
from django.urls import path

from apps.produccion.views import taller, taller_calculadora, taller_impresoras

app_name = "taller"

urlpatterns = [
    path("",                              taller.inicio,         name="inicio"),
    path("pedidos/",                      taller.pedidos,        name="pedidos"),
    path("pedidos/nuevo/",                taller.nuevo_pedido,   name="nuevo_pedido"),
    path("pedidos/<int:pk>/avanzar/",     taller.avanzar,        name="avanzar"),
    path("pedidos/<int:pk>/estado/",      taller.cambiar_estado, name="cambiar_estado"),
    path("pedidos/<int:pk>/abonar/",      taller.abonar,         name="abonar"),
    path("pedidos/<int:pk>/confirmar/",   taller.confirmar,      name="confirmar"),
    path("pedidos/<int:pk>/rechazar/",    taller.rechazar,       name="rechazar"),
    path("filamento/",                    taller.filamento,      name="filamento"),
    path("impresoras/",                   taller_impresoras.impresoras,   name="impresoras"),
    path("impresoras/tarjetas/",          taller_impresoras.tarjetas,     name="impresoras_tarjetas"),
    path("calculadora/",                  taller_calculadora.calculadora, name="calculadora"),
    path("calculadora/precio/",           taller_calculadora.precio,      name="precio"),
    path("mas/",                          taller.mas,            name="mas"),
]
