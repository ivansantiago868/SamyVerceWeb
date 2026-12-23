"""Pedidos del catálogo web: llegan por confirmar y el taller los acepta o rechaza."""
import datetime

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from apps.produccion.models import (
    Cliente, Empresa, Figura, FiguraPieza, InventarioPieza, Pedido, PerfilUsuario, Tarea,
)
from apps.produccion.services.whatsapp import enlace_whatsapp

Estado = Pedido.Estado


def crear_figura(empresa: Empresa, nombre: str, precio: int) -> Figura:
    pieza = InventarioPieza.objects.create(empresa=empresa, nombre=f"Pieza {nombre}", peso_gramos=10,
                                           tiempo_impresion_horas=1, precio_venta_sugerido=precio)
    figura = Figura.objects.create(empresa=empresa, nombre=nombre)
    FiguraPieza.objects.create(figura=figura, pieza=pieza, cantidad=1)
    return figura


class EnlaceWhatsappTest(SimpleTestCase):
    def test_agrega_el_indicativo_a_los_celulares_colombianos(self):
        self.assertEqual(enlace_whatsapp("300 123-4567", "Hola & adiós"),
                         "https://wa.me/573001234567?text=Hola%20%26%20adi%C3%B3s")
        self.assertTrue(enlace_whatsapp("+57 300 1234567", "x").startswith("https://wa.me/573001234567?"))
        self.assertTrue(enlace_whatsapp("+34 612 345 678", "x").startswith("https://wa.me/34612345678?"))

    def test_sin_un_telefono_util_no_hay_enlace(self):
        self.assertEqual(enlace_whatsapp("", "x"), "")
        self.assertEqual(enlace_whatsapp("123", "x"), "")


class SolicitudBase(TestCase):
    def setUp(self):
        cache.clear()  # el límite de solicitudes por visitante vive en la caché
        self.empresa = Empresa.objects.create(nombre="Propia", telefono="3010000000")
        self.soporte = crear_figura(self.empresa, "Soporte", 12000)
        self.llavero = crear_figura(self.empresa, "Llavero", 5000)

    def pedir(self, **cambios):
        datos = {"nombre_recibe": "Laura", "telefono": "300 123 4567", "direccion": "Calle 1 # 2-3",
                 "notas": "En azul", "items": [{"figura_id": self.soporte.pk, "cantidad": 2},
                                               {"figura_id": self.llavero.pk, "cantidad": 1}], **cambios}
        return self.client.post(reverse("carrito-checkout"), datos, content_type="application/json")


class CheckoutTest(SolicitudBase):
    def test_llega_por_confirmar_y_sin_tareas(self):
        respuesta = self.pedir()

        self.assertEqual(respuesta.status_code, 201)
        pedidos = Pedido.objects.all()
        self.assertEqual({p.estado for p in pedidos}, {Estado.POR_CONFIRMAR})
        self.assertEqual({p.telefono_contacto for p in pedidos}, {"300 123 4567"})
        self.assertIn("En azul", pedidos[0].descripcion)
        self.assertEqual(Cliente.objects.get().telefono, "300 123 4567")
        self.assertFalse(Tarea.objects.exists())
        self.assertTrue(respuesta.json()["whatsapp"].startswith("https://wa.me/573010000000?"))

    def test_exige_telefono_y_cantidades_razonables(self):
        for cambio in ({"telefono": ""}, {"telefono": "abc"}, {"telefono": "12345"},
                       {"items": [{"figura_id": self.soporte.pk, "cantidad": 100000}]}):
            with self.subTest(cambio):
                self.assertEqual(self.pedir(**cambio).status_code, 400)
        self.assertFalse(Pedido.objects.exists())

    def test_limita_las_solicitudes_seguidas_del_mismo_visitante(self):
        codigos = [self.pedir().status_code for _ in range(21)]

        self.assertEqual(codigos[-1], 429)
        self.assertEqual(set(codigos[:-1]), {201})


