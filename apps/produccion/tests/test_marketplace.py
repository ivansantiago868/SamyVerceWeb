"""
tests/test_marketplace.py
Ficha para publicar una figura a mano en Facebook Marketplace (admin).
"""
import io
import shutil
import tempfile
import zipfile
from unittest import mock

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.produccion.models import Empresa, Figura, FiguraColor, FiguraImagen, FiguraPieza, InventarioPieza
from apps.produccion.services.marketplace import (
    MAX_FOTOS, ficha_marketplace, normalizar_url_publicacion, registrar_publicacion,
)

MEDIA_TEMPORAL = tempfile.mkdtemp(prefix="test_marketplace_")


def _absoluta(url):
    return f"https://samyverce.com{url}" if url.startswith("/") else url


@override_settings(MEDIA_ROOT=MEDIA_TEMPORAL, MEDIA_URL="/media/",
                   DEFAULT_FILE_STORAGE="django.core.files.storage.FileSystemStorage")
class MarketplaceTest(TestCase):

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_TEMPORAL, ignore_errors=True)

    def setUp(self):
        self.empresa = Empresa.objects.create(nombre="SamyVerce")
        pieza = InventarioPieza.objects.create(
            empresa=self.empresa, nombre="Cuerpo", peso_gramos=10,
            tiempo_impresion_horas=1, precio_venta_sugerido=15500,
        )
        self.figura = Figura.objects.create(empresa=self.empresa, nombre="Dragón",
                                            descripcion="Dragón articulado.")
        FiguraPieza.objects.create(figura=self.figura, pieza=pieza, cantidad=2)

    def _fotos(self, cantidad):
        for i in range(cantidad):
            img = FiguraImagen(figura=self.figura, imagen=f"figuras/f_{i}.jpg",
                               modo_carrusel=FiguraImagen.NORMAL)
            img._skip_ia = True
            img.save()

    def _admin(self):
        self.client.force_login(User.objects.create_superuser("admin", "a@example.com", "x"))

    # ── Servicio ───────────────────────────────────────────────
    def test_ficha_con_titulo_precio_y_link(self):
        self._fotos(2)

        ficha = ficha_marketplace(self.figura, _absoluta)

        self.assertEqual(ficha.titulo, "Dragón")
        self.assertEqual(ficha.precio, 31000)
        self.assertEqual(ficha.estado, "Nuevo")
        self.assertEqual(ficha.link, f"https://samyverce.com/?figura={self.figura.pk}")
        self.assertEqual(ficha.fotos, ("https://samyverce.com/media/figuras/f_0.jpg",
                                       "https://samyverce.com/media/figuras/f_1.jpg"))

    def test_descripcion_incluye_colores_y_link(self):
        FiguraColor.objects.bulk_create([
            FiguraColor(figura=self.figura, nombre="Rojo", imagen="c/rojo.jpg"),
            FiguraColor(figura=self.figura, nombre="Azul", imagen="c/azul.jpg", orden=1),
        ])

        descripcion = ficha_marketplace(self.figura, _absoluta).descripcion

        self.assertTrue(descripcion.startswith("Dragón articulado."))
        self.assertIn("Colores disponibles: Rojo, Azul", descripcion)
        self.assertIn(f"https://samyverce.com/?figura={self.figura.pk}", descripcion)

    def test_limita_las_fotos_al_maximo_de_marketplace(self):
        self._fotos(MAX_FOTOS + 3)

        self.assertEqual(len(ficha_marketplace(self.figura, _absoluta).fotos), MAX_FOTOS)

    # ── Admin ──────────────────────────────────────────────────
    def test_pagina_de_la_ficha_muestra_los_datos(self):
        self._admin()

        resp = self.client.get(reverse("admin:figura-marketplace", args=[self.figura.pk]))

        self.assertContains(resp, "Dragón articulado.")
        self.assertContains(resp, 'value="31000"')
        self.assertContains(resp, "facebook.com/marketplace/create/item")

    def test_ficha_requiere_login(self):
        resp = self.client.get(reverse("admin:figura-marketplace", args=[self.figura.pk]))

        self.assertEqual(resp.status_code, 302)

    def test_formulario_de_figura_tiene_boton_marketplace(self):
        self._admin()

        resp = self.client.get(reverse("admin:produccion_figura_change", args=[self.figura.pk]))

        self.assertContains(resp, reverse("admin:figura-marketplace", args=[self.figura.pk]))

    def test_zip_descarga_las_fotos_numeradas(self):
        self._admin()
        self._fotos(2)
        respuesta_foto = mock.Mock(content=b"jpg", headers={"Content-Type": "image/jpeg"})
        respuesta_foto.raise_for_status = mock.Mock()

        with mock.patch("apps.produccion.views.marketplace_figura.requests.get",
                        return_value=respuesta_foto):
            resp = self.client.get(reverse("admin:figura-marketplace-fotos", args=[self.figura.pk]))

        self.assertEqual(resp["Content-Type"], "application/zip")
        nombres = zipfile.ZipFile(io.BytesIO(resp.content)).namelist()
        self.assertEqual(nombres, ["foto_01.jpg", "foto_02.jpg"])

    def test_zip_sin_fotos_devuelve_404(self):
        self._admin()

        resp = self.client.get(reverse("admin:figura-marketplace-fotos", args=[self.figura.pk]))

        self.assertEqual(resp.status_code, 404)

    # ── Registro de la publicación ─────────────────────────────
    URL_FB = "https://www.facebook.com/marketplace/item/29752603861002208/"

    def test_normaliza_el_link_de_la_publicacion(self):
        sucio = "https://m.facebook.com/marketplace/item/29752603861002208?ref=share&mibextid=x"

        self.assertEqual(normalizar_url_publicacion(sucio), self.URL_FB)
        self.assertEqual(normalizar_url_publicacion("  "), "")

    def test_rechaza_links_que_no_son_de_marketplace(self):
        for url in ("https://samyverce.com/?figura=1", "https://facebook.com/profile.php?id=1",
                    "https://evil.com/facebook.com/marketplace/item/1"):
            with self.subTest(url=url), self.assertRaises(ValidationError):
                normalizar_url_publicacion(url)

    def test_registrar_conserva_la_fecha_y_vaciar_la_borra(self):
        figura = registrar_publicacion(self.figura, self.URL_FB)
        primera_fecha = figura.marketplace_publicado_en

        figura = registrar_publicacion(figura, self.URL_FB + "?x=1")
        self.assertEqual(figura.marketplace_publicado_en, primera_fecha)

        figura = registrar_publicacion(figura, "")
        self.assertEqual(figura.marketplace_url, "")
        self.assertIsNone(figura.marketplace_publicado_en)

    def test_guardar_link_desde_la_ficha_marca_la_figura(self):
        self._admin()
        url_ficha = reverse("admin:figura-marketplace", args=[self.figura.pk])

        resp = self.client.post(url_ficha, {"marketplace_url": self.URL_FB}, follow=True)

        self.figura.refresh_from_db()
        self.assertEqual(self.figura.marketplace_url, self.URL_FB)
        self.assertIsNotNone(self.figura.marketplace_publicado_en)
        self.assertContains(resp, "ver publicación")

    def test_link_invalido_muestra_error_y_no_guarda(self):
        self._admin()

        resp = self.client.post(reverse("admin:figura-marketplace", args=[self.figura.pk]),
                                {"marketplace_url": "https://samyverce.com/"})

        self.assertContains(resp, "Pega el link de la publicación")
        self.figura.refresh_from_db()
        self.assertEqual(self.figura.marketplace_url, "")

    def test_filtro_en_marketplace_del_listado(self):
        self._admin()
        otra = Figura.objects.create(empresa=self.empresa, nombre="Sin publicar")
        registrar_publicacion(self.figura, self.URL_FB)
        listado = reverse("admin:produccion_figura_changelist")

        publicadas = self.client.get(listado, {"en_marketplace": "si"})
        sin_publicar = self.client.get(listado, {"en_marketplace": "no"})

        self.assertEqual(list(publicadas.context["cl"].result_list), [self.figura])
        self.assertEqual(list(sin_publicar.context["cl"].result_list), [otra])
