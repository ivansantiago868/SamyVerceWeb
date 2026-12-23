"""
services/estado_pedido.py
Único lugar que conoce qué le pasa a las Tareas cuando cambia un Pedido.
Un pedido «Por confirmar» no tiene tareas: se crean al aceptarlo.
"""
from django.db import transaction

from apps.produccion.models import Pedido, PedidoMaterial, Tarea

SIN_PRODUCCION = (Pedido.Estado.POR_CONFIRMAR, Pedido.Estado.CANCELADO)


def crear_tareas(pedido: Pedido) -> None:
    """Un material y una Tarea por cada pieza de la figura."""
    if not pedido.figura_id:
        return
    for fp in pedido.figura.figura_piezas.select_related("pieza", "insumo"):
        PedidoMaterial.objects.get_or_create(pedido=pedido, pieza=fp.pieza, defaults={"material": fp.insumo})
        Tarea.objects.create(
            empresa=pedido.empresa, pedido=pedido, prioridad=pedido.prioridad, cliente=pedido.cliente,
            producto=fp.pieza.nombre, cantidad=fp.cantidad * pedido.cantidad,
            precio_total=round(fp.subtotal_precio * pedido.cantidad, 2),
            fecha_entrega=pedido.fecha_entrega, maquina=pedido.maquina, estado=Tarea.Estado.PENDIENTE,
            descripcion=f"[{pedido.figura.nombre}] {pedido.descripcion}".strip(),
        )


def actualizar_tareas(pedido: Pedido, estado_anterior: str) -> None:
    """Pone las tareas al día después de guardar un cambio de estado."""
    entra_a_produccion = estado_anterior in SIN_PRODUCCION and pedido.estado not in SIN_PRODUCCION
    if entra_a_produccion and not pedido.tareas.exists():
        crear_tareas(pedido)
    if pedido.estado in Tarea.Estado.values:
        pedido.tareas.update(estado=pedido.estado)


@transaction.atomic
def cambiar_estado(pedido: Pedido, estado: str, **cambios) -> bool:
    """Guarda el estado (y otros campos) y sincroniza las tareas.
    False si otra persona cambió el pedido mientras tanto."""
    anterior = pedido.estado
    if not Pedido.objects.filter(pk=pedido.pk, estado=anterior).update(estado=estado, **cambios):
        return False
    pedido.refresh_from_db()
    actualizar_tareas(pedido, anterior)
    return True
