"""Editar el nombre de una pieza desde el formulario de su figura."""
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse

from apps.produccion.models import Empresa, Figura, FiguraPieza, InventarioPieza

PREFIJO = "figura_piezas"


class RenombrarPiezaDesdeFiguraTest(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser("jefe", "j@example.com", "x")
        self.client.force_login(self.admin)
        self.figura = Figura.objects.create(nombre="Soporte N64")
        self.pieza = self._pieza("Base")
        self.relacion = FiguraPieza.objects.create(figura=self.figura, pieza=self.pieza, cantidad=2)
        self.url = reverse("admin:produccion_figura_change", args=[self.figura.pk])

    def _pieza(self, nombre: str) -> InventarioPieza:
        return InventarioPieza.objects.create(nombre=nombre, peso_gramos=10, tiempo_impresion_horas=1)

    def _guardar(self, **cambios):
        """Envía el formulario tal como lo recibe el navegador, con `cambios` encima."""
        contexto = self.client.get(self.url).context
        datos = {}
        formularios = [contexto["adminform"].form]
        for en_linea in contexto["inline_admin_formsets"]:
            formularios += [en_linea.formset.management_form, *en_linea.formset.forms]
        for formulario in formularios:
            for campo in formulario:
                valor = campo.value()
                if valor is not None and valor is not False:
                    datos[campo.html_name] = valor
        return self.client.post(self.url, {**datos, **cambios})

    def _nombre_actual(self) -> str:
        return InventarioPieza.objects.get(pk=self.pieza.pk).nombre

    def test_muestra_el_nombre_actual_en_un_campo_editable(self):
        self.assertContains(self.client.get(self.url), f'name="{PREFIJO}-0-nombre_pieza" value="Base"')

    def test_cambia_el_nombre_de_la_pieza(self):
        respuesta = self._guardar(**{f"{PREFIJO}-0-nombre_pieza": "  Base grande  "})

        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(self._nombre_actual(), "Base grande")
        self.relacion.refresh_from_db()
        self.assertEqual(self.relacion.cantidad, 2)

    def test_guardar_sin_cambios_no_toca_el_nombre(self):
        self.assertEqual(self._guardar().status_code, 302)
        self.assertEqual(self._nombre_actual(), "Base")

    def test_no_permite_dejar_el_nombre_vacio(self):
        respuesta = self._guardar(**{f"{PREFIJO}-0-nombre_pieza": "   "})

        self.assertContains(respuesta, "El nombre de la pieza no puede quedar vacío.")
        self.assertEqual(self._nombre_actual(), "Base")

    def test_cambiar_de_pieza_no_renombra_la_nueva(self):
        otra = self._pieza("Tapa")

        self.assertEqual(self._guardar(**{f"{PREFIJO}-0-pieza": otra.pk}).status_code, 302)

        otra.refresh_from_db()
        self.assertEqual(otra.nombre, "Tapa")
        self.assertEqual(self._nombre_actual(), "Base")

    def _entrar_sin(self, *permisos_excluidos: str) -> None:
        usuario = get_user_model().objects.create_user("maker2", password="x", is_staff=True)
        usuario.user_permissions.set(Permission.objects.filter(
            content_type__app_label="produccion").exclude(codename__in=permisos_excluidos))
        self.client.force_login(usuario)

    def test_sin_permiso_sobre_piezas_no_renombra(self):
        self._entrar_sin("change_inventariopieza")

        respuesta = self._guardar(**{f"{PREFIJO}-0-nombre_pieza": "Otro"})

        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(self._nombre_actual(), "Base")

    def test_con_permiso_sobre_piezas_renombra_sin_ser_superusuario(self):
        self._entrar_sin()

        self._guardar(**{f"{PREFIJO}-0-nombre_pieza": "Otro"})

        self.assertEqual(self._nombre_actual(), "Otro")

    def test_no_renombra_piezas_de_otra_empresa(self):
        propia, ajena = Empresa.objects.create(nombre="Propia"), Empresa.objects.create(nombre="Ajena")
        Figura.objects.filter(pk=self.figura.pk).update(empresa=propia)
        InventarioPieza.objects.filter(pk=self.pieza.pk).update(empresa=ajena)
        self._entrar_sin()

        with patch("apps.produccion.admin.mixins.EmpresaMixin._empresa", return_value=propia):
            self._guardar(**{f"{PREFIJO}-0-nombre_pieza": "Otro"})

        self.assertEqual(self._nombre_actual(), "Base")
