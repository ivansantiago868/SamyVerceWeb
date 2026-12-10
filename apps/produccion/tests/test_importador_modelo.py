"""
tests/test_importador_modelo.py
Pruebas de services/importador_modelo.py (crea Pieza + Figura desde un modelo).
"""
import shutil
import tempfile
from unittest.mock import MagicMock, patch

from django.test import TestCase, override_settings

from apps.produccion.models import (
    CategoriaFigura, EtiquetaFigura, Figura, FiguraArchivo3MF, FiguraImagen, FiguraPieza, InventarioPieza,
    VariablesFijas,
)
from apps.produccion.services.importador_modelo import (
    ModeloDuplicadoError, OpcionesCotizacion, cotizar_modelo, crear_figura_desde_modelo,
    reintentar_imagenes_pendientes,
)
from apps.produccion.services.makerworld import modelo_manual, parsear_payload
from apps.produccion.tests.test_makerworld import payload_ejemplo

PNG_1PX = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"
    b"\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00"
    b"\x00\x00\x00IEND\xaeB`\x82"
)
MEDIA_TEMPORAL = tempfile.mkdtemp()


def respuesta_imagen(contenido=PNG_1PX, tipo="image/png"):
    resp = MagicMock()
    resp.headers = {"Content-Type": tipo}
    resp.raw.read.return_value = contenido
    resp.raise_for_status.return_value = None
    return resp


