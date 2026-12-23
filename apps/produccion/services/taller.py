"""
services/taller.py
Reglas del panel del taller (/taller/): columnas del tablero, orden de los
estados, alertas de entrega y de filamento, y las consultas limitadas a la
empresa del usuario.
"""
import datetime
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum

from apps.produccion.models import Insumo, Pedido
from apps.produccion.services.whatsapp import enlace_whatsapp

Estado = Pedido.Estado

# Gramos por debajo de los cuales un rollo se marca como "se está acabando".
UMBRAL_FILAMENTO_BAJO = Decimal("150")
# Días antes de la entrega en que la tarjeta se pinta ámbar.
DIAS_AVISO_ENTREGA = 1

COLUMNAS = {
    "por_hacer":  {"titulo": "Por hacer",  "estados": (Estado.PENDIENTE, Estado.EN_COLA)},
    "en_proceso": {"titulo": "En proceso", "estados": (Estado.IMPRIMIENDO, Estado.POSTPROCESO)},
    "listos":     {"titulo": "Listos",     "estados": (Estado.LISTO,)},
}

ORDEN_ESTADOS = (
    Estado.PENDIENTE, Estado.EN_COLA, Estado.IMPRIMIENDO,
    Estado.POSTPROCESO, Estado.LISTO, Estado.ENTREGADO,
)

# Etapas de la barra de avance de cada tarjeta.
ETAPAS = ("Por hacer", "En proceso", "Listo", "Entregado")
ESTADOS_CERRADOS = (Estado.ENTREGADO, Estado.CANCELADO)
# Todavía no se cobran: rechazados o esperando la confirmación del taller.
ESTADOS_SIN_COBRO = (Estado.CANCELADO, Estado.POR_CONFIRMAR)


class Alerta(str, Enum):
    VENCIDA = "vencida"
    PRONTO = "pronto"


def columna_de(estado: str) -> str | None:
    """Clave de la columna del tablero donde va un estado (None si está cerrado)."""
    for clave, columna in COLUMNAS.items():
        if estado in columna["estados"]:
            return clave
    return None


def siguiente_estado(estado: str) -> str | None:
    if estado not in ORDEN_ESTADOS or estado == ORDEN_ESTADOS[-1]:
        return None
    return ORDEN_ESTADOS[ORDEN_ESTADOS.index(estado) + 1]


def etapa_de(estado: str) -> int:
    """Índice en ETAPAS (0 a 3) para pintar la barra de avance."""
    if estado == Estado.ENTREGADO:
        return 3
    if estado == Estado.LISTO:
        return 2
    return 1 if columna_de(estado) == "en_proceso" else 0


def alerta_entrega(fecha: datetime.date | None, estado: str, hoy: datetime.date) -> Alerta | None:
    if fecha is None or estado in (Estado.LISTO, *ESTADOS_CERRADOS):
        return None
    if fecha < hoy:
        return Alerta.VENCIDA
    if (fecha - hoy).days <= DIAS_AVISO_ENTREGA:
        return Alerta.PRONTO
    return None


def es_filamento_bajo(gramos: Decimal) -> bool:
    return Decimal(0) < gramos < UMBRAL_FILAMENTO_BAJO


def empresa_del_usuario(usuario):
    """Misma regla que el admin (EmpresaMixin): el superusuario ve todas las empresas."""
    if usuario.is_superuser:
        return None
    perfil = getattr(usuario, "perfil", None)
    return getattr(perfil, "empresa", None)


def _de_la_empresa(queryset, usuario):
    empresa = empresa_del_usuario(usuario)
    return queryset if empresa is None else queryset.filter(empresa=empresa)


def pedidos_del_usuario(usuario):
    consulta = Pedido.objects.select_related("cliente", "figura", "color", "tipo")
    return _de_la_empresa(consulta, usuario)


@dataclass(frozen=True)
class Solicitud:
    """Un carrito del catálogo web: uno o varios pedidos que se confirman juntos."""
    pedidos: tuple[Pedido, ...]

    @property
    def principal(self) -> Pedido:
        return self.pedidos[0]

    @property
    def total(self) -> float:
        return sum(p.precio_total for p in self.pedidos)

    @property
    def telefono(self) -> str:
        cliente = self.principal.cliente
        return self.principal.telefono_contacto or (cliente.telefono if cliente else "")

    @property
    def whatsapp(self) -> str:
        pedido = self.principal
        nombre = pedido.nombre_recibe or (pedido.cliente.nombre if pedido.cliente else "")
        productos = ", ".join(f"{p.cantidad} × {p.figura.nombre if p.figura else p.descripcion}"
                              for p in self.pedidos)
        return enlace_whatsapp(self.telefono, f"Hola {nombre}, recibimos tu pedido {pedido.numero_pedido}: "
                                              f"{productos}. ")


def agrupar_solicitudes(pedidos) -> list[Solicitud]:
    """Junta por número de pedido y cliente; sin número, cada pedido va solo."""
    grupos: dict[tuple, list[Pedido]] = {}
    for pedido in pedidos:
        clave = (pedido.numero_pedido, pedido.cliente_id) if pedido.numero_pedido else (pedido.pk,)
        grupos.setdefault(clave, []).append(pedido)
    return [Solicitud(tuple(grupo)) for grupo in grupos.values()]


def insumos_del_usuario(usuario):
    return _de_la_empresa(Insumo.objects.select_related("material__tipo"), usuario)


def resumen_rollo(insumo: Insumo) -> dict:
    inicial = float(insumo.cantidad_inicial or 0)
    queda = float(insumo.cantidad_final or 0)
    porcentaje = round(queda * 100 / inicial) if inicial > 0 else 100
    return {
        "id": insumo.pk,
        "producto": insumo.producto,
        "tipo": insumo.material.tipo.nombre if insumo.material_id else "",
        "color": insumo.color or "#9ca3af",
        "gramos": round(queda),
        "porcentaje": min(porcentaje, 100),
        "bajo": es_filamento_bajo(insumo.cantidad_final),
        "activo": insumo.activo,
    }
