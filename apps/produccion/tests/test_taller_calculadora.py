"""Calculadora del panel del taller: precio en vivo y paso a un pedido."""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.produccion.models import Empresa, Impresora, PerfilUsuario, VariablesFijas
from apps.produccion.services.cotizador import cotizar


class CalculadoraTallerTest(TestCase):
    def setUp(self):
        self.jefe = get_user_model().objects.create_superuser("jefe", "j@example.com", "x")
        self.client.force_login(self.jefe)
        self.variables, _ = VariablesFijas.objects.get_or_create(pk=1)

    def _precio(self, **datos):
        return self.client.get(reverse("taller:precio"), {
            "gramos": "120", "horas": "6", "minutos": "30", "piezas": "1", **datos})

    def test_la_pagina_carga_y_exige_sesion(self):
        self.assertContains(self.client.get(reverse("taller:calculadora")), "Traer de un 3MF")
        self.client.logout()
        for ruta in ("calculadora", "precio"):
            self.assertEqual(self.client.get(reverse(f"taller:{ruta}")).status_code, 302)

    def test_da_el_mismo_precio_que_el_cotizador(self):
        esperado = cotizar("x", 120, 6.5, variables=self.variables)

        datos = self._precio().json()

        self.assertEqual(datos["precio"], esperado.precio_venta_sugerido)
        self.assertEqual(datos["costo"], esperado.costo_total_real)
        self.assertAlmostEqual(datos["ganancia"], esperado.precio_venta_sugerido - esperado.costo_total_real, 2)

    def test_reparte_la_impresion_entre_las_piezas_que_salen(self):
        una = cotizar("x", 30, 6.5 / 4, tiempo_postproceso_horas=0.5, costo_empaque_override=1,
                      variables=self.variables)

        datos = self._precio(piezas="4", trabajo_minutos="120", empaques="1").json()

        self.assertEqual(datos["precio"], una.precio_venta_sugerido)
        self.assertEqual(datos["total"], una.precio_venta_sugerido * 4)

    def test_el_desglose_suma_el_costo(self):
        datos = self._precio(trabajo_minutos="30", empaques="2").json()

        self.assertAlmostEqual(sum(f["valor"] for f in datos["desglose"]), datos["costo"], delta=0.05)

    def test_rechaza_datos_invalidos(self):
        for cambio in ({"gramos": "0"}, {"gramos": "nan"}, {"gramos": "abc"}, {"piezas": "0"},
                       {"horas": "0", "minutos": "0"}, {"horas": "-1"}):
            with self.subTest(cambio):
                respuesta = self._precio(**cambio)
                self.assertEqual(respuesta.status_code, 400)
                self.assertTrue(respuesta.json()["error"])

    def test_avisa_si_faltan_las_variables_fijas(self):
        VariablesFijas.objects.all().delete()

        respuesta = self._precio()

        self.assertEqual(respuesta.status_code, 424)
        self.assertIn("Variables Fijas", respuesta.json()["error"])

    def test_solo_ofrece_impresoras_activas_de_la_empresa(self):
        propia, ajena = Empresa.objects.create(nombre="Propia"), Empresa.objects.create(nombre="Ajena")
        base = {"costo": 1500000, "vida_util_horas": 5000, "costo_mantenimiento_anual": 200000}
        Impresora.objects.create(nombre="Mi A1", empresa=propia, **base)
        Impresora.objects.create(nombre="A1 vieja", empresa=propia, activa=False, **base)
        otra = Impresora.objects.create(nombre="A1 ajena", empresa=ajena, **base)
        maker = get_user_model().objects.create_user("maker", password="x", is_staff=True)
        PerfilUsuario.objects.update_or_create(usuario=maker, defaults={"empresa": propia})
        self.client.force_login(maker)

        pagina = self.client.get(reverse("taller:calculadora"))

        self.assertContains(pagina, "Mi A1")
        self.assertNotContains(pagina, "A1 vieja")
        self.assertNotContains(pagina, "A1 ajena")
        self.assertEqual(self._precio(impresora=otra.pk).status_code, 400)

    def test_pasar_a_pedido_llena_el_formulario(self):
        respuesta = self.client.get(reverse("taller:pedidos"), {
            "nuevo": "1", "precio": "12000", "cantidad": "6", "descripcion": "Soporte <b>N64</b>"})

        self.assertTrue(respuesta.context["abrir_panel"])
        self.assertContains(respuesta, 'value="12000"')
        self.assertContains(respuesta, 'name="cantidad" value="6"')
        self.assertContains(respuesta, "Soporte &lt;b&gt;N64&lt;/b&gt;")
