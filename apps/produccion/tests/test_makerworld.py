"""
tests/test_makerworld.py
Pruebas del parseo de datos de MakerWorld (services/makerworld.py).
"""
import base64
import json

from django.test import SimpleTestCase

from apps.produccion.services.makerworld import (
    ModeloImportado,
    decodificar_payload,
    modelo_manual,
    parsear_payload,
    url_referencia,
    construir_bookmarklet,
)

URL_EJEMPLO = (
    "https://makerworld.com/es/models/3174389-skiped-v2-wall-mount-hat-holder"
    "#profileId-3589313"
)


def payload_ejemplo(**cambios):
    """Datos reales reducidos del modelo 3174389, perfil 3589313."""
    datos = {
        "url": URL_EJEMPLO,
        "design_id": 3174389,
        "instance_id": 3589313,
        "titulo": "Skiped V2 – Soporte de pared para sombreros",
        "descripcion": "<p>Soporte <strong>modular</strong> &amp; minimalista</p>",
        "gramos": 91,
        "segundos": 12112,
        "perfil": "0.2mm capa, 2 paredes, 15% de relleno",
        "licencia": "MakerWorld Exclusive License",
        "imagenes": [
            "https://makerworld.bblmw.com/makerworld/model/USa6c3b5f06b7d36/design/dc56e2f4e4424463.png",
            "https://evil.example.com/x.png",
            "http://makerworld.bblmw.com/inseguro.png",
        ],
        "categorias": ["Organizadores", "Herramientas"],
        "tags": ["porta sombreros", "montaje en pared"],
        "filamentos": [{"type": "PLA-CF", "color": "#A0A0A0", "usedG": "91"}],
    }
    return {**datos, **cambios}


class ParsearPayloadTest(SimpleTestCase):

    def test_convierte_segundos_a_horas(self):
        modelo = parsear_payload(payload_ejemplo())
        self.assertEqual(modelo.tiempo_horas, 3.36)
        self.assertEqual(modelo.gramos, 91.0)

    def test_extrae_datos_basicos(self):
        modelo = parsear_payload(payload_ejemplo())
        self.assertEqual(modelo.design_id, 3174389)
        self.assertEqual(modelo.instance_id, 3589313)
        self.assertEqual(modelo.titulo, "Skiped V2 – Soporte de pared para sombreros")
        self.assertEqual(modelo.categorias, ("Organizadores", "Herramientas"))
        self.assertEqual(modelo.licencia, "MakerWorld Exclusive License")
        self.assertEqual(modelo.fuente, ModeloImportado.FUENTE_MAKERWORLD)

    def test_descripcion_sin_html(self):
        modelo = parsear_payload(payload_ejemplo())
        self.assertEqual(modelo.descripcion, "Soporte modular & minimalista")

    def test_descripcion_separa_bloques(self):
        modelo = parsear_payload(payload_ejemplo(descripcion="<h2>Titulo</h2><p>Texto <b>uno</b></p>"))
        self.assertEqual(modelo.descripcion, "Titulo Texto uno")

    def test_solo_acepta_imagenes_https_del_cdn_de_makerworld(self):
        modelo = parsear_payload(payload_ejemplo())
        self.assertEqual(len(modelo.imagenes), 1)
        self.assertTrue(modelo.imagenes[0].startswith("https://makerworld.bblmw.com/"))

    def test_filamentos(self):
        modelo = parsear_payload(payload_ejemplo())
        self.assertEqual(modelo.filamentos[0].tipo, "PLA-CF")
        self.assertEqual(modelo.filamentos[0].gramos, 91.0)

    def test_rechaza_url_que_no_es_makerworld(self):
        with self.assertRaisesMessage(ValueError, "MakerWorld"):
            parsear_payload(payload_ejemplo(url="https://printables.com/model/1"))

    def test_rechaza_gramos_o_tiempo_en_cero(self):
        with self.assertRaises(ValueError):
            parsear_payload(payload_ejemplo(gramos=0))
        with self.assertRaises(ValueError):
            parsear_payload(payload_ejemplo(segundos=None))

    def test_rechaza_ids_invalidos(self):
        with self.assertRaises(ValueError):
            parsear_payload(payload_ejemplo(design_id="abc"))

    def test_rechaza_titulo_vacio(self):
        with self.assertRaises(ValueError):
            parsear_payload(payload_ejemplo(titulo="   "))

    def test_url_referencia_canonica(self):
        modelo = parsear_payload(payload_ejemplo())
        self.assertEqual(
            url_referencia(modelo),
            "https://makerworld.com/models/3174389#profileId-3589313",
        )


