"""
views/taller.py
Panel del taller (/taller/): vista diaria pensada para el celular, aparte del
admin. Pedidos en tablero, abonos, nuevo pedido y filamento.
"""
import datetime
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from functools import wraps

from django import forms
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import F, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.produccion.models import Cliente, Figura, Pedido
from apps.produccion.services import taller as reglas
from apps.produccion.services.bambu_studio import ArchivoParaImprimir, archivos_para_imprimir
from apps.produccion.services.estado_pedido import cambiar_estado as cambiar_estado_pedido
from apps.produccion.services.impresoras_en_vivo import tarjetas_de_impresoras
from apps.produccion.templatetags.taller_extras import pesos

Estado = Pedido.Estado
MAX_ABONO = Decimal("999999999")
PROXIMAS_ENTREGAS = 5
MAX_ENTREGADOS = 50
MAX_CLIENTES_SUGERIDOS = 500


def requiere_permiso(permiso: str):
    """Sesión de staff (si no, al login del admin) y el permiso de Django indicado."""
    def decorador(vista):
        @staff_member_required
        @wraps(vista)
        def envoltura(request, *args, **kwargs):
            if not request.user.has_perm(f"produccion.{permiso}"):
                raise PermissionDenied
            return vista(request, *args, **kwargs)
        return envoltura
    return decorador


@dataclass(frozen=True)
class Tarjeta:
    pedido: Pedido
    alerta: str | None
    etapa: int
    siguiente: str | None

    @property
    def descripcion(self) -> str:
        return self.pedido.descripcion

    @property
    def archivos(self) -> tuple[ArchivoParaImprimir, ...]:
        return archivos_para_imprimir(self.pedido)


def _tarjeta(pedido: Pedido, hoy) -> Tarjeta:
    alerta = reglas.alerta_entrega(pedido.fecha_entrega, pedido.estado, hoy)
    return Tarjeta(pedido, alerta.value if alerta else None,
                   reglas.etapa_de(pedido.estado), reglas.siguiente_estado(pedido.estado))


def _por_fecha_de_entrega(pedidos):
    return pedidos.order_by(F("fecha_entrega").asc(nulls_last=True), "-creado_en")


def _buscar(pedidos, termino: str):
    if not termino:
        return pedidos
    return pedidos.filter(
        Q(cliente__nombre__icontains=termino) | Q(cliente__telefono__icontains=termino)
        | Q(figura__nombre__icontains=termino) | Q(descripcion__icontains=termino)
        | Q(numero_pedido__icontains=termino)
    )


def _cobros(pedidos) -> tuple[float, int]:
    saldos = [p.saldo for p in pedidos.exclude(estado__in=reglas.ESTADOS_SIN_COBRO) if p.saldo > 0]
    return sum(saldos), len(saldos)


def _conteos(pedidos) -> dict:
    return {clave: pedidos.filter(estado__in=c["estados"]).count() for clave, c in reglas.COLUMNAS.items()}


class NuevoPedidoForm(forms.Form):
    cliente_nombre = forms.CharField(max_length=255, label="Cliente",
                                     widget=forms.TextInput(attrs={"list": "clientes", "autocomplete": "off",
                                                                   "placeholder": "Escribe un nombre o elige uno"}),
                                     error_messages={"required": "¿Para quién es el pedido?"})
    telefono = forms.CharField(max_length=20, required=False, label="Teléfono")
    descripcion = forms.CharField(label="¿Qué pidió?", widget=forms.Textarea(attrs={"rows": 3}),
                                  error_messages={"required": "Cuéntanos qué pidió el cliente."})
    figura = forms.ModelChoiceField(queryset=Figura.objects.none(), required=False,
                                    label="Figura del catálogo (opcional)",
                                    help_text="Si eliges una, el precio sale del catálogo.")
    cantidad = forms.IntegerField(min_value=1, initial=1, label="Cantidad")
    precio_unidad = forms.DecimalField(min_value=0, max_digits=12, decimal_places=2,
                                       required=False, label="Precio por unidad")
    abonado = forms.DecimalField(min_value=0, max_digits=14, decimal_places=2,
                                 required=False, label="Anticipo")
    fecha_entrega = forms.DateField(required=False, label="Entrega",
                                    widget=forms.DateInput(attrs={"type": "date"}))
    prioridad = forms.ChoiceField(choices=Pedido.Prioridad.choices, initial=Pedido.Prioridad.MEDIO, required=False)

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        empresa = reglas.empresa_del_usuario(usuario)
        figuras = Figura.objects.all() if empresa is None else Figura.objects.filter(empresa=empresa)
        self.fields["figura"].queryset = figuras.order_by("nombre")


