"""
tests/test_guia_envio.py
Datos del sticker de guía de envío y vista del admin de ventas.
"""
import datetime

from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.urls import reverse

from apps.produccion.models import Cliente, Empresa, Pedido, PerfilUsuario, Venta
from apps.produccion.services.guia_envio import datos_guia


def crear_venta(empresa=None, **pedido_kwargs):
    venta = Venta.objects.create(empresa=empresa, fecha=datetime.date(2026, 12, 4))
    pedido = Pedido.objects.create(empresa=empresa, cantidad=2, **pedido_kwargs)
    venta.pedidos.add(pedido)
    return venta


class DatosGuiaTest(TestCase):

    def setUp(self):
        self.empresa = Empresa.objects.create(nombre="Taller 3D", nit="900123", telefono="3001112233",
                                              direccion="Calle 1 # 2-3")
        self.cliente = Cliente.objects.create(empresa=self.empresa, nombre="Cliente Ejemplo",
                                              tipo_documento="CC", documento="123456",
                                              telefono="3104445566", direccion="Carrera 9 # 8-7")

    def test_toma_remitente_de_la_empresa_y_destinatario_del_cliente(self):
        venta = crear_venta(self.empresa, cliente=self.cliente, numero_pedido="P-001",
                            descripcion="Llavero")

        guia = datos_guia(venta)

        self.assertEqual(guia.remitente_nombre, "Taller 3D")
        self.assertEqual(guia.remitente_nit, "900123")
        self.assertEqual(guia.destinatario_nombre, "Cliente Ejemplo")
        self.assertEqual(guia.destinatario_documento, "CC 123456")
        self.assertEqual(guia.destinatario_telefono, "3104445566")
        self.assertEqual(guia.destinatario_direccion, "Carrera 9 # 8-7")
        self.assertEqual(guia.pedidos, "P-001")
        self.assertEqual(guia.fecha, "04/12/2026")

    def test_prefiere_datos_de_entrega_del_checkout(self):
        venta = crear_venta(self.empresa, cliente=self.cliente, nombre_recibe="Ana Recibe",
                            direccion_entrega="Av. Siempre Viva 742")

        guia = datos_guia(venta)

        self.assertEqual(guia.destinatario_nombre, "Ana Recibe")
        self.assertEqual(guia.destinatario_direccion, "Av. Siempre Viva 742")

    def test_sin_numero_de_pedido_usa_el_de_la_venta(self):
        venta = crear_venta(self.empresa)

        self.assertEqual(datos_guia(venta).pedidos, f"Venta #{venta.pk}")

    def test_empresa_desde_el_pedido_si_la_venta_no_tiene(self):
        venta = crear_venta(None)
        pedido = venta.pedidos.first()
        Pedido.objects.filter(pk=pedido.pk).update(empresa=self.empresa)

        self.assertEqual(datos_guia(venta).remitente_nombre, "Taller 3D")

    def test_venta_sin_datos_no_falla(self):
        guia = datos_guia(crear_venta(None))

        self.assertEqual(guia.remitente_nombre, "")
        self.assertEqual(guia.destinatario_nombre, "")



