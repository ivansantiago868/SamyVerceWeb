from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models.empresa import PerfilUsuario
from .models.gasto import Gasto
from .models.insumo import Insumo
from .models.pedido import Pedido
from .services.estado_pedido import crear_tareas


@receiver(post_save, sender=User)
def crear_perfil_usuario(sender, instance, created, **kwargs):
    if created:
        PerfilUsuario.objects.get_or_create(usuario=instance)


@receiver(post_save, sender=Gasto)
def crear_insumo_desde_gasto(sender, instance, created, **kwargs):
    if created:
        Insumo.objects.create(
            empresa=instance.empresa,
            producto=f"[CUUI-{instance.cuui}] {instance.articulo}",
            material=instance.material,
            precio=instance.costo,
            cantidad_inicial=0,
            cantidad_final=instance.peso,
            color=instance.color,
        )


@receiver(post_save, sender=Pedido)
def crear_tarea_desde_pedido(sender, instance, created, **kwargs):
    # Lo que llega del catálogo espera la confirmación del taller sin crear tareas.
    if created and instance.estado != Pedido.Estado.POR_CONFIRMAR:
        crear_tareas(instance)
