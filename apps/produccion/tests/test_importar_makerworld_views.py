"""
tests/test_importar_makerworld_views.py
Pruebas de la vista del admin y del endpoint API de importación.
"""
import base64
import json

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.produccion.models import Figura, InventarioPieza, VariablesFijas
from apps.produccion.tests.test_makerworld import payload_ejemplo

URL_ADMIN = "/admin/produccion/figura/importar-makerworld/"
URL_API = "/api/v1/importar/makerworld/"


def codificar(payload: dict) -> str:
    return base64.b64encode(json.dumps(payload).encode("utf-8")).decode()


class BaseImportarTest(TestCase):

    def setUp(self):
        VariablesFijas.objects.create(pk=1, valor_hora_trabajo=0, costo_empaque=0)
        self.admin = User.objects.create_superuser("admin", "admin@example.com", "clave-test-123")
        # Sin imágenes para no tocar la red en estas pruebas.
        self.payload = payload_ejemplo(imagenes=[])


class AdminImportarViewTest(BaseImportarTest):

    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)

    def test_url_registrada(self):
        self.assertEqual(reverse("admin:figuras_importar_makerworld"), URL_ADMIN)

    def test_requiere_login(self):
        self.client.logout()
        resp = self.client.get(URL_ADMIN)
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/admin/login/", resp["Location"])

    def test_get_sin_datos_muestra_formulario_y_marcador(self):
        resp = self.client.get(URL_ADMIN)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Importar a SamyVerce")
        self.assertContains(resp, "javascript:")
        self.assertIsNone(resp.context["cotizacion"])

    def test_get_con_datos_del_marcador_muestra_cotizacion(self):
        resp = self.client.get(URL_ADMIN, {"d": codificar(self.payload)})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context["cotizacion"]["resultado"]["precio_venta_sugerido"], 15000)
        self.assertContains(resp, "MakerWorld Exclusive License")
        self.assertContains(resp, "Crear pieza y figura")

    def test_get_con_json_pegado_muestra_cotizacion(self):
        resp = self.client.get(URL_ADMIN, {"d": json.dumps(self.payload)})
        self.assertEqual(resp.context["cotizacion"]["resultado"]["precio_venta_sugerido"], 15000)
        self.assertContains(resp, "Cargar datos pegados")

    def test_get_con_datos_invalidos_muestra_error(self):
        resp = self.client.get(URL_ADMIN, {"d": "basura!!"})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "No se pudieron leer los datos del modelo")

    def _post(self, **extra):
        datos = {
            "payload": codificar(self.payload),
            "nombre": self.payload["titulo"],
            "url": self.payload["url"],
            "gramos": "91", "horas": "3.36",
            "postproceso_horas": "0", "empaques": "0",
            "accion": "crear",
            **extra,
        }
        return self.client.post(URL_ADMIN, datos)

    def test_crear_exige_confirmar_licencia(self):
        resp = self._post()
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Confirma que revisaste la licencia")
        self.assertEqual(Figura.objects.count(), 0)

    def test_crear_figura_y_redirigir(self):
        resp = self._post(confirmo_licencia="on")
        figura = Figura.objects.get()
        self.assertRedirects(resp, reverse("admin:produccion_figura_change", args=[figura.pk]),
                             fetch_redirect_response=False)
        self.assertEqual(float(figura.precio_total), 15000)

    def test_crear_respeta_valores_editados(self):
        self._post(confirmo_licencia="on", nombre="Porta gorras", gramos="100")
        pieza = InventarioPieza.objects.get()
        self.assertEqual(pieza.nombre, "Porta gorras")
        self.assertEqual(float(pieza.peso_gramos), 100.0)

    def test_crear_duplicado_muestra_error(self):
        self._post(confirmo_licencia="on")
        resp = self._post(confirmo_licencia="on")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "ya fue importado")
        self.assertEqual(Figura.objects.count(), 1)

    def test_recalcular_no_crea(self):
        resp = self._post(accion="recalcular", postproceso_horas="1")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(Figura.objects.count(), 0)
        self.assertEqual(resp.context["cotizacion"]["desglose"]["costo_tiempo"], 0)

    def test_manual_sin_marcador(self):
        resp = self.client.post(URL_ADMIN, {
            "nombre": "Llavero", "gramos": "10", "horas": "0.5",
            "postproceso_horas": "0", "empaques": "0", "accion": "crear",
        })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Figura.objects.get().nombre, "Llavero")

    def test_usuario_sin_permiso(self):
        sin_permiso = User.objects.create_user("staff", password="clave-test-123", is_staff=True)
        self.client.force_login(sin_permiso)
        self.assertEqual(self.client.get(URL_ADMIN).status_code, 403)


