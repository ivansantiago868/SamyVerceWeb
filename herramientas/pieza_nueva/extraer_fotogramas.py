"""
Saca fotogramas repartidos a lo largo de un video, para usarlos como referencia
del diseño. Usa Blender porque lee video sin necesitar ffmpeg instalado.

  blender -b --python extraer_fotogramas.py -- video.mp4 --salida ./entrada/fotogramas --cantidad 8
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import bpy

CANTIDAD_POR_DEFECTO = 8


def _args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Extrae fotogramas de un video.")
    parser.add_argument("video", type=Path)
    parser.add_argument("--salida", type=Path, required=True)
    parser.add_argument("--cantidad", type=int, default=CANTIDAD_POR_DEFECTO)
    return parser.parse_args(argv)


def main() -> int:
    args = _args()
    if not args.video.is_file():
        print(f"Error: no existe {args.video}", file=sys.stderr)
        return 1

    bpy.ops.wm.read_factory_settings(use_empty=True)
    escena = bpy.context.scene
    editor = escena.sequence_editor_create()
    coleccion = editor.strips if hasattr(editor, "strips") else editor.sequences
    clip = coleccion.new_movie("video", str(args.video.resolve()), channel=1, frame_start=1)
    total = clip.frame_final_duration
    if total <= 0:
        print("Error: Blender no pudo leer el video.", file=sys.stderr)
        return 1

    if clip.elements:
        escena.render.resolution_x = clip.elements[0].orig_width
        escena.render.resolution_y = clip.elements[0].orig_height
    escena.render.resolution_percentage = 100
    escena.render.image_settings.file_format = "PNG"

    args.salida.mkdir(parents=True, exist_ok=True)
    cantidad = max(1, min(args.cantidad, total))
    paso = total / cantidad
    for i in range(cantidad):
        cuadro = 1 + int(paso * i + paso / 2)
        escena.frame_set(cuadro)
        escena.render.filepath = str(args.salida.resolve() / f"fotograma_{i + 1:02d}.png")
        bpy.ops.render.render(write_still=True)
        print(f"Fotograma {cuadro}/{total}: {escena.render.filepath}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
