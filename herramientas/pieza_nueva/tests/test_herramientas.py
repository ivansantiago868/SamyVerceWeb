"""
Pruebas de las partes puras de las herramientas (sin Bambu Studio, Blender ni red).
Correr: python3 -m unittest discover herramientas/pieza_nueva/tests
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cotizar import Cotizacion, Entrada, leer_entrada, pesos, tabla_cliente, tabla_interna  # noqa: E402
from laminar import horas_legibles, nombre_archivo, resumir_resultado  # noqa: E402
from publicar import campos_de_ficha, leer_ficha, publicar  # noqa: E402
from paleta import PLA_BASIC, hex_a_rgb_lineal, parsear_pieza, resolver_color  # noqa: E402


def _resultado_bambu(return_code: int = 0, placas: list | None = None) -> dict:
    return {
        "return_code": return_code,
        "error_string": "Success." if return_code == 0 else "Failed exporting 3mf files.",
        "sliced_plates": placas if placas is not None else [
            {"id": 1, "total_predication": 4879.0, "warning_message": "",
             "filaments": [{"id": 1, "total_used_g": 60.97}]},
            {"id": 2, "total_predication": 1800.0, "warning_message": "voladizo",
             "filaments": [{"id": 1, "total_used_g": 10.0}, {"id": 2, "total_used_g": 5.04}]},
        ],
    }


class TestPaleta(unittest.TestCase):
    def test_resuelve_nombre_de_la_paleta(self):
        self.assertEqual(resolver_color("Rojo"), PLA_BASIC["rojo"])

    def test_acepta_hex_con_o_sin_numeral(self):
        self.assertEqual(resolver_color("ff6a13"), "#FF6A13")
        self.assertEqual(resolver_color("#00ae42"), "#00AE42")

    def test_rechaza_color_desconocido(self):
        with self.assertRaises(ValueError):
            resolver_color("fucsia_neon")

    def test_parsear_pieza_con_y_sin_color(self):
        self.assertEqual(parsear_pieza("a/b.stl:negro"), ("a/b.stl", "#000000"))
        self.assertEqual(parsear_pieza("a/b.stl"), ("a/b.stl", PLA_BASIC["gris"]))

    def test_conversion_lineal_de_extremos(self):
        self.assertEqual(hex_a_rgb_lineal("blanco"), (1.0, 1.0, 1.0))
        self.assertEqual(hex_a_rgb_lineal("negro"), (0.0, 0.0, 0.0))


class TestLaminar(unittest.TestCase):
    def test_suma_tiempo_y_gramos_de_todas_las_placas(self):
        resumen = resumir_resultado(_resultado_bambu(), nombre="X", colores=("#000000",),
                                    soportes=False, archivo_3mf="x.3mf")
        self.assertEqual(len(resumen.placas), 2)
        self.assertAlmostEqual(resumen.total_horas, 1.855, places=3)
        self.assertAlmostEqual(resumen.total_gramos, 76.0, places=1)
        self.assertEqual(resumen.placas[1].aviso, "voladizo")

    def test_falla_si_bambu_devuelve_error(self):
        with self.assertRaisesRegex(RuntimeError, "3mf"):
            resumir_resultado(_resultado_bambu(return_code=-13), nombre="X", colores=(),
                              soportes=False, archivo_3mf="x.3mf")

    def test_falla_si_no_hay_placas(self):
        with self.assertRaises(RuntimeError):
            resumir_resultado(_resultado_bambu(placas=[]), nombre="X", colores=(),
                              soportes=False, archivo_3mf="x.3mf")

    def test_horas_legibles(self):
        self.assertEqual(horas_legibles(1.355), "1h21m")
        self.assertEqual(horas_legibles(0.3), "0h18m")

    def test_nombre_archivo_seguro(self):
        self.assertEqual(nombre_archivo("Elevador TM-550U (par)"), "Elevador_TM-550U__par")
        self.assertEqual(nombre_archivo("///"), "pieza")


class TestCotizar(unittest.TestCase):
    def setUp(self):
        self.entrada = Entrada(nombre="Elevador", nombre_cliente="Elevador JVC", gramos=61.0, horas=1.355)
        self.cotizacion = Cotizacion(entrada=self.entrada, costo_real=5995.4, precio=10000)

    def test_pesos_con_separador_de_miles(self):
        self.assertEqual(pesos(1234567.6), "$1.234.568")

    def test_tabla_interna_trae_desglose(self):
        tabla = tabla_interna([self.cotizacion])
        self.assertIn("| Elevador | 1h21m | 61 g | $5.995 | $10.000 |", tabla)

    def test_tabla_cliente_solo_nombre_y_precio(self):
        tabla = tabla_cliente([self.cotizacion])
        self.assertIn("| Elevador JVC | $10.000 |", tabla)
        self.assertNotIn("5.995", tabla)

    def test_leer_entrada_con_nombre_para_cliente(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "laminado.json"
            ruta.write_text(json.dumps({"nombre": "Pieza", "total_gramos": 12.5, "total_horas": 0.5}))
            entrada = leer_entrada(f"{ruta}=Pieza bonita")
        self.assertEqual(entrada, Entrada("Pieza", "Pieza bonita", 12.5, 0.5))

    def test_leer_entrada_rechaza_json_ajeno(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "otro.json"
            ruta.write_text(json.dumps({"nombre": "Pieza"}))
            with self.assertRaises(ValueError):
                leer_entrada(str(ruta))


class TestPublicar(unittest.TestCase):
    def _carpeta(self, tmp: str, ficha: dict) -> Path:
        carpeta = Path(tmp)
        (carpeta / "entrega").mkdir()
        (carpeta / "entrega" / "ficha.json").write_text(json.dumps(ficha))
        return carpeta

    def test_ficha_incompleta(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "horas"):
                leer_ficha(self._carpeta(tmp, {"nombre": "X", "gramos": 1, "imagenes": ["a.png"],
                                               "archivo_3mf": "a.3mf"}))

    def test_ficha_con_archivos_inexistentes(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                leer_ficha(self._carpeta(tmp, {"nombre": "X", "gramos": 1, "horas": 1,
                                               "imagenes": ["a.png"], "archivo_3mf": "a.3mf"}))

    def test_no_publica_dos_veces(self):
        with tempfile.TemporaryDirectory() as tmp:
            carpeta = self._carpeta(tmp, {})
            (carpeta / "entrega" / "publicado.json").write_text('{"figura_id": 7}')
            with self.assertRaisesRegex(RuntimeError, "Ya se publicó"):
                publicar(carpeta, usuario="x", insumo_id=None, impresora_id=None)

    def test_campos_opcionales(self):
        campos = campos_de_ficha({"nombre": "X", "gramos": 2, "horas": 1}, 5, None)
        self.assertEqual(campos["insumo_id"], 5)
        self.assertNotIn("impresora_id", campos)
        self.assertEqual(campos["tiempo_postproceso_horas"], 0)


if __name__ == "__main__":
    unittest.main()
