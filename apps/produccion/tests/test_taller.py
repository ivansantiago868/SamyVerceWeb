"""Panel del taller (/taller/): tablero de pedidos, abonos y filamento."""
import datetime
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from apps.produccion.models import Cliente, Empresa, Insumo, Pedido, PerfilUsuario
from apps.produccion.services.taller import (
    Alerta, alerta_entrega, columna_de, es_filamento_bajo, siguiente_estado,
)

Estado = Pedido.Estado
HOY = datetime.date(2026, 12, 22)


class ReglasDelTableroTest(SimpleTestCase):
    def test_agrupa_los_estados_en_tres_columnas(self):
        self.assertEqual(columna_de(Estado.PENDIENTE), "por_hacer")
        self.assertEqual(columna_de(Estado.EN_COLA), "por_hacer")
        self.assertEqual(columna_de(Estado.IMPRIMIENDO), "en_proceso")
        self.assertEqual(columna_de(Estado.POSTPROCESO), "en_proceso")
        self.assertEqual(columna_de(Estado.LISTO), "listos")
        self.assertIsNone(columna_de(Estado.ENTREGADO))
        self.assertIsNone(columna_de(Estado.CANCELADO))

    def test_siguiente_estado_sigue_el_orden_del_taller(self):
        self.assertEqual(siguiente_estado(Estado.PENDIENTE), Estado.EN_COLA)
        self.assertEqual(siguiente_estado(Estado.LISTO), Estado.ENTREGADO)
        self.assertIsNone(siguiente_estado(Estado.ENTREGADO))
        self.assertIsNone(siguiente_estado(Estado.CANCELADO))

    def test_entrega_vencida_es_roja_y_cercana_ambar(self):
        self.assertEqual(alerta_entrega(HOY - datetime.timedelta(days=1), Estado.PENDIENTE, HOY), Alerta.VENCIDA)
        self.assertEqual(alerta_entrega(HOY, Estado.IMPRIMIENDO, HOY), Alerta.PRONTO)
        self.assertEqual(alerta_entrega(HOY + datetime.timedelta(days=1), Estado.PENDIENTE, HOY), Alerta.PRONTO)
        self.assertIsNone(alerta_entrega(HOY + datetime.timedelta(days=5), Estado.PENDIENTE, HOY))

    def test_sin_alerta_si_ya_esta_listo_o_no_tiene_fecha(self):
        self.assertIsNone(alerta_entrega(HOY - datetime.timedelta(days=3), Estado.LISTO, HOY))
        self.assertIsNone(alerta_entrega(None, Estado.PENDIENTE, HOY))

    def test_filamento_bajo(self):
        self.assertTrue(es_filamento_bajo(Decimal("120")))
        self.assertFalse(es_filamento_bajo(Decimal("800")))
        self.assertFalse(es_filamento_bajo(Decimal("0")))


class PedidoSaldoTest(SimpleTestCase):
    def test_saldo_es_total_menos_abonado(self):
        pedido = Pedido(cantidad=2, precio_unidad=Decimal("15000"), abonado=Decimal("10000"))

        self.assertEqual(pedido.saldo, 20000)

    def test_saldo_nunca_es_negativo(self):
        self.assertEqual(Pedido(cantidad=1, precio_unidad=Decimal("5000"), abonado=Decimal("9000")).saldo, 0)


