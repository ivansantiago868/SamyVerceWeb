"""
services/guia_envio.py
Datos del sticker de guía de envío de una Venta (logo, remitente, destinatario, pedido).

El sticker se dibuja en el navegador (canvas) y se imprime en la impresora térmica
con el diálogo de impresión; aquí solo se arma la información inicial,
que el usuario puede editar antes de imprimir.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from apps.produccion.models import Empresa, Pedido, Venta
from apps.produccion.services.guia_logo import logo_data_uri


@dataclass(frozen=True)
class DatosGuia:
    remitente_nombre: str
    remitente_nit: str
    remitente_telefono: str
    remitente_direccion: str
    destinatario_nombre: str
    destinatario_documento: str
    destinatario_telefono: str
    destinatario_direccion: str
    pedidos: str
    fecha: str
    logo: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def _empresa(venta: Venta, pedidos: list[Pedido]) -> Empresa | None:
    if venta.empresa_id:
        return venta.empresa
    return next((p.empresa for p in pedidos if p.empresa_id), None)


def _primero(valores) -> str:
    """Primer valor no vacío (sin espacios sobrantes) o cadena vacía."""
    return next((v.strip() for v in valores if v and v.strip()), "")


def _documento(pedidos: list[Pedido]) -> str:
    cliente = next((p.cliente for p in pedidos if p.cliente and p.cliente.documento), None)
    if cliente is None:
        return ""
    return f"{cliente.tipo_documento} {cliente.documento}".strip()


def datos_guia(venta: Venta) -> DatosGuia:
    pedidos = list(venta.pedidos.select_related("cliente", "empresa").order_by("pk"))
    empresa = _empresa(venta, pedidos)
    clientes = [p.cliente for p in pedidos if p.cliente]
    numeros = [p.numero_pedido for p in pedidos if p.numero_pedido]
    return DatosGuia(
        remitente_nombre=empresa.nombre if empresa else "",
        remitente_nit=empresa.nit if empresa else "",
        remitente_telefono=empresa.telefono if empresa else "",
        remitente_direccion=empresa.direccion if empresa else "",
        destinatario_nombre=_primero([p.nombre_recibe for p in pedidos] + [c.nombre for c in clientes]),
        destinatario_documento=_documento(pedidos),
        destinatario_telefono=_primero([c.telefono for c in clientes]),
        destinatario_direccion=_primero([p.direccion_entrega for p in pedidos]
                                        + [c.direccion for c in clientes]),
        pedidos=", ".join(numeros) or f"Venta #{venta.pk}",
        fecha=venta.fecha.strftime("%d/%m/%Y") if venta.fecha else "",
        logo=logo_data_uri(empresa),
    )