class ApiImportarViewTest(BaseImportarTest):

    def setUp(self):
        super().setUp()
        self.api = APIClient()
        self.api.force_authenticate(self.admin)

    def test_requiere_autenticacion(self):
        resp = APIClient().post(URL_API, {"modelo": self.payload}, format="json")
        self.assertEqual(resp.status_code, 401)

    def test_solo_cotizar(self):
        resp = self.api.post(URL_API, {"modelo": self.payload, "solo_cotizar": True}, format="json")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["cotizacion"]["resultado"]["precio_venta_sugerido"], 15000)
        self.assertEqual(Figura.objects.count(), 0)

    def test_crear_con_licencia_confirmada(self):
        resp = self.api.post(URL_API, {"modelo": self.payload, "confirmo_licencia": True}, format="json")
        self.assertEqual(resp.status_code, 201)
        self.assertTrue(Figura.objects.filter(pk=resp.data["figura_id"]).exists())

    def test_crear_sin_confirmar_licencia(self):
        resp = self.api.post(URL_API, {"modelo": self.payload}, format="json")
        self.assertEqual(resp.status_code, 400)

    def test_duplicado_409(self):
        self.api.post(URL_API, {"modelo": self.payload, "confirmo_licencia": True}, format="json")
        resp = self.api.post(URL_API, {"modelo": self.payload, "confirmo_licencia": True}, format="json")
        self.assertEqual(resp.status_code, 409)

    def test_manual(self):
        resp = self.api.post(URL_API, {"nombre": "Llavero", "gramos": 10, "horas": 0.5}, format="json")
        self.assertEqual(resp.status_code, 201)

    def test_faltan_datos(self):
        resp = self.api.post(URL_API, {"nombre": "Llavero"}, format="json")
        self.assertEqual(resp.status_code, 400)

    def test_modelo_invalido(self):
        resp = self.api.post(URL_API, {"modelo": payload_ejemplo(url="https://x.com/1")}, format="json")
        self.assertEqual(resp.status_code, 400)


class AdminSubir3MFTest(BaseImportarTest):

    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)

    def _post(self, archivo):
        return self.client.post(URL_ADMIN, {
            "nombre": "Llavero", "gramos": "10", "horas": "0.5",
            "postproceso_horas": "0", "empaques": "0", "accion": "crear", "archivo_3mf": archivo,
        })

    def test_sube_3mf_manual(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from apps.produccion.models import FiguraArchivo3MF
        resp = self._post(SimpleUploadedFile("llavero.3mf", b"PK\x03\x04" + b"\x00" * 32))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(FiguraArchivo3MF.objects.get().nombre, "llavero.3mf")

    def test_rechaza_archivo_que_no_es_3mf(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        resp = self._post(SimpleUploadedFile("llavero.3mf", b"no soy zip"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "no parece un 3MF")
        self.assertEqual(Figura.objects.count(), 0)

    def test_preview_avisa_si_falta_3mf(self):
        payload = payload_ejemplo(imagenes=[], aviso_3mf="Por favor, inicie sesión para descargar modelos.")
        resp = self.client.get(URL_ADMIN, {"d": codificar(payload)})
        self.assertContains(resp, "El 3MF no vino con el marcador")
        self.assertContains(resp, "inicie sesión")


class AdminCargarPorPostTest(BaseImportarTest):
    """El marcador manda los datos tras el # y la página los reenvía por POST (sin límite de URL)."""

    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)

    def test_cargar_payload_grande_por_post(self):
        imagenes = [f"https://makerworld.bblmw.com/makerworld/model/X/design/{i:032d}.png" for i in range(20)]
        payload = payload_ejemplo(imagenes=imagenes, archivo_3mf={
            "nombre": "GuachaPola.3mf",
            "url": "https://makerworld.bblmw.com/makerworld/model/X/f.3mf?exp=1&key=" + "k" * 600,
        })
        datos = codificar(payload)
        self.assertGreater(len(datos), 4094)  # habría dado "URI Too Long" por GET
        resp = self.client.post(URL_ADMIN, {"accion": "cargar", "payload": datos})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context["cotizacion"]["resultado"]["precio_venta_sugerido"], 15000)
        self.assertEqual(len(resp.context["base"].imagenes), 20)
        self.assertContains(resp, "GuachaPola.3mf")
        self.assertEqual(Figura.objects.count(), 0)

    def test_cargar_datos_invalidos_muestra_error(self):
        resp = self.client.post(URL_ADMIN, {"accion": "cargar", "payload": "basura!!"})
        self.assertContains(resp, "No se pudieron leer los datos del modelo")
        self.assertEqual(Figura.objects.count(), 0)

    def test_pagina_reenvia_datos_del_hash(self):
        resp = self.client.get(URL_ADMIN)
        self.assertContains(resp, 'id="mw-cargar-hash"')

    def test_bookmarklet_usa_hash(self):
        from apps.produccion.services.makerworld import construir_bookmarklet
        js = construir_bookmarklet("https://samy.example/x/")
        self.assertIn("#d=", js)
        self.assertNotIn("?d=", js)
