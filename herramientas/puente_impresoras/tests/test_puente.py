import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from traducir import combinar, reporte  # noqa: E402

COMPLETO = {
    "gcode_state": "RUNNING", "subtask_name": "Soporte", "mc_percent": 42, "mc_remaining_time": 95,
    "layer_num": 84, "total_layer_num": 200, "nozzle_temper": 219.8, "bed_temper": 65, "print_error": 0,
    "ams": {"tray_now": "1", "ams": [{"id": "0", "tray": [
        {"id": "0", "tray_type": "PLA", "tray_color": "ff0000FF", "remain": 80},
        {"id": "1", "tray_type": "PLA", "tray_color": "000000FF", "remain": -1},
        {"id": "2"}]}]},
}


class TraducirTest(unittest.TestCase):
    def test_reporte_completo(self):
        r = reporte(COMPLETO)
        self.assertEqual((r["estado"], r["avance"], r["minutos_restantes"], r["temp_boquilla"]), ("imprimiendo", 42, 95, 220))
        self.assertEqual(r["filamentos"], [
            {"ranura": 1, "tipo": "PLA", "color": "#FF0000", "restante": 80, "en_uso": False},
            {"ranura": 2, "tipo": "PLA", "color": "#000000", "restante": None, "en_uso": True}])

    def test_mezcla_los_cambios_parciales_sin_perder_ranuras_ni_mutar(self):
        cambio = {"mc_percent": 43, "ams": {"ams": [{"id": "0", "tray": [{"id": "0", "remain": 79}]}]}}
        r = reporte(combinar(COMPLETO, cambio))
        self.assertEqual((r["avance"], r["capas"], len(r["filamentos"]), r["filamentos"][0]["restante"]), (43, 200, 2, 79))
        self.assertEqual(COMPLETO["mc_percent"], 42)

    def test_sin_estado_todavia_no_hay_reporte(self):
        self.assertIsNone(reporte({"mc_percent": 3}))
        self.assertIsNone(reporte({"gcode_state": ""}))

    def test_error_y_cancelado(self):
        falla = reporte({**COMPLETO, "gcode_state": "FAILED", "print_error": 0x03008003})
        self.assertEqual((falla["estado"], falla["codigo_error"]), ("fallida", "0300_8003"))
        cancelado = reporte({**COMPLETO, "gcode_state": "FAILED", "print_error": 0x0300400C})
        self.assertEqual((cancelado["estado"], cancelado["codigo_error"]), ("libre", ""))

    def test_valores_raros_no_rompen(self):
        r = reporte({"gcode_state": "IDLE", "mc_percent": "x", "nozzle_temper": None, "ams": None, "print_error": "nan"})
        self.assertEqual((r["avance"], r["temp_boquilla"], r["filamentos"]), (0, None, []))


if __name__ == "__main__":
    unittest.main()
