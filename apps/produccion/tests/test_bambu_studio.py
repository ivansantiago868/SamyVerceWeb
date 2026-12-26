"""Botón «Abrir en Bambu Studio» de los pedidos."""
from urllib.parse import unquote

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import SimpleTestCase, TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.produccion.models import Empresa, Figura, FiguraArchivo3MF, Pedido
from apps.produccion.services.bambu_studio import enlace_bambu_studio

ID_DRIVE = "1AbCdEfGhIjKlMnOpQrStUvWxYz012345"


def abrir(enlace: str) -> tuple[str, str]:
    """Lo mismo que hace Bambu Studio con el enlace: decodifica y parte en «&name=»."""
    esquema = "bambustudioopen://"
    assert enlace.startswith(esquema)
    descarga, _, nombre = unquote(enlace[len(esquema):]).partition("&name=")
    return descarga, nombre


class EnlaceTest(SimpleTestCase):
    def test_lleva_la_descarga_y_un_nombre_terminado_en_3mf(self):
        url = f"https://drive.google.com/uc?export=download&id={ID_DRIVE}"
        self.assertEqual(abrir(enlace_bambu_studio(url, "Soporte PS5.3mf")), (url, "soporte-ps5.3mf"))
        self.assertEqual(abrir(enlace_bambu_studio(url, "Muñeco v1.2"))[1], "muneco-v12.3mf")

    def test_el_nombre_no_puede_alterar_la_descarga(self):
        url = "https://x.co/a?b=1"
        self.assertEqual(abrir(enlace_bambu_studio(url, "../../a&name=b/c")), (url, "anamebc.3mf"))
        self.assertEqual(abrir(enlace_bambu_studio(url, "¿?"))[1], "modelo.3mf")


class TarjetaTest(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(nombre="Propia")
        self.figura = Figura.objects.create(empresa=self.empresa, nombre="Soporte")
        self.pedido = Pedido.objects.create(empresa=self.empresa, figura=self.figura, cantidad=1)
        self.client.force_login(get_user_model().objects.create_superuser("jefe", password="x"))

    def pagina(self):
        return self.client.get(reverse("taller:pedidos"))

    def agregar(self, nombre=""):
        return FiguraArchivo3MF.objects.create(figura=self.figura, archivo=ID_DRIVE, nombre=nombre)

    def test_muestra_un_boton_por_archivo(self):
        self.agregar("Base.3mf")
        self.agregar("Tapa.3mf")
        r = self.pagina()
        self.assertContains(r, "bambustudioopen://", count=2)
        self.assertContains(r, "Tapa.3mf")

    def test_sin_3mf_o_sin_figura_no_hay_boton(self):
        Pedido.objects.create(empresa=self.empresa, descripcion="A mano", cantidad=1)
        self.assertNotContains(self.pagina(), "bambustudioopen://")

    def test_ya_impreso_no_muestra_boton(self):
        self.agregar()
        Pedido.objects.filter(pk=self.pedido.pk).update(estado=Pedido.Estado.LISTO)
        self.assertNotContains(self.pagina(), "bambustudioopen://")

    def test_mas_pedidos_no_hacen_mas_consultas(self):
        self.agregar()
        self.pagina()
        with CaptureQueriesContext(connection) as con_uno:
            self.pagina()
        for _ in range(3):
            Pedido.objects.create(empresa=self.empresa, figura=self.figura, cantidad=1)
        with CaptureQueriesContext(connection) as con_cuatro:
            self.assertContains(self.pagina(), "bambustudioopen://", count=4)
        self.assertEqual(len(con_uno), len(con_cuatro))
