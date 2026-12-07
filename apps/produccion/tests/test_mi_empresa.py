"""
tests/test_mi_empresa.py
Módulo "Mi empresa": cada empresa edita sus datos y su logo; nadie más.
"""
import io
import shutil
import tempfile

from django.contrib.auth.models import Group, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from apps.produccion.models import Empresa, PerfilUsuario

MEDIA_TEMPORAL = tempfile.mkdtemp(prefix="test_mi_empresa_")


def imagen(formato="PNG", tam=(300, 100)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", tam, (220, 40, 120)).save(buf, formato)
    return buf.getvalue()


def usuario(nombre, grupo, empresa):
    u = User.objects.create_user(nombre, password="clave-test-123", is_staff=True)
    u.groups.add(Group.objects.get_or_create(name=grupo)[0])
    PerfilUsuario.objects.update_or_create(usuario=u, defaults={"empresa": empresa})
    return u


@override_settings(MEDIA_ROOT=MEDIA_TEMPORAL,
                   DEFAULT_FILE_STORAGE="django.core.files.storage.FileSystemStorage")
class MiEmpresaAdminTest(TestCase):

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_TEMPORAL, ignore_errors=True)

    def setUp(self):
        self.empresa = Empresa.objects.create(nombre="SamyVerce", nit="900")
        self.otra = Empresa.objects.create(nombre="Otra")
        self.admin_empresa = usuario("admin_samy", "Admin Empresa", self.empresa)
        self.url_ficha = reverse("admin:produccion_miempresa_change", args=[self.empresa.pk])

    def _datos(self, **extra):
        return {"nombre": "SamyVerce SAS", "nit": "900123", "email": "", "telefono": "300",
                "direccion": "Calle 1", **extra}

    def test_admin_empresa_va_directo_a_su_ficha(self):
        self.client.force_login(self.admin_empresa)

        resp = self.client.get(reverse("admin:produccion_miempresa_changelist"))

        self.assertRedirects(resp, self.url_ficha)

    def test_admin_empresa_edita_datos_y_sube_logo(self):
        self.client.force_login(self.admin_empresa)
        logo = SimpleUploadedFile("logo.png", imagen(), content_type="image/png")

        resp = self.client.post(self.url_ficha, self._datos(logo=logo))

        self.assertEqual(resp.status_code, 302)
        self.empresa.refresh_from_db()
        self.assertEqual(self.empresa.nombre, "SamyVerce SAS")
        self.assertTrue(self.empresa.logo.name.startswith("empresas/logos/logo"))

    def test_rechaza_formato_no_admitido(self):
        self.client.force_login(self.admin_empresa)
        logo = SimpleUploadedFile("logo.gif", imagen("GIF"), content_type="image/gif")

        resp = self.client.post(self.url_ficha, self._datos(logo=logo))

        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Formato no admitido")
        self.empresa.refresh_from_db()
        self.assertFalse(self.empresa.logo)

    def test_no_puede_ver_otra_empresa(self):
        self.client.force_login(self.admin_empresa)

        resp = self.client.get(reverse("admin:produccion_miempresa_change", args=[self.otra.pk]))

        self.assertNotEqual(resp.status_code, 200)
        self.assertFalse(resp.status_code == 200 and b"Otra" in resp.content)

    def test_maker_no_tiene_acceso(self):
        self.client.force_login(usuario("maker", "Maker", self.empresa))

        resp = self.client.get(self.url_ficha)

        self.assertEqual(resp.status_code, 403)

    def test_no_se_puede_crear_ni_borrar(self):
        self.client.force_login(self.admin_empresa)

        self.assertEqual(self.client.get(reverse("admin:produccion_miempresa_add")).status_code, 403)
        borrar = reverse("admin:produccion_miempresa_delete", args=[self.empresa.pk])
        self.assertEqual(self.client.post(borrar, {"post": "yes"}).status_code, 403)
        self.assertTrue(Empresa.objects.filter(pk=self.empresa.pk).exists())

    def test_superusuario_ve_el_listado(self):
        self.client.force_login(User.objects.create_superuser("root", "r@example.com", "clave-test-123"))

        resp = self.client.get(reverse("admin:produccion_miempresa_changelist"))

        self.assertContains(resp, "SamyVerce")
        self.assertContains(resp, "Otra")

    def test_aparece_en_parametrias_del_menu(self):
        self.client.force_login(self.admin_empresa)

        resp = self.client.get(reverse("admin:index"))

        self.assertContains(resp, reverse("admin:produccion_miempresa_changelist"))
