"""El formulario del admin debe mostrar un enlace de descarga útil para cada 3MF."""
from django.test import SimpleTestCase

from apps.produccion.admin.mixins import DragDropFileWidget
from apps.produccion.models import FiguraArchivo3MF, InventarioPieza

ID_DRIVE = "1AbCdEfGhIjKlMnOpQrStUvWxYz_0123-4"
URL_DESCARGA = f"https://drive.google.com/uc?export=download&amp;id={ID_DRIVE}"


class WidgetArchivo3MFTest(SimpleTestCase):
    def _html(self, valor) -> str:
        return DragDropFileWidget().render("archivo", valor, {})

    def test_archivo_en_drive_enlaza_a_la_descarga_directa(self):
        html = self._html(FiguraArchivo3MF(archivo=ID_DRIVE).archivo)

        self.assertIn(URL_DESCARGA, html)
        self.assertNotIn("lh3.googleusercontent.com", html)

    def test_archivo_en_drive_muestra_su_nombre_y_no_el_id(self):
        html = self._html(FiguraArchivo3MF(archivo=ID_DRIVE, nombre="N64_Cart.3mf").archivo)

        self.assertIn(">N64_Cart.3mf</a>", html)
        self.assertNotIn(f">{ID_DRIVE}<", html)

    def test_archivo_en_drive_sin_nombre_muestra_texto_de_descarga(self):
        html = self._html(FiguraArchivo3MF(archivo=ID_DRIVE).archivo)

        self.assertIn(">Descargar 3MF</a>", html)

    def test_escapa_el_nombre_del_archivo(self):
        html = self._html(FiguraArchivo3MF(archivo=ID_DRIVE, nombre="<script>x</script>").archivo)

        self.assertNotIn("<script>x", html)

    def test_archivo_local_conserva_su_ruta(self):
        html = self._html(FiguraArchivo3MF(archivo="figuras/3mf/caja.3mf").archivo)

        self.assertIn("figuras/3mf/caja.3mf", html)
        self.assertNotIn("drive.google.com", html)

    def test_archivo_de_pieza_en_drive_tambien_se_descarga(self):
        html = self._html(InventarioPieza(archivo_3mf=ID_DRIVE).archivo_3mf)

        self.assertIn(URL_DESCARGA, html)

    def test_sin_archivo_no_muestra_enlace(self):
        self.assertNotIn("Archivo actual", self._html(None))
