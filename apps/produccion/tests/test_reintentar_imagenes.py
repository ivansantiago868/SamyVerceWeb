"""
tests/test_reintentar_imagenes.py
Botón del admin para volver a descargar las imágenes de MakerWorld que fallaron.
"""
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from apps.produccion.models import Empresa, Figura

URL_IMAGEN = "https://makerworld.bblmw.com/makerworld/model/X/design/foto.jpg"


class ReintentarImagenesAdminTest(TestCase):

    def setUp(self):
        self.client.force_login(User.objects.create_superuser("admin", "a@example.com", "x"))
        self.figura = Figura.objects.create(
            empresa=Empresa.objects.create(nombre="SamyVerce"), nombre="Display GameCube",
            imagenes_pendientes=[URL_IMAGEN],
        )
        self.url = reverse("admin:figura-reintentar-imagenes", args=[self.figura.pk])

    def test_ficha_muestra_el_boton_si_hay_imagenes_pendientes(self):
        resp = self.client.get(reverse("admin:produccion_figura_change", args=[self.figura.pk]))
        self.assertContains(resp, "1 imagen no se pudo descargar")
        self.assertContains(resp, self.url)

    def test_ficha_sin_pendientes_no_muestra_el_boton(self):
        Figura.objects.filter(pk=self.figura.pk).update(imagenes_pendientes=[])
        resp = self.client.get(reverse("admin:produccion_figura_change", args=[self.figura.pk]))
        self.assertNotContains(resp, self.url)

    @mock.patch("apps.produccion.services.importador_modelo.threading.Thread")
    def test_post_lanza_la_descarga_en_segundo_plano(self, mock_thread):
        resp = self.client.post(self.url, follow=True)
        self.assertRedirects(resp, reverse("admin:produccion_figura_change", args=[self.figura.pk]))
        mock_thread.return_value.start.assert_called_once()
        self.assertEqual(mock_thread.call_args.kwargs["args"][1], (URL_IMAGEN,))
        self.assertContains(resp, "Descargando 1 imagen")

    def test_get_no_lanza_nada(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)