def _cliente_para(usuario, nombre: str, telefono: str) -> Cliente | None:
    """Reusa el cliente con ese nombre; si no existe y hay permiso, lo crea."""
    empresa = reglas.empresa_del_usuario(usuario)
    clientes = Cliente.objects.all() if empresa is None else Cliente.objects.filter(empresa=empresa)
    existente = clientes.filter(nombre__iexact=nombre.strip()).first()
    if existente or not usuario.has_perm("produccion.add_cliente"):
        return existente
    return Cliente.objects.create(empresa=empresa, nombre=nombre.strip(), telefono=telefono.strip())


def _nombres_de_clientes(usuario) -> list[str]:
    empresa = reglas.empresa_del_usuario(usuario)
    clientes = Cliente.objects.all() if empresa is None else Cliente.objects.filter(empresa=empresa)
    return list(clientes.order_by("nombre").values_list("nombre", flat=True)[:MAX_CLIENTES_SUGERIDOS])


def _form_desde_calculadora(request) -> NuevoPedidoForm | None:
    """Con ?nuevo=1 el panel se abre con el precio que calculó la calculadora."""
    if request.GET.get("nuevo") != "1" or not request.user.has_perm("produccion.add_pedido"):
        return None
    return NuevoPedidoForm(usuario=request.user, initial={
        "precio_unidad": request.GET.get("precio", ""),
        "cantidad": request.GET.get("cantidad", "1"),
        "descripcion": request.GET.get("descripcion", ""),
    })


def _solicitudes(pedidos) -> list[reglas.Solicitud]:
    return reglas.agrupar_solicitudes(pedidos.filter(estado=Estado.POR_CONFIRMAR).order_by("creado_en", "pk"))


def _contexto_pedidos(request, form=None) -> dict:
    hoy = timezone.localdate()
    todos = reglas.pedidos_del_usuario(request.user).prefetch_related("figura__archivos_3mf")
    termino = request.GET.get("q", "").strip()
    ver = request.GET.get("ver", "")
    encontrados = _por_fecha_de_entrega(_buscar(todos, termino))
    columnas = {
        clave: {"titulo": c["titulo"],
                "pedidos": [_tarjeta(p, hoy) for p in encontrados.filter(estado__in=c["estados"])]}
        for clave, c in reglas.COLUMNAS.items() if ver in ("", clave)
    }
    entregados = []
    if ver == "entregados":
        entregados = [_tarjeta(p, hoy) for p in encontrados.filter(estado=Estado.ENTREGADO)[:MAX_ENTREGADOS]]
    te_deben, con_saldo = _cobros(todos)
    conteos = _conteos(todos)
    return {
        "pestana": "pedidos", "columnas": columnas, "entregados": entregados,
        "solicitudes": _solicitudes(encontrados) if ver in ("", "por_confirmar") else [],
        "total_solicitudes": len(_solicitudes(todos)),
        "conteos": conteos, "total_abiertos": sum(conteos.values()),
        "total_entregados": todos.filter(estado=Estado.ENTREGADO).count(),
        "te_deben": te_deben, "pedidos_con_saldo": con_saldo,
        "q": termino, "ver": ver, "etapas": reglas.ETAPAS,
        "estados": [e for e in Estado.choices if e[0] != Estado.POR_CONFIRMAR], "form": form or NuevoPedidoForm(usuario=request.user),
        "abrir_panel": form is not None,
        "clientes": _nombres_de_clientes(request.user),
        "puede_cambiar": request.user.has_perm("produccion.change_pedido"),
        "puede_crear": request.user.has_perm("produccion.add_pedido"),
    }


