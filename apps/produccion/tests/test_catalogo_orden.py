"""
tests/test_catalogo_orden.py
Catálogo público: las figuras de videojuegos van al final; el resto, por nombre.
"""
from django.test import TestCase

from apps.produccion.models import CategoriaFigura, Figura


class OrdenCatalogoPublicoTest(TestCase):

    def setUp(self):
        gaming = CategoriaFigura.objects.create(nombre="Video Juegos")
        hogar  = CategoriaFigura.objects.create(nombre="Hogar")
        for nombre, categorias in (
            ("Amiibo stand", [gaming]),
            ("Bandeja", [hogar]),
            ("Control holder", [gaming, hogar]),
            ("Zapatera", [hogar]),
            ("Maceta", []),
        ):
            figura = Figura.objects.create(nombre=nombre)
            figura.categorias.set(categorias)

    def _nombres(self):
        return [f["nombre"] for f in self.client.get("/api/v1/figuras/publico/").json()]

    def test_videojuegos_quedan_al_final_y_cada_grupo_por_nombre(self):
        self.assertEqual(self._nombres(), ["Bandeja", "Maceta", "Zapatera", "Amiibo stand", "Control holder"])

    def test_figura_con_dos_categorias_no_se_duplica(self):
        self.assertEqual(self._nombres().count("Control holder"), 1)
