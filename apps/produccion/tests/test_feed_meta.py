"""
tests/test_feed_meta.py
Feed CSV del catálogo para Meta (Facebook / Instagram Commerce Manager).
"""
import csv
import io
import shutil
import tempfile

from django.test import TestCase, override_settings

from apps.produccion.models import Empresa, Figura, FiguraImagen, FiguraPieza, InventarioPieza
from apps.produccion.models.figura import CategoriaFigura

MEDIA_TEMPORAL = tempfile.mkdtemp(prefix="test_feed_meta_")
URL_FEED = "/feeds/meta.csv"
COLUMNAS = ["id", "title", "description", "availability", "condition", "price",
            "link", "image_link", "brand", "additional_image_link", "product_type"]


@override_settings(MEDIA_ROOT=MEDIA_TEMPORAL, MEDIA_URL="/media/",
                   DEFAULT_FILE_STORAGE="django.core.files.storage.FileSystemStorage")
class FeedMetaTest(TestCase):

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_TEMPORAL, ignore_errors=True)

    def setUp(self):
        self.empresa = Empresa.objects.create(nombre="SamyVerce")
        self.pieza = InventarioPieza.objects.create(
            empresa=self.empresa, nombre="Cuerpo", peso_gramos=10,
            tiempo_impresion_horas=1, precio_venta_sugerido=25000,
        )

    def _figura(self, nombre="Dragón", descripcion="Dragón articulado", imagenes=1, con_precio=True):
        figura = Figura.objects.create(empresa=self.empresa, nombre=nombre, descripcion=descripcion)
        if con_precio:
            FiguraPieza.objects.create(figura=figura, pieza=self.pieza, cantidad=2)
        for i in range(imagenes):
            img = FiguraImagen(figura=figura, imagen=f"figuras/{figura.pk}_{i}.jpg",
                               modo_carrusel=FiguraImagen.NORMAL)
            img._skip_ia = True
            img.save()
        return figura

    def _filas(self):
        resp = self.client.get(URL_FEED)
        self.assertEqual(resp.status_code, 200)
        return list(csv.DictReader(io.StringIO(resp.content.decode("utf-8"))))

    def test_feed_es_csv_publico_con_columnas_de_meta(self):
        resp = self.client.get(URL_FEED)

        self.assertEqual(resp.status_code, 200)
        self.assertIn("text/csv", resp["Content-Type"])
        encabezado = next(csv.reader(io.StringIO(resp.content.decode("utf-8"))))
        self.assertEqual(encabezado, COLUMNAS)

    def test_fila_con_datos_de_la_figura(self):
        figura = self._figura()
        CategoriaFigura.objects.create(empresa=self.empresa, nombre="Dragones").figuras.add(figura)

        fila = self._filas()[0]

        self.assertEqual(fila["id"], str(figura.pk))
        self.assertEqual(fila["title"], "Dragón")
        self.assertEqual(fila["description"], "Dragón articulado")
        self.assertEqual(fila["availability"], "in stock")
        self.assertEqual(fila["condition"], "new")
        self.assertEqual(fila["price"], "50000 COP")
        self.assertEqual(fila["link"], f"http://testserver/?figura={figura.pk}")
        self.assertEqual(fila["image_link"], f"http://testserver/media/figuras/{figura.pk}_0.jpg")
        self.assertEqual(fila["brand"], "SamyVerce")
        self.assertEqual(fila["product_type"], "Dragones")

    def test_imagenes_extra_van_en_additional_image_link(self):
        figura = self._figura(imagenes=3)

        extras = self._filas()[0]["additional_image_link"].split(",")

        self.assertEqual(extras, [f"http://testserver/media/figuras/{figura.pk}_{i}.jpg" for i in (1, 2)])

    def test_sin_descripcion_usa_el_nombre(self):
        self._figura(descripcion="")

        self.assertEqual(self._filas()[0]["description"], "Dragón")

    def test_excluye_figuras_sin_imagen_o_sin_precio(self):
        self._figura(nombre="Sin foto", imagenes=0)
        self._figura(nombre="Sin precio", con_precio=False)
        self._figura(nombre="Completa")

        self.assertEqual([f["title"] for f in self._filas()], ["Completa"])

    def test_no_expone_costos(self):
        self._figura()

        contenido = self.client.get(URL_FEED).content.decode("utf-8")

        self.assertNotIn("costo", contenido.lower())
