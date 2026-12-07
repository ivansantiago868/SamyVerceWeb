"""
tests/test_catalogo_logo.py
Logo del catálogo: el del cliente si tiene; si no, el de la empresa.
"""
import io
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image

from apps.produccion.admin.recursos import ClienteForm
from apps.produccion.models import Cliente, Empresa
from apps.produccion.views.pdf_catalogo_figuras import _logo_cliente

MEDIA_TEMPORAL = tempfile.mkdtemp(prefix="test_catalogo_logo_")
LOGO_EMPRESA = "empresas/logos/empresa.png"
LOGO_CLIENTE = "clientes/logos/cliente.png"


@override_settings(MEDIA_ROOT=MEDIA_TEMPORAL, MEDIA_URL="/media/",
                   DEFAULT_FILE_STORAGE="django.core.files.storage.FileSystemStorage")
class LogoCatalogoTest(TestCase):

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_TEMPORAL, ignore_errors=True)

    def setUp(self):
        self.empresa = Empresa.objects.create(nombre="SamyVerce", logo=LOGO_EMPRESA)

    def _publico(self, cliente):
        return self.client.get(f"/api/v1/clientes/{cliente.pk}/publico/").json()

    def test_api_publica_devuelve_logo_del_cliente(self):
        cliente = Cliente.objects.create(empresa=self.empresa, nombre="Tienda Ana", logo=LOGO_CLIENTE)

        datos = self._publico(cliente)

        self.assertEqual(datos["nombre"], "Tienda Ana")
        self.assertTrue(datos["logo"].endswith(LOGO_CLIENTE))

    def test_cliente_sin_logo_usa_el_de_la_empresa(self):
        cliente = Cliente.objects.create(empresa=self.empresa, nombre="Sin logo")

        self.assertTrue(self._publico(cliente)["logo"].endswith(LOGO_EMPRESA))

    def test_api_publica_no_expone_datos_privados(self):
        cliente = Cliente.objects.create(empresa=self.empresa, nombre="Privado", email="x@example.com",
                                         documento="123", comision=10)

        self.assertEqual(set(self._publico(cliente)), {"nombre", "logo"})

    def test_pagina_del_catalogo_muestra_logo_de_la_empresa(self):
        resp = self.client.get("/")

        self.assertContains(resp, f'data-defecto="/media/{LOGO_EMPRESA}"')

    def test_pagina_sin_logos_muestra_el_icono(self):
        Empresa.objects.update(logo="")

        resp = self.client.get("/")

        self.assertContains(resp, 'class="brand-logo oculto-marca"')
        self.assertContains(resp, 'class="brand-icon" id="brand-icon"')

    def test_pdf_usa_logo_del_cliente_solo_si_tiene(self):
        con_logo = Cliente.objects.create(empresa=self.empresa, nombre="Con", logo=LOGO_CLIENTE)
        sin_logo = Cliente.objects.create(empresa=self.empresa, nombre="Sin")

        self.assertTrue(_logo_cliente(str(con_logo.pk)).endswith(LOGO_CLIENTE))
        self.assertEqual(_logo_cliente(str(sin_logo.pk)), "")
        self.assertEqual(_logo_cliente(None), "")

    def test_formulario_de_cliente_rechaza_formato_no_admitido(self):
        buf = io.BytesIO()
        Image.new("RGB", (40, 40)).save(buf, "GIF")
        archivo = SimpleUploadedFile("logo.gif", buf.getvalue(), content_type="image/gif")

        form = ClienteForm(data={"nombre": "Ana", "comision": 0}, files={"logo": archivo})

        self.assertFalse(form.is_valid())
        self.assertIn("Formato no admitido", str(form.errors["logo"]))
