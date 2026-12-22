"""
views/taller_calculadora.py
Calculadora del panel del taller. El precio lo da el mismo cotizador de siempre
(services/cotizador.py); el 3MF laminado se lee en el navegador y no se sube.
"""
from django import forms
from django.contrib.admin.views.decorators import staff_member_required
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from apps.produccion.controllers.cotizador_controller import CotizadorController
from apps.produccion.models import Impresora
from apps.produccion.services.taller import empresa_del_usuario

MINUTOS_POR_HORA = 60

# (clave del desglose del cotizador, texto para el usuario)
CONCEPTOS = (
    ("costo_material", "Filamento"),
    ("costo_energia", "Luz"),
    ("costo_tiempo", "Tu trabajo"),
    ("costo_empaque", "Empaque"),
    ("amortizacion_fallos", "Reserva para fallos"),
    ("depreciacion_pieza", "Desgaste de la impresora"),
    ("mantenimiento_preventivo", "Mantenimiento"),
)


class CalculadoraForm(forms.Form):
    gramos = forms.FloatField(min_value=0.1, max_value=100000, label="Gramos de filamento")
    horas = forms.IntegerField(min_value=0, max_value=1000, required=False, label="Horas")
    minutos = forms.IntegerField(min_value=0, max_value=59, required=False, label="Minutos")
    piezas = forms.IntegerField(min_value=1, max_value=10000, initial=1, label="¿Cuántas piezas salen?")
    trabajo_minutos = forms.IntegerField(
        min_value=0, max_value=10000, required=False, label="Trabajo manual (minutos)",
        help_text="Quitar soportes, lijar o armar, en total.")
    empaques = forms.IntegerField(min_value=0, max_value=100, required=False, label="Empaques por pieza")
    impresora = forms.ModelChoiceField(queryset=Impresora.objects.none(), required=False,
                                       label="Impresora", empty_label="La de tus variables fijas")

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        empresa = empresa_del_usuario(usuario)
        impresoras = Impresora.objects.filter(activa=True)
        self.fields["impresora"].queryset = \
            impresoras if empresa is None else impresoras.filter(empresa=empresa)

    def clean(self):
        datos = super().clean()
        if not self.errors and not (datos.get("horas") or datos.get("minutos")):
            self.add_error("minutos", "Escribe cuánto tarda la impresión.")
        return datos

    def primer_error(self) -> str:
        campo, errores = next(iter(self.errors.items()))
        return f"{self.fields[campo].label}: {errores[0]}"


def _datos_para_cotizar(datos: dict) -> dict:
    """Reparte los totales de la impresión entre las piezas que salen."""
    piezas = datos["piezas"]
    horas = (datos["horas"] or 0) + (datos["minutos"] or 0) / MINUTOS_POR_HORA
    return {
        "nombre_pieza": "Calculadora",
        "cantidad": piezas,
        "peso_gramos": datos["gramos"] / piezas,
        "tiempo_impresion_horas": horas / piezas,
        "tiempo_postproceso_horas": (datos["trabajo_minutos"] or 0) / MINUTOS_POR_HORA / piezas,
        "costo_empaque_override": datos["empaques"] or 0,
        "impresora_id": datos["impresora"].pk if datos["impresora"] else None,
    }


@staff_member_required
@require_GET
def calculadora(request):
    return render(request, "taller/calculadora.html", {
        "pestana": "calculadora", "form": CalculadoraForm(usuario=request.user),
        "puede_crear": request.user.has_perm("produccion.add_pedido")
        and request.user.has_perm("produccion.view_pedido"),
    })


@staff_member_required
@require_GET
def precio(request):
    form = CalculadoraForm(request.GET, usuario=request.user)
    if not form.is_valid():
        return JsonResponse({"error": form.primer_error()}, status=400)
    try:
        cotizacion = CotizadorController.cotizar_lote(_datos_para_cotizar(form.cleaned_data), user=request.user)
    except ValueError:
        return JsonResponse({"error": "Faltan las Variables Fijas. Créalas en el admin."}, status=424)
    except ZeroDivisionError:
        return JsonResponse({"error": "Revisa las Variables Fijas: la vida útil no puede ser 0 "
                                      "ni la ganancia 100 %."}, status=424)
    resultado = cotizacion["resultado"]
    precio_pieza, costo = resultado["precio_venta_sugerido"], resultado["costo_total_real"]
    return JsonResponse({
        "precio": precio_pieza,
        "costo": costo,
        "ganancia": round(precio_pieza - costo, 2),
        "piezas": form.cleaned_data["piezas"],
        "total": cotizacion["escala"]["precio_total_lote"],
        "desglose": [{"concepto": texto, "valor": cotizacion["desglose"][clave]}
                     for clave, texto in CONCEPTOS if cotizacion["desglose"][clave]],
    })
