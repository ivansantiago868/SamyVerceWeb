"""
Verifica que las piezas STL se puedan imprimir en la Bambu Lab A1:
sólido cerrado (sin bordes abiertos) y que quepan en el volumen de 256 mm.
Corre dentro de Blender (sin interfaz):

  blender -b --python verificar_modelo.py -- --salida ./diseno pieza_a.stl pieza_b.stl:rojo

Escribe verificacion.json y termina con código 1 si alguna pieza falla.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import bmesh
import bpy

VOLUMEN_A1_MM = (256.0, 256.0, 256.0)
MM3_POR_CM3 = 1000.0


def _args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Verifica STL para la Bambu Lab A1.")
    parser.add_argument("piezas", nargs="+", help="ruta.stl (se ignora ':color' si viene)")
    parser.add_argument("--salida", type=Path, required=True)
    return parser.parse_args(argv)


def _sin_color(arg: str) -> Path:
    nombre = Path(arg).name
    return Path(arg.rsplit(":", 1)[0]) if ":" in nombre else Path(arg)


def _cabe_en_a1(medidas: tuple[float, float, float]) -> bool:
    """Cabe si la altura cabe y la base cabe en la cama, permitiendo girarla 90°."""
    x, y, z = medidas
    ancho, fondo, alto = VOLUMEN_A1_MM
    return z <= alto and ((x <= ancho and y <= fondo) or (y <= ancho and x <= fondo))


def verificar(ruta: Path) -> dict:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.wm.stl_import(filepath=str(ruta))
    obj = bpy.context.selected_objects[0]

    malla = bmesh.new()
    malla.from_mesh(obj.data)
    bmesh.ops.remove_doubles(malla, verts=malla.verts, dist=1e-4)
    bordes_abiertos = sum(1 for e in malla.edges if not e.is_manifold)
    volumen_cm3 = round(abs(malla.calc_volume()) / MM3_POR_CM3, 2)
    triangulos = len(malla.faces)
    malla.free()

    medidas = tuple(round(d, 1) for d in obj.dimensions)
    cabe = _cabe_en_a1(medidas)
    return {
        "archivo": str(ruta),
        "medidas_mm": medidas,
        "triangulos": triangulos,
        "bordes_abiertos": bordes_abiertos,
        "volumen_cm3": volumen_cm3,
        "cabe_en_a1": cabe,
        "ok": bordes_abiertos == 0 and cabe and volumen_cm3 > 0,
    }


def main() -> int:
    args = _args()
    rutas = [_sin_color(p).resolve() for p in args.piezas]
    faltantes = [str(r) for r in rutas if not r.is_file()]
    if faltantes:
        print(f"Error: no existen {', '.join(faltantes)}", file=sys.stderr)
        return 1

    resultados = [verificar(r) for r in rutas]
    args.salida.mkdir(parents=True, exist_ok=True)
    (args.salida / "verificacion.json").write_text(json.dumps(resultados, indent=2, ensure_ascii=False))
    for r in resultados:
        estado = "OK" if r["ok"] else "REVISAR"
        x, y, z = r["medidas_mm"]
        print(f"[{estado}] {Path(r['archivo']).name}: {x}×{y}×{z} mm, "
              f"{r['volumen_cm3']} cm³, bordes abiertos {r['bordes_abiertos']}, "
              f"cabe en A1: {'sí' if r['cabe_en_a1'] else 'no'}")
    return 0 if all(r["ok"] for r in resultados) else 1


if __name__ == "__main__":
    sys.exit(main())