class SolicitudesEnElTallerTest(SolicitudBase):
    def setUp(self):
        super().setUp()
        self.client.force_login(get_user_model().objects.create_superuser("jefe", "j@example.com", "x"))
        self.pedir()
        self.pedido = Pedido.objects.first()

    def test_agrupa_el_carrito_en_una_sola_solicitud(self):
        respuesta = self.client.get(reverse("taller:pedidos"))

        solicitud, = respuesta.context["solicitudes"]
        self.assertEqual((len(solicitud.pedidos), solicitud.total), (2, 29000))
        self.assertContains(respuesta, "https://wa.me/573001234567")
        self.assertContains(self.client.get(reverse("taller:inicio")), "1 solicitud")

    def test_no_cuenta_como_deuda_ni_entra_al_tablero(self):
        contexto = self.client.get(reverse("taller:pedidos")).context

        self.assertEqual(contexto["te_deben"], 0)
        self.assertEqual(contexto["total_abiertos"], 0)

    def test_confirmar_pasa_todo_el_carrito_a_produccion(self):
        self.client.post(reverse("taller:confirmar", args=[self.pedido.pk]), {"fecha_entrega": "2027-01-10"})

        for pedido in Pedido.objects.all():
            self.assertEqual((pedido.estado, pedido.fecha_entrega), (Estado.PENDIENTE, datetime.date(2027, 1, 10)))
        self.assertEqual(sorted(Tarea.objects.values_list("cantidad", flat=True)), [1, 2])
        self.assertEqual(set(Tarea.objects.values_list("fecha_entrega", flat=True)), {datetime.date(2027, 1, 10)})

    def test_confirmar_dos_veces_no_duplica_tareas(self):
        for _ in range(2):
            self.client.post(reverse("taller:confirmar", args=[self.pedido.pk]))

        self.assertEqual(Tarea.objects.count(), 2)

    def test_fecha_invalida_no_confirma(self):
        self.client.post(reverse("taller:confirmar", args=[self.pedido.pk]), {"fecha_entrega": "mañana"})

        self.assertFalse(Pedido.objects.exclude(estado=Estado.POR_CONFIRMAR).exists())

    def test_rechazar_cancela_sin_crear_tareas(self):
        self.client.post(reverse("taller:rechazar", args=[self.pedido.pk]))

        self.assertEqual(set(Pedido.objects.values_list("estado", flat=True)), {Estado.CANCELADO})
        self.assertFalse(Tarea.objects.exists())

    def test_reabrir_un_rechazado_crea_sus_tareas(self):
        self.client.post(reverse("taller:rechazar", args=[self.pedido.pk]))
        self.client.post(reverse("taller:cambiar_estado", args=[self.pedido.pk]), {"estado": Estado.PENDIENTE})

        self.assertEqual(self.pedido.tareas.count(), 1)

    def test_no_mezcla_clientes_con_el_mismo_numero(self):
        otro = Pedido.objects.create(numero_pedido=self.pedido.numero_pedido, estado=Estado.POR_CONFIRMAR,
                                     cliente=Cliente.objects.create(nombre="Otra persona"), cantidad=1)

        self.client.post(reverse("taller:confirmar", args=[self.pedido.pk]))

        otro.refresh_from_db()
        self.assertEqual(otro.estado, Estado.POR_CONFIRMAR)

    def test_no_se_confirma_la_solicitud_de_otra_empresa(self):
        maker = get_user_model().objects.create_user("maker", password="x", is_staff=True)
        PerfilUsuario.objects.update_or_create(
            usuario=maker, defaults={"empresa": Empresa.objects.create(nombre="Ajena")})
        self.client.force_login(maker)
        url = reverse("taller:confirmar", args=[self.pedido.pk])
        self.assertEqual(self.client.post(url).status_code, 403)

        from django.contrib.auth.models import Permission
        maker.user_permissions.set(Permission.objects.filter(codename="change_pedido"))
        self.assertEqual(self.client.post(url).status_code, 404)

    def test_confirmar_desde_el_admin_tambien_crea_tareas(self):
        self.client.post(reverse("admin:produccion_pedido_changelist"), {
            "form-TOTAL_FORMS": "2", "form-INITIAL_FORMS": "2", "_save": "Guardar",
            **{f"form-{i}-{campo}": valor for i, p in enumerate(Pedido.objects.order_by("-pk"))
               for campo, valor in {"id": p.pk, "cantidad": p.cantidad, "estado": Estado.PENDIENTE}.items()},
        })

        self.assertEqual(Tarea.objects.count(), 2)


class TareasSiguenAlPedidoTest(SolicitudBase):
    def test_avanzar_en_el_panel_actualiza_las_tareas(self):
        self.client.force_login(get_user_model().objects.create_superuser("jefe", "j@example.com", "x"))
        pedido = Pedido.objects.create(figura=self.soporte, cantidad=1, empresa=self.empresa)

        self.client.post(reverse("taller:cambiar_estado", args=[pedido.pk]), {"estado": Estado.IMPRIMIENDO})

        self.assertEqual(pedido.tareas.get().estado, "Imprimiendo")