class DecodificarPayloadTest(SimpleTestCase):

    def test_decodifica_base64_unicode(self):
        original = payload_ejemplo()
        codificado = base64.b64encode(json.dumps(original).encode("utf-8")).decode()
        self.assertEqual(decodificar_payload(codificado), original)

    def test_acepta_json_plano(self):
        self.assertEqual(decodificar_payload('{"a": 1}'), {"a": 1})

    def test_rechaza_basura(self):
        with self.assertRaises(ValueError):
            decodificar_payload("esto-no-es-json-ni-base64")

    def test_rechaza_json_que_no_es_objeto(self):
        with self.assertRaises(ValueError):
            decodificar_payload("[1, 2]")


class ModeloManualTest(SimpleTestCase):

    def test_construye_modelo_manual(self):
        modelo = modelo_manual("Llavero", 12.5, 0.75, "https://printables.com/model/1")
        self.assertEqual(modelo.fuente, ModeloImportado.FUENTE_MANUAL)
        self.assertEqual(modelo.tiempo_horas, 0.75)
        self.assertEqual(url_referencia(modelo), "https://printables.com/model/1")

    def test_manual_sin_url(self):
        modelo = modelo_manual("Llavero", 12.5, 0.75, "")
        self.assertEqual(url_referencia(modelo), "")

    def test_manual_valida_valores(self):
        with self.assertRaises(ValueError):
            modelo_manual("", 10, 1, "")
        with self.assertRaises(ValueError):
            modelo_manual("X", -1, 1, "")


class BookmarkletTest(SimpleTestCase):

    def test_incluye_url_destino_y_es_javascript(self):
        js = construir_bookmarklet("https://samy.example/admin/produccion/figura/importar-makerworld/")
        self.assertTrue(js.startswith("javascript:"))
        self.assertIn("https://samy.example/admin/produccion/figura/importar-makerworld/", js)
        self.assertIn("__NEXT_DATA__", js)
        self.assertNotIn('"', js)  # se inserta en un atributo href


class ImagenesY3MFTest(SimpleTestCase):

    def test_acepta_hasta_20_imagenes(self):
        urls = [f"https://makerworld.bblmw.com/img/{i}.png" for i in range(30)]
        modelo = parsear_payload(payload_ejemplo(imagenes=urls))
        self.assertEqual(len(modelo.imagenes), 20)

    def test_archivo_3mf_valido(self):
        modelo = parsear_payload(payload_ejemplo(archivo_3mf={
            "nombre": "Skiped V2.3mf", "url": "https://makerworld.bblmw.com/m/x.3mf?exp=1"}))
        self.assertEqual(modelo.archivo_3mf.nombre, "Skiped V2.3mf")

    def test_archivo_3mf_de_dominio_no_permitido_se_ignora(self):
        for url in ("https://evil.com/x.3mf", "http://makerworld.bblmw.com/x.3mf",
                    "https://bblmw.com.evil.com/x.3mf"):
            modelo = parsear_payload(payload_ejemplo(archivo_3mf={"nombre": "x.3mf", "url": url}))
            self.assertIsNone(modelo.archivo_3mf, url)

    def test_nombre_3mf_se_limpia(self):
        modelo = parsear_payload(payload_ejemplo(archivo_3mf={
            "nombre": "../../etc/pwd", "url": "https://makerworld.bblmw.com/x"}))
        self.assertNotIn("/", modelo.archivo_3mf.nombre)
        self.assertTrue(modelo.archivo_3mf.nombre.endswith(".3mf"))

    def test_aviso_3mf(self):
        modelo = parsear_payload(payload_ejemplo(aviso_3mf="Por favor, inicie sesión"))
        self.assertIsNone(modelo.archivo_3mf)
        self.assertEqual(modelo.aviso_3mf, "Por favor, inicie sesión")

    def test_pegar_url_da_mensaje_claro(self):
        with self.assertRaisesMessage(ValueError, "Pegaste la URL del modelo"):
            decodificar_payload("https://makerworld.com/es/models/1")

    def test_bookmarklet_pide_3mf(self):
        js = construir_bookmarklet("https://samy.example/x/")
        self.assertIn("f3mf?type=download", js)
        self.assertNotIn('"', js)
