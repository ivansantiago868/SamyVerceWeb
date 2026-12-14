"""
tests/test_publicar_pieza.py
Endpoint que publica en el catálogo una pieza diseñada en local (/pieza-nueva):
recibe datos del laminado, renders y el 3MF.
"""
import io
import shutil
import tempfile

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image
from rest_framework.test import APIClient

from apps.produccion.models import Figura, FiguraImagen, InventarioPieza, VariablesFijas

URL = "/api/v1/importar/pieza-local/"
MEDIA_TEMPORAL = tempfile.mkdtemp()
ZIP_3MF = b"PK\x03\x04" + b"\x00" * 64


def png(nombre: str = "render.png") -> SimpleUploadedFile:
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), "white").save(buffer, format="PNG")
    return SimpleUploadedFile(nombre, buffer.getvalue(), content_type="image/png")


def archivo_3mf(contenido: bytes = ZIP_3MF) -> SimpleUploadedFile:
    return SimpleUploadedFile("elevador_A1.3mf", contenido, content_type="application/octet-stream")


@override_settings(MEDIA_ROOT=MEDIA_TEMPORAL)
class PublicarPiezaLocalTest(TestCase):

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_TEMPORAL, ignore_errors=True)

    def setUp(self):
        VariablesFijas.objects.create(pk=1, valor_hora_trabajo=0, costo_empaque=0)
        self.admin = User.objects.create_superuser("admin", "admin@example.com", "clave-test-123")
        self.api = APIClient()
        self.api.force_authenticate(self.admin)

    def datos(self, **cambios) -> dict:
        base = {
            "nombre": "Elevador para monitor JVC TM-550U",
            "descripcion": "Inclina el monitor 17.5°.",
            "categoria": "Hogar",
            "gramos": 61.0,
            "horas": 1.355,
            "imagenes": [png("frente.png"), png("lateral.png")],
            "archivo_3mf": archivo_3mf(),
        }
        return {**base, **cambios}

    def test_requiere_autenticacion(self):
        resp = APIClient().post(URL, self.datos(), format="multipart")
        self.assertEqual(resp.status_code, 401)

    def test_requiere_permiso_para_crear_figuras(self):
        sin_permiso = User.objects.create_user("vendedor", "v@example.com", "clave-test-123")
        api = APIClient()
        api.force_authenticate(sin_permiso)
        resp = api.post(URL, self.datos(), format="multipart")
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(Figura.objects.count(), 0)

    def test_crea_figura_con_imagenes_3mf_y_categoria(self):
        resp = self.api.post(URL, self.datos(), format="multipart")

        self.assertEqual(resp.status_code, 201, resp.data)
        figura = Figura.objects.get(pk=resp.data["figura_id"])
        self.assertEqual(figura.nombre, "Elevador para monitor JVC TM-550U")
        self.assertEqual(figura.descripcion, "Inclina el monitor 17.5°.")
        self.assertEqual(list(figura.categorias.values_list("nombre", flat=True)), ["Hogar"])
        self.assertEqual(figura.archivos_3mf.count(), 1)
        imagenes = list(figura.imagenes.all())
        self.assertEqual(len(imagenes), 2)
        self.assertTrue(all(i.modo_carrusel == FiguraImagen.NORMAL for i in imagenes))
        pieza = InventarioPieza.objects.get(pk=resp.data["pieza_id"])
        self.assertAlmostEqual(float(pieza.peso_gramos), 61.0)
        self.assertGreater(resp.data["precio_venta"], 0)

    def test_la_figura_aparece_en_el_catalogo_publico(self):
        resp = self.api.post(URL, self.datos(), format="multipart")
        nombres = [f["nombre"] for f in APIClient().get("/api/v1/figuras/publico/").data]
        self.assertIn("Elevador para monitor JVC TM-550U", nombres)
        self.assertEqual(resp.status_code, 201)

    def test_rechaza_sin_imagenes(self):
        resp = self.api.post(URL, self.datos(imagenes=[]), format="multipart")
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(Figura.objects.count(), 0)

    def test_rechaza_3mf_que_no_es_zip(self):
        resp = self.api.post(URL, self.datos(archivo_3mf=archivo_3mf(b"no soy un zip")), format="multipart")
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(Figura.objects.count(), 0)


@override_settings(MEDIA_ROOT=MEDIA_TEMPORAL)
class PublicarDesdeScriptLocalTest(TestCase):
    """El cuerpo multipart que arma herramientas/pieza_nueva/publicar.py lo entiende el endpoint."""

    def setUp(self):
        VariablesFijas.objects.create(pk=1, valor_hora_trabajo=0, costo_empaque=0)
        self.api = APIClient()
        self.api.force_authenticate(User.objects.create_superuser("admin", "a@example.com", "clave-test-123"))

    def test_multipart_del_script_crea_la_figura(self):
        import sys
        from pathlib import Path
        from django.conf import settings
        sys.path.insert(0, str(Path(settings.BASE_DIR) / "herramientas" / "pieza_nueva"))
        from publicar import armar_multipart, campos_de_ficha

        with tempfile.TemporaryDirectory() as tmp:
            render = Path(tmp) / "pieza_frente.png"
            render.write_bytes(png().read())
            modelo = Path(tmp) / "pieza_A1.3mf"
            modelo.write_bytes(ZIP_3MF)
            ficha = {"nombre": "Pieza local", "categoria": "Hogar", "gramos": 20, "horas": 0.5}
            cuerpo, tipo = armar_multipart(campos_de_ficha(ficha, None, None),
                                           [("imagenes", render), ("archivo_3mf", modelo)])

        resp = self.api.generic("POST", URL, cuerpo, content_type=tipo)
        self.assertEqual(resp.status_code, 201, resp.data)
        figura = Figura.objects.get(pk=resp.data["figura_id"])
        self.assertEqual(figura.imagenes.count(), 1)
        self.assertEqual(figura.archivos_3mf.count(), 1)