class PanelTallerTest(TestCase):
    def setUp(self):
        self.jefe = get_user_model().objects.create_superuser("jefe", "j@example.com", "x")
        self.client.force_login(self.jefe)
        self.laura = Cliente.objects.create(nombre="Laura", telefono="3001234567")

    def _pedido(self, **datos) -> Pedido:
        valores = {"cliente": self.laura, "cantidad": 1, "precio_unidad": Decimal("10000"),
                   "descripcion": "Llaveros", **datos}
        return Pedido.objects.create(**valores)

    def _descripciones(self, contexto) -> list[str]:
        return [p.descripcion for c in contexto["columnas"].values() for p in c["pedidos"]]

    def test_pide_iniciar_sesion(self):
        self.client.logout()

        respuesta = self.client.get(reverse("taller:inicio"))

        self.assertEqual(respuesta.status_code, 302)
        self.assertIn("/admin/login/", respuesta["Location"])

    def test_todas_las_pestanas_cargan(self):
        self._pedido(fecha_entrega=HOY)
        Insumo.objects.create(producto="PLA", color="#ff0000", cantidad_inicial=1000, cantidad_final=90)
        for nombre in ("inicio", "pedidos", "filamento", "mas"):
            with self.subTest(nombre):
                self.assertEqual(self.client.get(reverse(f"taller:{nombre}")).status_code, 200)

    def test_tablero_reparte_los_pedidos_por_columna(self):
        self._pedido(descripcion="Uno pendiente")
        self._pedido(descripcion="Uno imprimiendo", estado=Estado.IMPRIMIENDO)
        self._pedido(descripcion="Uno entregado", estado=Estado.ENTREGADO)

        columnas = self.client.get(reverse("taller:pedidos")).context["columnas"]

        self.assertEqual([p.descripcion for p in columnas["por_hacer"]["pedidos"]], ["Uno pendiente"])
        self.assertEqual([p.descripcion for p in columnas["en_proceso"]["pedidos"]], ["Uno imprimiendo"])
        self.assertEqual(columnas["listos"]["pedidos"], [])

    def test_filtro_de_entregados(self):
        self._pedido(descripcion="Abierto")
        self._pedido(descripcion="Ya entregado", estado=Estado.ENTREGADO)

        contexto = self.client.get(reverse("taller:pedidos"), {"ver": "entregados"}).context

        self.assertEqual([p.descripcion for p in contexto["entregados"]], ["Ya entregado"])

    def test_busca_por_cliente_o_telefono(self):
        self._pedido(descripcion="De Laura")
        self._pedido(descripcion="De Taller Ruiz", cliente=Cliente.objects.create(nombre="Taller Ruiz"))

        por_nombre = self.client.get(reverse("taller:pedidos"), {"q": "ruiz"}).context
        por_telefono = self.client.get(reverse("taller:pedidos"), {"q": "300123"}).context

        self.assertEqual(self._descripciones(por_nombre), ["De Taller Ruiz"])
        self.assertEqual(self._descripciones(por_telefono), ["De Laura"])

    def test_resumen_de_lo_que_te_deben(self):
        self._pedido(cantidad=2, abonado=Decimal("5000"))
        self._pedido(estado=Estado.ENTREGADO, abonado=Decimal("10000"))
        self._pedido(estado=Estado.CANCELADO)

        contexto = self.client.get(reverse("taller:pedidos")).context

        self.assertEqual(contexto["te_deben"], 15000)
        self.assertEqual(contexto["pedidos_con_saldo"], 1)

    def test_avanzar_pasa_al_siguiente_estado(self):
        pedido = self._pedido()

        respuesta = self.client.post(reverse("taller:avanzar", args=[pedido.pk]))

        self.assertRedirects(respuesta, reverse("taller:pedidos"), fetch_redirect_response=False)
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, Estado.EN_COLA)

    def test_cambiar_estado_acepta_uno_valido(self):
        pedido = self._pedido()

        self.client.post(reverse("taller:cambiar_estado", args=[pedido.pk]), {"estado": "Listo"})

        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, Estado.LISTO)

    def test_cambiar_estado_rechaza_un_estado_inventado(self):
        pedido = self._pedido()

        self.client.post(reverse("taller:cambiar_estado", args=[pedido.pk]), {"estado": "Robado"})

        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, Estado.PENDIENTE)

    def test_avanzar_solo_acepta_post(self):
        pedido = self._pedido()

        self.assertEqual(self.client.get(reverse("taller:avanzar", args=[pedido.pk])).status_code, 405)

    def test_abonar_suma_al_pedido(self):
        pedido = self._pedido(cantidad=3, abonado=Decimal("2000"))

        self.client.post(reverse("taller:abonar", args=[pedido.pk]), {"monto": "8000"})

        pedido.refresh_from_db()
        self.assertEqual(pedido.abonado, Decimal("10000"))

    def test_abono_invalido_no_cambia_nada(self):
        pedido = self._pedido()

        for monto in ("-5", "abc", "0", ""):
            with self.subTest(monto):
                self.client.post(reverse("taller:abonar", args=[pedido.pk]), {"monto": monto})
                pedido.refresh_from_db()
                self.assertEqual(pedido.abonado, 0)

    def test_nuevo_pedido_con_cliente_nuevo(self):
        respuesta = self.client.post(reverse("taller:nuevo_pedido"), {
            "cliente_nombre": "Carlos", "telefono": "3109998877", "descripcion": "6 soportes N64",
            "cantidad": "6", "precio_unidad": "12000", "abonado": "20000",
            "fecha_entrega": "2026-12-30", "prioridad": "Alto",
        })

        self.assertEqual(respuesta.status_code, 302)
        pedido = Pedido.objects.get(descripcion="6 soportes N64")
        self.assertEqual(pedido.cliente.nombre, "Carlos")
        self.assertEqual(pedido.cliente.telefono, "3109998877")
        self.assertEqual((pedido.cantidad, pedido.saldo, pedido.prioridad), (6, 52000, "Alto"))

    def test_nuevo_pedido_reusa_el_cliente_existente(self):
        self.client.post(reverse("taller:nuevo_pedido"), {
            "cliente_nombre": "laura", "descripcion": "Otro", "cantidad": "1", "precio_unidad": "1000",
        })

        self.assertEqual(Cliente.objects.filter(nombre__iexact="laura").count(), 1)
        self.assertEqual(Pedido.objects.get(descripcion="Otro").cliente, self.laura)

    def test_nuevo_pedido_sin_descripcion_muestra_el_error(self):
        respuesta = self.client.post(reverse("taller:nuevo_pedido"), {"cliente_nombre": "X", "cantidad": "1"})

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Cuéntanos qué pidió")
        self.assertFalse(Pedido.objects.exists())

    def test_filamento_marca_los_rollos_bajos(self):
        Insumo.objects.create(producto="PLA Rojo", color="#ff0000", cantidad_inicial=1000, cantidad_final=100)
        Insumo.objects.create(producto="PLA Negro", color="#000000", cantidad_inicial=1000, cantidad_final=700)
        Insumo.objects.create(producto="Gastado", cantidad_inicial=1000, cantidad_final=0)

        respuesta = self.client.get(reverse("taller:filamento"))

        rollos = {r["producto"]: r for r in respuesta.context["rollos"]}
        self.assertEqual(set(rollos), {"PLA Rojo", "PLA Negro"})
        self.assertTrue(rollos["PLA Rojo"]["bajo"])
        self.assertEqual(rollos["PLA Negro"]["porcentaje"], 70)