class GuiaViewTest(TestCase):

    def setUp(self):
        self.empresa = Empresa.objects.create(nombre="Taller 3D")
        self.otra = Empresa.objects.create(nombre="Otra empresa")
        self.venta = crear_venta(self.empresa, numero_pedido="P-777", nombre_recibe="Ana <b>Recibe</b>")

    def test_url_registrada(self):
        self.assertEqual(reverse("admin:venta-guia", args=[5]), "/admin/produccion/venta/5/guia/")

    def test_superusuario_ve_el_sticker_con_datos_escapados(self):
        admin = User.objects.create_superuser("admin", "admin@example.com", "clave-test-123")
        self.client.force_login(admin)

        resp = self.client.get(reverse("admin:venta-guia", args=[self.venta.pk]))

        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "P-777")
        self.assertContains(resp, "Ana &lt;b&gt;Recibe&lt;/b&gt;")
        self.assertContains(resp, "js/guia_termica.js")

    def test_requiere_login(self):
        resp = self.client.get(reverse("admin:venta-guia", args=[self.venta.pk]))

        self.assertEqual(resp.status_code, 302)

    def test_usuario_de_otra_empresa_no_ve_la_venta(self):
        usuario = User.objects.create_user("otro", password="clave-test-123", is_staff=True)
        usuario.groups.add(Group.objects.get_or_create(name="Maker")[0])
        PerfilUsuario.objects.update_or_create(usuario=usuario, defaults={"empresa": self.otra})
        self.client.force_login(usuario)

        resp = self.client.get(reverse("admin:venta-guia", args=[self.venta.pk]))

        self.assertEqual(resp.status_code, 404)

    def test_boton_en_el_listado_de_ventas(self):
        admin = User.objects.create_superuser("admin", "admin@example.com", "clave-test-123")
        self.client.force_login(admin)

        resp = self.client.get(reverse("admin:produccion_venta_changelist"))

        self.assertContains(resp, reverse("admin:venta-guia", args=[self.venta.pk]))


class LogoGuiaTest(TestCase):
    """Logo de la empresa como data URI PNG en gris para el sticker."""

    @staticmethod
    def _png_color(modo="RGBA", tam=(1200, 400)):
        import io

        from PIL import Image

        buf = io.BytesIO()
        Image.new(modo, tam, (200, 30, 90, 255) if modo == "RGBA" else (200, 30, 90)).save(buf, "PNG")
        return buf.getvalue()

    def test_sin_empresa_o_sin_logo_devuelve_vacio(self):
        from apps.produccion.services.guia_logo import logo_data_uri

        self.assertEqual(logo_data_uri(None), "")
        self.assertEqual(logo_data_uri(Empresa(nombre="Sin logo")), "")

    def test_convierte_a_png_gris_y_reduce_tamano(self):
        import base64
        import io
        from unittest import mock

        from PIL import Image

        from apps.produccion.services import guia_logo

        empresa = Empresa(nombre="Con logo", logo="empresas/logos/logo.png")
        with mock.patch.object(guia_logo, "_bytes_logo", return_value=self._png_color()):
            uri = guia_logo.logo_data_uri(empresa)

        self.assertTrue(uri.startswith("data:image/png;base64,"))
        with Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1]))) as img:
            self.assertEqual(img.mode, "L")
            self.assertLessEqual(img.width, guia_logo.MAX_ANCHO_LOGO_PX)
            self.assertLessEqual(img.height, guia_logo.MAX_ALTO_LOGO_PX)

    def test_logo_que_falla_no_rompe_la_guia(self):
        from unittest import mock

        from apps.produccion.services import guia_logo

        empresa = Empresa(nombre="Logo roto", logo="empresas/logos/roto.png")
        with mock.patch.object(guia_logo, "_bytes_logo", side_effect=OSError("sin red")):
            self.assertEqual(guia_logo.logo_data_uri(empresa), "")
        with mock.patch.object(guia_logo, "_bytes_logo", return_value=b"no es una imagen"):
            self.assertEqual(guia_logo.logo_data_uri(empresa), "")

    def test_la_vista_incluye_el_logo_en_la_pagina(self):
        from unittest import mock

        from apps.produccion.services import guia_envio

        venta = crear_venta(Empresa.objects.create(nombre="Taller"))
        admin = User.objects.create_superuser("admin", "admin@example.com", "clave-test-123")
        self.client.force_login(admin)
        with mock.patch.object(guia_envio, "logo_data_uri", return_value="data:image/png;base64,QUJD"):
            resp = self.client.get(reverse("admin:venta-guia", args=[venta.pk]))

        self.assertContains(resp, 'id="g-logo"')
        self.assertContains(resp, "data:image/png;base64,QUJD")