@requiere_permiso("view_pedido")
def inicio(request):
    hoy = timezone.localdate()
    todos = reglas.pedidos_del_usuario(request.user)
    abiertos = todos.exclude(estado__in=(*reglas.ESTADOS_CERRADOS, Estado.POR_CONFIRMAR))
    tarjetas = [_tarjeta(p, hoy) for p in _por_fecha_de_entrega(abiertos.exclude(estado=Estado.LISTO))]
    te_deben, con_saldo = _cobros(todos)
    puede_ver_filamento = request.user.has_perm("produccion.view_insumo")
    rollos = reglas.insumos_del_usuario(request.user).filter(cantidad_final__gt=0) if puede_ver_filamento else []
    puede_ver_impresoras = request.user.has_perm("produccion.view_impresora")
    impresoras = tarjetas_de_impresoras(request.user) if puede_ver_impresoras else []
    return render(request, "taller/inicio.html", {
        "pestana": "inicio", "total_solicitudes": len(_solicitudes(todos)),
        "conteos": _conteos(abiertos),
        "vencidos": sum(1 for t in tarjetas if t.alerta == reglas.Alerta.VENCIDA),
        "pronto": sum(1 for t in tarjetas if t.alerta == reglas.Alerta.PRONTO),
        "proximas": [t for t in tarjetas if t.pedido.fecha_entrega][:PROXIMAS_ENTREGAS],
        "te_deben": te_deben, "pedidos_con_saldo": con_saldo,
        "rollos_bajos": [reglas.resumen_rollo(r) for r in rollos if reglas.es_filamento_bajo(r.cantidad_final)],
        "puede_ver_filamento": puede_ver_filamento,
        "puede_ver_impresoras": puede_ver_impresoras, "impresoras": impresoras,
        "con_novedad": [t for t in impresoras if t.requiere_atencion],
    })


@requiere_permiso("view_pedido")
def pedidos(request):
    return render(request, "taller/pedidos.html", _contexto_pedidos(request, _form_desde_calculadora(request)))


@require_POST
@requiere_permiso("add_pedido")
def nuevo_pedido(request):
    form = NuevoPedidoForm(request.POST, usuario=request.user)
    if not form.is_valid():
        return render(request, "taller/pedidos.html", _contexto_pedidos(request, form))
    datos = form.cleaned_data
    with transaction.atomic():
        cliente = _cliente_para(request.user, datos["cliente_nombre"], datos["telefono"])
        if cliente is None:
            form.add_error("cliente_nombre", "Ese cliente no existe y no tienes permiso para crear clientes.")
            return render(request, "taller/pedidos.html", _contexto_pedidos(request, form))
        pedido = Pedido.objects.create(
            empresa=reglas.empresa_del_usuario(request.user), cliente=cliente,
            figura=datos["figura"], descripcion=datos["descripcion"].strip(),
            cantidad=datos["cantidad"], precio_unidad=datos["precio_unidad"] or 0,
            abonado=datos["abonado"] or 0, fecha_entrega=datos["fecha_entrega"],
            prioridad=datos["prioridad"] or Pedido.Prioridad.MEDIO,
        )
    messages.success(request, f"Pedido de {cliente.nombre} guardado.")
    return redirect(f"{reverse('taller:pedidos')}#pedido-{pedido.pk}")


def _volver(request):
    destino = request.POST.get("volver", "")
    if destino and url_has_allowed_host_and_scheme(destino, {request.get_host()}, request.is_secure()):
        return redirect(destino)
    return redirect("taller:pedidos")


def _pedido_del_usuario(request, pk: int) -> Pedido:
    return get_object_or_404(reglas.pedidos_del_usuario(request.user), pk=pk)