class PanelTallerPermisosTest(TestCase):
    def setUp(self):
        self.usuario = get_user_model().objects.create_user("maker", password="x", is_staff=True)
        self.client.force_login(self.usuario)

    def _dar(self, *codenames: str) -> None:
        self.usuario.user_permissions.set(Permission.objects.filter(codename__in=codenames))

    def test_sin_permiso_de_ver_pedidos_da_403(self):
        self.assertEqual(self.client.get(reverse("taller:pedidos")).status_code, 403)

    def test_ver_sin_cambiar_no_puede_avanzar(self):
        self._dar("view_pedido")
        pedido = Pedido.objects.create(descripcion="x")

        self.assertEqual(self.client.post(reverse("taller:avanzar", args=[pedido.pk])).status_code, 403)

    def test_solo_ve_los_pedidos_de_su_empresa(self):
        propia, ajena = Empresa.objects.create(nombre="Propia"), Empresa.objects.create(nombre="Ajena")
        PerfilUsuario.objects.update_or_create(usuario=self.usuario, defaults={"empresa": propia})
        self._dar("view_pedido", "change_pedido")
        Pedido.objects.create(descripcion="Mío", empresa=propia)
        ajeno = Pedido.objects.create(descripcion="Ajeno", empresa=ajena)

        contexto = self.client.get(reverse("taller:pedidos")).context
        descripciones = [p.descripcion for c in contexto["columnas"].values() for p in c["pedidos"]]

        self.assertEqual(descripciones, ["Mío"])
        self.assertEqual(self.client.post(reverse("taller:avanzar", args=[ajeno.pk])).status_code, 404)
