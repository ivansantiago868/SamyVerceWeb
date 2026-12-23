"""Convierte los mensajes MQTT de una Bambu en el reporte que espera samyverce.com."""
from __future__ import annotations

from typing import Any

ESTADOS = {
    "IDLE": "libre", "PREPARE": "preparando", "SLICING": "preparando", "INIT": "preparando",
    "RUNNING": "imprimiendo", "PAUSE": "pausada", "FINISH": "terminada", "FAILED": "fallida",
}
CANCELADO_A_MANO = 0x0300400C
RANURAS_POR_AMS = 4
MAX_NOMBRE = 200


def combinar(anterior: Any, nuevo: Any) -> Any:
    """La A1 manda solo lo que cambió: mezcla sin modificar los originales."""
    if isinstance(anterior, dict) and isinstance(nuevo, dict):
        return {**anterior, **{k: combinar(anterior.get(k), v) for k, v in nuevo.items()}}
    if _con_id(anterior) and _con_id(nuevo):
        por_id = {x["id"]: x for x in anterior}
        return list({**por_id, **{x["id"]: combinar(por_id.get(x["id"]), x) for x in nuevo}}.values())
    return nuevo


def _con_id(valor: Any) -> bool:
    return isinstance(valor, list) and bool(valor) and all(isinstance(x, dict) and "id" in x for x in valor)


def _entero(valor: Any, maximo: int = 1_000_000) -> int | None:
    try:
        numero = round(float(valor))
    except (TypeError, ValueError, OverflowError):
        return None
    return numero if 0 <= numero <= maximo else None


def _filamentos(ams: Any) -> list[dict]:
    if not isinstance(ams, dict):
        return []
    en_uso = _entero(ams.get("tray_now"))
    resultado = []
    for unidad in ams.get("ams") or []:
        for bandeja in unidad.get("tray") or []:
            numero_ams, numero = _entero(unidad.get("id")), _entero(bandeja.get("id"))
            color = str(bandeja.get("tray_color") or "")[:6]
            if numero_ams is None or numero is None or not bandeja.get("tray_type") or not _es_hex(color):
                continue  # ranura vacía
            posicion = numero_ams * RANURAS_POR_AMS + numero
            resultado.append({
                "ranura": posicion + 1, "tipo": str(bandeja["tray_type"])[:30], "color": f"#{color.upper()}",
                "restante": _entero(bandeja.get("remain"), 100), "en_uso": posicion == en_uso,
            })
    return resultado


def _es_hex(texto: str) -> bool:
    return len(texto) == 6 and all(c in "0123456789abcdefABCDEF" for c in texto)


def reporte(datos: dict) -> dict | None:
    """None mientras la impresora no haya dicho en qué estado está."""
    estado = ESTADOS.get(str(datos.get("gcode_state")))
    if estado is None:
        return None
    error = _entero(datos.get("print_error"), 0xFFFFFFFF) or 0
    if error == CANCELADO_A_MANO:
        error = 0
        estado = "libre" if estado == "fallida" else estado
    codigo = f"{error:08X}"
    return {
        "estado": estado,
        "trabajo": str(datos.get("subtask_name") or "")[:MAX_NOMBRE].strip(),
        "avance": _entero(datos.get("mc_percent"), 100) or 0,
        "minutos_restantes": _entero(datos.get("mc_remaining_time"), 100_000),
        "capa": _entero(datos.get("layer_num")), "capas": _entero(datos.get("total_layer_num")),
        "temp_boquilla": _entero(datos.get("nozzle_temper"), 1000),
        "temp_cama": _entero(datos.get("bed_temper"), 1000),
        "codigo_error": f"{codigo[:4]}_{codigo[4:]}" if error else "",
        "filamentos": _filamentos(datos.get("ams")),
    }