def _guardar_estado(request, pedido: Pedido, estado: str) -> None:
    if cambiar_estado_pedido(pedido, estado):
        messages.success(request, f"Pedido #{pedido.pk}: {estado}.")
    else:
        messages.error(request, f"El pedido #{pedido.pk} cambió mientras tanto. Revísalo de nuevo.")


def _responder_solicitud(request, pk: int, estado: str, **cambios) -> int:
    """Aplica el estado a todo el carrito; devuelve cuántos pedidos cambió."""
    pedido = _pedido_del_usuario(request, pk)
    grupos = _solicitudes(reglas.pedidos_del_usuario(request.user).filter(cliente_id=pedido.cliente_id))
    solicitud = next((s for s in grupos if pedido in s.pedidos), None)
    if solicitud is None:
        messages.error(request, "Esa solicitud ya fue respondida.")
        return 0
    with transaction.atomic():
        return sum(cambiar_estado_pedido(p, estado, **cambios) for p in solicitud.pedidos)


@require_POST
@requiere_permiso("change_pedido")
def confirmar(request, pk: int):
    texto = request.POST.get("fecha_entrega", "").strip()
    try:
        fecha = datetime.date.fromisoformat(texto) if texto else None
    except ValueError:
        messages.error(request, "Esa fecha de entrega no es válida.")
        return _volver(request)
    if _responder_solicitud(request, pk, Estado.PENDIENTE, fecha_entrega=fecha):
        messages.success(request, "Pedido confirmado. Ya está en «Por hacer».")
    return _volver(request)


@require_POST
@requiere_permiso("change_pedido")
def rechazar(request, pk: int):
    if _responder_solicitud(request, pk, Estado.CANCELADO):
        messages.success(request, "Solicitud rechazada.")
    return _volver(request)


@require_POST
@requiere_permiso("change_pedido")
def avanzar(request, pk: int):
    pedido = _pedido_del_usuario(request, pk)
    siguiente = reglas.siguiente_estado(pedido.estado)
    if siguiente:
        _guardar_estado(request, pedido, siguiente)
    return _volver(request)


@require_POST
@requiere_permiso("change_pedido")
def cambiar_estado(request, pk: int):
    pedido = _pedido_del_usuario(request, pk)
    estado = request.POST.get("estado", "")
    if estado in Estado.values and estado != Estado.POR_CONFIRMAR:
        _guardar_estado(request, pedido, estado)
    else:
        messages.error(request, "Ese estado no existe.")
    return _volver(request)


def _monto_valido(texto: str) -> Decimal | None:
    """Acepta "20000", "20.000" o "20000,50"; rechaza cero, negativos y texto."""
    try:
        monto = Decimal(texto.replace(".", "").replace(",", ".").strip())
    except (InvalidOperation, AttributeError):
        return None
    return monto if Decimal(0) < monto <= MAX_ABONO else None


@require_POST
@requiere_permiso("change_pedido")
def abonar(request, pk: int):
    pedido = _pedido_del_usuario(request, pk)
    monto = _monto_valido(request.POST.get("monto", ""))
    if monto is None:
        messages.error(request, "Escribe un abono mayor que cero.")
        return _volver(request)
    Pedido.objects.filter(pk=pedido.pk).update(abonado=F("abonado") + monto)
    messages.success(request, f"Abono de {pesos(monto)} registrado en el pedido #{pedido.pk}.")
    return _volver(request)


@requiere_permiso("view_insumo")
def filamento(request):
    rollos = reglas.insumos_del_usuario(request.user).filter(cantidad_final__gt=0).order_by("cantidad_final")
    resumen = [reglas.resumen_rollo(r) for r in rollos]
    return render(request, "taller/filamento.html", {
        "pestana": "filamento", "rollos": resumen,
        "bajos": sum(1 for r in resumen if r["bajo"]),
        "umbral": int(reglas.UMBRAL_FILAMENTO_BAJO),
    })


@staff_member_required
def mas(request):
    return render(request, "taller/mas.html", {"pestana": "mas"})
