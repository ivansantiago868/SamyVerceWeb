"""
tests/test_vertex_ruta_local.py
La IA debe poder leer imágenes guardadas en disco local (.url = "/media/...").
"""
import os
import tempfile

from django.test import SimpleTestCase, override_settings

from apps.produccion.services.vertex_imagen import _ruta_local

MEDIA = tempfile.mkdtemp()


@override_settings(MEDIA_URL="/media/", MEDIA_ROOT=MEDIA)
class RutaLocalTest(SimpleTestCase):

    def test_convierte_media_url_en_ruta_de_disco(self):
        esperado = os.path.join(os.path.realpath(MEDIA), "figuras", "empresa_0", "figura_21", "x.jpg")
        self.assertEqual(_ruta_local("/media/figuras/empresa_0/figura_21/x.jpg"), esperado)

    def test_deja_igual_otras_rutas(self):
        self.assertEqual(_ruta_local("/tmp/otra.jpg"), "/tmp/otra.jpg")

    def test_bloquea_salir_de_media_root(self):
        with self.assertRaises(ValueError):
            _ruta_local("/media/../../etc/passwd")
