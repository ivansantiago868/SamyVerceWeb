"""Rutas del panel del taller (/taller/)."""
from django.urls import path

from apps.produccion.views import taller

app_name = "taller"

urlpatterns = [
    path("",                              taller.inicio,         name="inicio"),
    path("pedidos/",                      taller.pedidos,        name="pedidos"),
    path("pedidos/nuevo/",                taller.nuevo_pedido,   name="nuevo_pedido"),
    path("pedidos/<int:pk>/avanzar/",     taller.avanzar,        name="avanzar"),
    path("pedidos/<int:pk>/estado/",      taller.cambiar_estado, name="cambiar_estado"),
    path("pedidos/<int:pk>/abonar/",      taller.abonar,         name="abonar"),
    path("filamento/",                    taller.filamento,      name="filamento"),
    path("mas/",                          taller.mas,            name="mas"),
]