@override_settings(MEDIA_ROOT=MEDIA_TEMPORAL)
class ImportadorModeloTest(TestCase):

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_TEMPORAL, ignore_errors=True)

    def setUp(self):
        self.variables = VariablesFijas.objects.create(valor_hora_trabajo=0, costo_empaque=0)
        self.opciones = OpcionesCotizacion(variables=self.variables)
        self.modelo = parsear_payload(payload_ejemplo())

    def test_cotiza_ejemplo_de_la_guia(self):
        r = cotizar_modelo(self.modelo, self.opciones)
        self.assertEqual(r.costo_material, 7280.0)
        self.assertEqual(r.costo_total_real, 9563.95)
        self.assertEqual(r.precio_venta_sugerido, 15000)

    def test_crea_pieza_figura_y_relacion(self):
        resultado = crear_figura_desde_modelo(
            self.modelo, empresa=None, opciones=self.opciones, descargar_imagenes=False,
        )
        pieza = resultado.pieza
        self.assertEqual(float(pieza.peso_gramos), 91.0)
        self.assertEqual(float(pieza.tiempo_impresion_horas), 3.36)
        self.assertEqual(float(pieza.costo_total_real), 9563.95)
        self.assertEqual(float(pieza.precio_venta_sugerido), 15000)
        self.assertEqual(pieza.url_referencia, "https://makerworld.com/models/3174389#profileId-3589313")

        figura = Figura.objects.get(pk=resultado.figura.pk)
        self.assertEqual(figura.nombre, self.modelo.titulo)
        self.assertEqual(figura.descripcion, "Soporte modular & minimalista")
        self.assertTrue(FiguraPieza.objects.filter(figura=figura, pieza=pieza, cantidad=1).exists())
        self.assertEqual(figura.precio_total, 15000)
        self.assertEqual(
            sorted(figura.categorias.values_list("nombre", flat=True)),
            ["Herramientas", "Organizadores"],
        )
        self.assertEqual(figura.etiquetas.count(), 2)

    def test_reutiliza_categorias_y_etiquetas_existentes(self):
        CategoriaFigura.objects.create(nombre="organizadores")
        EtiquetaFigura.objects.create(nombre="Porta Sombreros")
        crear_figura_desde_modelo(self.modelo, empresa=None, opciones=self.opciones,
                                  descargar_imagenes=False)
        self.assertEqual(CategoriaFigura.objects.count(), 2)
        self.assertEqual(EtiquetaFigura.objects.count(), 2)

    def test_rechaza_duplicado(self):
        crear_figura_desde_modelo(self.modelo, empresa=None, opciones=self.opciones,
                                  descargar_imagenes=False)
        with self.assertRaises(ModeloDuplicadoError):
            crear_figura_desde_modelo(self.modelo, empresa=None, opciones=self.opciones,
                                      descargar_imagenes=False)
        self.assertEqual(InventarioPieza.objects.count(), 1)

    def test_manual_sin_url_permite_repetir(self):
        manual = modelo_manual("Llavero", 10, 0.5)
        crear_figura_desde_modelo(manual, empresa=None, opciones=self.opciones)
        crear_figura_desde_modelo(manual, empresa=None, opciones=self.opciones)
        self.assertEqual(Figura.objects.count(), 2)
        self.assertIsNone(InventarioPieza.objects.first().url_referencia)

    @patch("apps.produccion.services.importador_modelo.requests.get")
    def test_descarga_imagenes_sin_ia(self, mock_get):
        mock_get.return_value = respuesta_imagen()
        with patch("apps.produccion.services.vertex_imagen.procesar_en_background") as ia:
            resultado = crear_figura_desde_modelo(self.modelo, empresa=None, opciones=self.opciones)
            ia.assert_not_called()
        self.assertEqual(resultado.descargas.imagenes_creadas, 1)
        self.assertEqual(FiguraImagen.objects.filter(figura=resultado.figura).count(), 1)
        mock_get.assert_called_once()
        self.assertFalse(mock_get.call_args.kwargs["allow_redirects"])

    @patch("apps.produccion.services.importador_modelo.requests.get")
    def test_imagen_invalida_no_tumba_la_importacion(self, mock_get):
        mock_get.return_value = respuesta_imagen(b"<html>", tipo="text/html")
        resultado = crear_figura_desde_modelo(self.modelo, empresa=None, opciones=self.opciones)
        self.assertEqual(resultado.descargas.imagenes_creadas, 0)
        self.assertEqual(len(resultado.descargas.errores), 1)
        self.assertTrue(Figura.objects.filter(pk=resultado.figura.pk).exists())

    @patch("apps.produccion.services.importador_modelo.requests.get")
    def test_imagen_con_tipo_generico_se_reconoce_por_contenido(self, mock_get):
        # El CDN de MakerWorld responde "application/octet-stream" para sus JPG/PNG.
        mock_get.return_value = respuesta_imagen(PNG_1PX, tipo="application/octet-stream")
        resultado = crear_figura_desde_modelo(self.modelo, empresa=None, opciones=self.opciones)
        self.assertEqual(resultado.descargas.imagenes_creadas, 1)
        imagen = FiguraImagen.objects.get(figura=resultado.figura)
        self.assertTrue(imagen.imagen.name.endswith(".png"))

    @patch("apps.produccion.services.importador_modelo.requests.get")
    def test_guarda_las_imagenes_que_fallaron_para_reintentar(self, mock_get):
        mock_get.return_value = respuesta_imagen(b"<html>", tipo="text/html")
        resultado = crear_figura_desde_modelo(self.modelo, empresa=None, opciones=self.opciones)
        figura = Figura.objects.get(pk=resultado.figura.pk)
        self.assertEqual(figura.imagenes_pendientes, list(self.modelo.imagenes))

    @patch("apps.produccion.services.importador_modelo.requests.get")
    def test_reintentar_descarga_las_pendientes_y_limpia_la_lista(self, mock_get):
        mock_get.return_value = respuesta_imagen(b"<html>", tipo="text/html")
        figura = crear_figura_desde_modelo(self.modelo, empresa=None, opciones=self.opciones).figura
        mock_get.return_value = respuesta_imagen()
        resultado = reintentar_imagenes_pendientes(figura)
        figura.refresh_from_db()
        self.assertEqual(resultado.imagenes_creadas, 1)
        self.assertEqual(figura.imagenes_pendientes, [])
        self.assertEqual(FiguraImagen.objects.filter(figura=figura).count(), 1)

    @patch("apps.produccion.services.importador_modelo.requests.get")
    def test_contenido_que_no_es_imagen_se_rechaza_aunque_diga_image(self, mock_get):
        mock_get.return_value = respuesta_imagen(b"<html>hola</html>", tipo="image/jpeg")
        resultado = crear_figura_desde_modelo(self.modelo, empresa=None, opciones=self.opciones)
        self.assertEqual(resultado.descargas.imagenes_creadas, 0)
        self.assertEqual(len(resultado.descargas.errores), 1)