LLAVE_TEST = "k" * 48


@override_settings(MEDIA_ROOT=MEDIA_TEMPORAL, PIEZA_LOCAL_API_KEY=LLAVE_TEST, PIEZA_LOCAL_USUARIO="maker")
class LlavePiezaLocalTest(TestCase):
    """Publicar con X-Pieza-Local-Key en vez de JWT."""

    def setUp(self):
        VariablesFijas.objects.create(pk=1, valor_hora_trabajo=0, costo_empaque=0)
        User.objects.create_superuser("maker", "maker@example.com", "clave-test-123")

    def publicar(self, **encabezados):
        datos = {"nombre": "Portacartas", "gramos": 10.0, "horas": 1.0,
                 "imagenes": [png()], "archivo_3mf": archivo_3mf()}
        return APIClient().post(URL, datos, format="multipart", **encabezados)

    def test_llave_correcta_publica_como_el_usuario_configurado(self):
        resp = self.publicar(HTTP_X_PIEZA_LOCAL_KEY=LLAVE_TEST)
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertTrue(Figura.objects.filter(pk=resp.json()["figura_id"]).exists())

    def test_llave_incorrecta_responde_401(self):
        resp = self.publicar(HTTP_X_PIEZA_LOCAL_KEY="x" * 48)
        self.assertEqual(resp.status_code, 401)
        self.assertFalse(Figura.objects.exists())

    def test_sin_llave_ni_token_responde_401(self):
        self.assertEqual(self.publicar().status_code, 401)

    @override_settings(PIEZA_LOCAL_API_KEY="")
    def test_servidor_sin_llave_configurada_rechaza(self):
        resp = self.publicar(HTTP_X_PIEZA_LOCAL_KEY=LLAVE_TEST)
        self.assertEqual(resp.status_code, 401)

    @override_settings(PIEZA_LOCAL_USUARIO="no-existe")
    def test_usuario_configurado_inexistente_rechaza(self):
        resp = self.publicar(HTTP_X_PIEZA_LOCAL_KEY=LLAVE_TEST)
        self.assertEqual(resp.status_code, 401)

    def test_llave_no_sirve_en_otros_endpoints(self):
        resp = APIClient().get("/api/v1/figuras/", HTTP_X_PIEZA_LOCAL_KEY=LLAVE_TEST)
        self.assertIn(resp.status_code, (401, 403))


def url_3mf(figura_id: int) -> str:
    return f"/api/v1/importar/pieza-local/{figura_id}/3mf/"


@override_settings(MEDIA_ROOT=MEDIA_TEMPORAL, PIEZA_LOCAL_API_KEY=LLAVE_TEST, PIEZA_LOCAL_USUARIO="maker")
class ReemplazarArchivo3MFTest(TestCase):
    """Cambiar el 3MF de una figura ya publicada, por ejemplo por un kit de varias placas."""

    def setUp(self):
        VariablesFijas.objects.create(pk=1, valor_hora_trabajo=0, costo_empaque=0)
        User.objects.create_superuser("maker", "maker@example.com", "clave-test-123")
        datos = {"nombre": "Portacartas", "gramos": 10.0, "horas": 1.0,
                 "imagenes": [png()], "archivo_3mf": archivo_3mf()}
        resp = APIClient().post(URL, datos, format="multipart", HTTP_X_PIEZA_LOCAL_KEY=LLAVE_TEST)
        self.figura = Figura.objects.get(pk=resp.json()["figura_id"])

    def reemplazar(self, figura_id=None, contenido=ZIP_3MF, **encabezados):
        archivo = SimpleUploadedFile("kit_A1.3mf", contenido, content_type="application/octet-stream")
        return APIClient().put(url_3mf(figura_id or self.figura.pk), {"archivo_3mf": archivo},
                               format="multipart", **encabezados)

    def test_reemplaza_el_3mf_anterior_por_el_nuevo(self):
        resp = self.reemplazar(HTTP_X_PIEZA_LOCAL_KEY=LLAVE_TEST)

        self.assertEqual(resp.status_code, 200, resp.content)
        archivos = list(self.figura.archivos_3mf.all())
        self.assertEqual([a.nombre for a in archivos], ["kit_A1.3mf"])

    def test_sin_llave_responde_401_y_no_cambia_nada(self):
        resp = self.reemplazar()
        self.assertEqual(resp.status_code, 401)
        self.assertEqual(list(self.figura.archivos_3mf.values_list("nombre", flat=True)), ["elevador_A1.3mf"])

    def test_rechaza_archivo_que_no_es_3mf_y_conserva_el_anterior(self):
        resp = self.reemplazar(contenido=b"no soy un zip", HTTP_X_PIEZA_LOCAL_KEY=LLAVE_TEST)
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(list(self.figura.archivos_3mf.values_list("nombre", flat=True)), ["elevador_A1.3mf"])

    def test_figura_inexistente_responde_404(self):
        resp = self.reemplazar(figura_id=99999, HTTP_X_PIEZA_LOCAL_KEY=LLAVE_TEST)
        self.assertEqual(resp.status_code, 404)

    def test_requiere_permiso_para_cambiar_figuras(self):
        User.objects.create_user("vendedor", "v@example.com", "clave-test-123")
        with override_settings(PIEZA_LOCAL_USUARIO="vendedor"):
            resp = self.reemplazar(HTTP_X_PIEZA_LOCAL_KEY=LLAVE_TEST)
        self.assertEqual(resp.status_code, 403)
