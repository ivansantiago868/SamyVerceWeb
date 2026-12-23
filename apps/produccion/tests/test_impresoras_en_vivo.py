"""Impresoras en vivo: lo que reporta el puente del taller y cómo se ve en el panel."""
import datetime

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.produccion.models import Empresa, EstadoImpresora, Impresora, PerfilUsuario

LLAVE = "l" * 40
REPORTE = {
    "estado": "imprimiendo", "trabajo": "Soporte <b>PS5</b>", "avance": 42, "minutos_restantes": 95,
    "capa": 84, "capas": 200, "temp_boquilla": 220, "temp_cama": 65, "codigo_error": "",
    "filamentos": [{"ranura": 1, "tipo": "PLA", "color": "#FF0000", "restante": 80, "en_uso": True},
                   {"ranura": 2, "tipo": "PLA", "color": "#000000", "restante": None, "en_uso": False}],
}


def crear_impresora(empresa: Empresa, nombre: str, **extra) -> Impresora:
    return Impresora.objects.create(empresa=empresa, nombre=nombre, costo=1, vida_util_horas=1,
                                    costo_mantenimiento_anual=1, **extra)


@override_settings(PUENTE_IMPRESORAS_KEY=LLAVE)
class Base(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(nombre="Propia")
        self.a1 = crear_impresora(self.empresa, "Bambu A1")

    def reportar(self, llave=LLAVE, pk=None, **cambios):
        return self.client.post(reverse("puente-impresora", args=[pk or self.a1.pk]), {**REPORTE, **cambios},
                                content_type="application/json", HTTP_X_PUENTE_KEY=llave)


class ReporteTest(Base):
    def test_guarda_y_actualiza_la_misma_fila(self):
        self.assertEqual(self.reportar().status_code, 204)
        self.assertEqual(self.reportar(avance=50).status_code, 204)
        en_vivo = EstadoImpresora.objects.get()
        self.assertEqual((en_vivo.impresora, en_vivo.avance, en_vivo.minutos_restantes), (self.a1, 50, 95))
        self.assertEqual(en_vivo.filamentos[0]["color"], "#FF0000")

    def test_rechaza_llave_ausente_o_equivocada(self):
        for llave in ("", "x" * 40, "ñ"):
            self.assertEqual(self.reportar(llave=llave).status_code, 401, llave)
        self.assertFalse(EstadoImpresora.objects.exists())

    def test_sin_llave_configurada_queda_apagado(self):
        for configurada in ("", "corta"):
            with override_settings(PUENTE_IMPRESORAS_KEY=configurada):
                self.assertEqual(self.reportar(llave=configurada).status_code, 401)

    def test_impresora_que_no_existe(self):
        self.assertEqual(self.reportar(pk=99999).status_code, 404)

    def test_valida_los_datos(self):
        self.assertEqual(self.reportar(avance=140).status_code, 400)
        self.assertEqual(self.reportar(estado="volando").status_code, 400)
        malo = [{"ranura": 1, "tipo": "PLA", "color": "red;background:url(x)", "restante": 1, "en_uso": True}]
        self.assertEqual(self.reportar(filamentos=malo).status_code, 400)

    def test_un_reporte_parcial_no_conserva_datos_viejos(self):
        self.reportar()
        respuesta = self.client.post(reverse("puente-impresora", args=[self.a1.pk]), {"estado": "apagada"},
                                     content_type="application/json", HTTP_X_PUENTE_KEY=LLAVE)
        self.assertEqual(respuesta.status_code, 204)
        en_vivo = EstadoImpresora.objects.get()
        self.assertEqual((en_vivo.trabajo, en_vivo.avance, en_vivo.minutos_restantes), ("", 0, None))


class PanelTest(Base):
    def setUp(self):
        super().setUp()
        self.usuario = get_user_model().objects.create_user("maker", password="x", is_staff=True)
        PerfilUsuario.objects.update_or_create(usuario=self.usuario, defaults={"empresa": self.empresa})
        self.usuario.user_permissions.add(Permission.objects.get(codename="view_impresora"))
        self.client.force_login(self.usuario)

    def tarjetas(self):
        return self.client.get(reverse("taller:impresoras_tarjetas"))

    def test_muestra_avance_y_escapa_el_nombre_del_trabajo(self):
        self.reportar()
        r = self.tarjetas()
        self.assertContains(r, "42%")
        self.assertContains(r, "1 h 35 min")
        self.assertContains(r, "Soporte &lt;b&gt;PS5&lt;/b&gt;")
        self.assertContains(r, "Capa 84 de 200")

    def test_sin_reportes_recientes_dice_sin_senal(self):
        self.reportar()
        viejo = timezone.now() - datetime.timedelta(minutes=10)
        EstadoImpresora.objects.update(reportado_en=viejo)
        r = self.tarjetas()
        self.assertContains(r, "Sin señal")
        self.assertNotContains(r, "42%")

    def test_impresora_nunca_conectada(self):
        self.assertContains(self.tarjetas(), "Sin conectar")

    def test_no_muestra_las_de_otra_empresa_ni_las_inactivas(self):
        crear_impresora(Empresa.objects.create(nombre="Ajena"), "Ajena X")
        crear_impresora(self.empresa, "Jubilada", activa=False)
        r = self.client.get(reverse("taller:impresoras"))
        self.assertContains(r, "Bambu A1")
        self.assertNotContains(r, "Ajena X")
        self.assertNotContains(r, "Jubilada")

    def test_exige_permiso(self):
        self.usuario.user_permissions.clear()
        self.assertEqual(self.tarjetas().status_code, 403)
        self.client.logout()
        self.assertEqual(self.tarjetas().status_code, 302)

    def test_inicio_avisa_si_una_fallo(self):
        self.usuario.user_permissions.add(Permission.objects.get(codename="view_pedido"))
        self.reportar(estado="fallida", codigo_error="0300_8003")
        r = self.client.get(reverse("taller:inicio"))
        self.assertContains(r, "Bambu A1: Falló")
        self.assertContains(r, "0300_8003")

    def test_inicio_sin_permiso_no_muestra_impresoras(self):
        self.usuario.user_permissions.set([Permission.objects.get(codename="view_pedido")])
        self.reportar()
        r = self.client.get(reverse("taller:inicio"))
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, "Bambu A1")