ZIP_3MF = b"PK\x03\x04" + b"\x00" * 64
URL_3MF = "https://makerworld.bblmw.com/makerworld/model/X/modelo.3mf?exp=1&key=abc"


@override_settings(MEDIA_ROOT=MEDIA_TEMPORAL)
class Importador3MFTest(TestCase):

    def setUp(self):
        self.opciones = OpcionesCotizacion(
            variables=VariablesFijas.objects.create(valor_hora_trabajo=0, costo_empaque=0),
        )

    def _modelo(self, **cambios):
        datos = payload_ejemplo(imagenes=[], archivo_3mf={"nombre": "Skiped V2.3mf", "url": URL_3MF})
        return parsear_payload({**datos, **cambios})

    @patch("apps.produccion.services.importador_modelo.requests.get")
    def test_descarga_y_guarda_3mf(self, mock_get):
        mock_get.return_value = respuesta_imagen(ZIP_3MF, tipo="application/octet-stream")
        resultado = crear_figura_desde_modelo(self._modelo(), empresa=None, opciones=self.opciones)
        self.assertEqual(resultado.descargas.archivos_3mf_creados, 1)
        archivo = FiguraArchivo3MF.objects.get(figura=resultado.figura)
        self.assertEqual(archivo.nombre, "Skiped V2.3mf")

    @patch("apps.produccion.services.importador_modelo.requests.get")
    def test_3mf_invalido_se_reporta_sin_tumbar(self, mock_get):
        mock_get.return_value = respuesta_imagen(b"<html>login</html>", tipo="text/html")
        resultado = crear_figura_desde_modelo(self._modelo(), empresa=None, opciones=self.opciones)
        self.assertEqual(resultado.descargas.archivos_3mf_creados, 0)
        self.assertIn("3MF", resultado.descargas.errores[0])
        self.assertEqual(FiguraArchivo3MF.objects.count(), 0)

    @patch("apps.produccion.services.importador_modelo.requests.get")
    def test_no_sigue_redireccion_a_dominio_no_permitido(self, mock_get):
        redireccion = MagicMock(status_code=302, headers={"Location": "http://169.254.169.254/x"})
        mock_get.return_value = redireccion
        resultado = crear_figura_desde_modelo(self._modelo(), empresa=None, opciones=self.opciones)
        self.assertEqual(mock_get.call_count, 1)
        self.assertIn("dominio no permitido", resultado.descargas.errores[0])

    @patch("apps.produccion.services.importador_modelo.requests.get")
    def test_3mf_subido_tiene_prioridad(self, mock_get):
        from django.core.files.uploadedfile import SimpleUploadedFile
        subido = SimpleUploadedFile("mio.3mf", ZIP_3MF)
        resultado = crear_figura_desde_modelo(self._modelo(), empresa=None, opciones=self.opciones,
                                              archivo_3mf_subido=subido)
        mock_get.assert_not_called()
        self.assertEqual(FiguraArchivo3MF.objects.get(figura=resultado.figura).nombre, "mio.3mf")

    @patch("apps.produccion.services.importador_modelo.threading.Thread")
    def test_en_segundo_plano_lanza_hilo(self, mock_thread):
        resultado = crear_figura_desde_modelo(self._modelo(), empresa=None, opciones=self.opciones,
                                              en_segundo_plano=True)
        self.assertTrue(resultado.descargas_en_segundo_plano)
        mock_thread.return_value.start.assert_called_once()
