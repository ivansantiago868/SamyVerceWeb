"""
Render de producto de una pieza con sus colores finales de PLA Basic.
Corre dentro de Blender (sin interfaz):

  blender -b --python render_producto.py -- --salida ./entrega --nombre "Mi pieza" \
      pieza_a.stl:rojo pieza_b.stl:negro

Las piezas se importan en sus coordenadas originales (así un modelo de varias partes
queda armado), se apoyan sobre el piso y se renderizan tres vistas:
frente, tres_cuartos y lateral, con fondo blanco de estudio.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).parent))
from paleta import hex_a_rgb_lineal, parsear_pieza  # noqa: E402

RESOLUCION = (1600, 1200)
MUESTRAS = 64
RUGOSIDAD_PLA = 0.45
COLOR_PISO = "#FFFFFF"
TAMANO_PISO_RADIOS = 400
VISTAS = {
    # nombre: (azimut en grados, elevación en grados)
    "frente": (0, 12),
    "tres_cuartos": (35, 25),
    "lateral": (90, 10),
}
MARGEN_ENCUADRE = 1.15


def _args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Render de producto con colores PLA Basic.")
    parser.add_argument("piezas", nargs="+", help="ruta.stl[:color]")
    parser.add_argument("--salida", type=Path, required=True)
    parser.add_argument("--nombre", default="pieza")
    return parser.parse_args(argv)


def _material(color: str) -> bpy.types.Material:
    mat = bpy.data.materials.new(f"PLA_{color}")
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*hex_a_rgb_lineal(color), 1.0)
    bsdf.inputs["Roughness"].default_value = RUGOSIDAD_PLA
    return mat


def _importar(piezas: list[tuple[str, str]]) -> list[bpy.types.Object]:
    objetos = []
    for ruta, color in piezas:
        if not Path(ruta).is_file():
            raise FileNotFoundError(ruta)
        bpy.ops.wm.stl_import(filepath=str(Path(ruta).resolve()))
        obj = bpy.context.selected_objects[0]
        obj.data.materials.append(_material(color))
        objetos.append(obj)
    return objetos


def _caja(objetos: list[bpy.types.Object]) -> tuple[Vector, Vector]:
    puntos = [o.matrix_world @ Vector(c) for o in objetos for c in o.bound_box]
    minimo = Vector((min(p.x for p in puntos), min(p.y for p in puntos), min(p.z for p in puntos)))
    maximo = Vector((max(p.x for p in puntos), max(p.y for p in puntos), max(p.z for p in puntos)))
    return minimo, maximo


def _centrar_en_piso(objetos: list[bpy.types.Object]) -> tuple[Vector, float]:
    minimo, maximo = _caja(objetos)
    desplazamiento = Vector((-(minimo.x + maximo.x) / 2, -(minimo.y + maximo.y) / 2, -minimo.z))
    for o in objetos:
        o.location = o.location + desplazamiento
    tam = maximo - minimo
    return Vector((0, 0, tam.z / 2)), tam.length / 2


def _motor_render(escena: bpy.types.Scene) -> None:
    """Cycles: permite un piso 'atrapa sombras' y fondo transparente."""
    escena.render.engine = "CYCLES"
    escena.cycles.samples = MUESTRAS
    escena.cycles.use_denoising = True
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "METAL"
        prefs.get_devices()
        for dispositivo in prefs.devices:
            dispositivo.use = True
        escena.cycles.device = "GPU"
    except (KeyError, TypeError):
        escena.cycles.device = "CPU"
    escena.render.film_transparent = True
    escena.render.image_settings.color_mode = "RGBA"


def _transformacion_estandar(escena: bpy.types.Scene) -> None:
    disponibles = [i.identifier for i in
                   bpy.types.ColorManagedViewSettings.bl_rna.properties["view_transform"].enum_items]
    if "Standard" in disponibles:
        escena.view_settings.view_transform = "Standard"


def _estudio(escena: bpy.types.Scene, radio: float) -> None:
    mundo = bpy.data.worlds.new("estudio")
    mundo.use_nodes = True
    fondo = next(n for n in mundo.node_tree.nodes if n.type == "BACKGROUND")
    fondo.inputs["Color"].default_value = (1, 1, 1, 1)
    fondo.inputs["Strength"].default_value = 1.0
    escena.world = mundo

    bpy.ops.mesh.primitive_plane_add(size=radio * TAMANO_PISO_RADIOS, location=(0, 0, 0))
    piso = bpy.context.active_object
    piso.data.materials.append(_material(COLOR_PISO))
    piso.is_shadow_catcher = True

    for nombre, rot, energia in (("clave", (50, 0, -35), 4.0), ("relleno", (60, 0, 140), 1.5)):
        luz = bpy.data.lights.new(nombre, "SUN")
        luz.energy = energia
        luz.angle = math.radians(8)
        obj = bpy.data.objects.new(nombre, luz)
        obj.rotation_euler = tuple(math.radians(a) for a in rot)
        escena.collection.objects.link(obj)
    _transformacion_estandar(escena)


def _camara(escena: bpy.types.Scene) -> bpy.types.Object:
    cam = bpy.data.objects.new("camara", bpy.data.cameras.new("camara"))
    cam.data.lens = 60
    escena.collection.objects.link(cam)
    escena.camera = cam
    return cam


def _apuntar(cam: bpy.types.Object, centro: Vector, radio: float, azimut: float, elevacion: float) -> None:
    ancho, alto = RESOLUCION
    fov_horizontal = 2 * math.atan(cam.data.sensor_width / (2 * cam.data.lens))
    fov = 2 * math.atan(math.tan(fov_horizontal / 2) * min(1, alto / ancho))
    distancia = radio * MARGEN_ENCUADRE / math.sin(fov / 2)
    az, el = math.radians(azimut), math.radians(elevacion)
    cam.location = centro + Vector((
        distancia * math.sin(az) * math.cos(el),
        -distancia * math.cos(az) * math.cos(el),
        distancia * math.sin(el),
    ))
    cam.rotation_euler = (centro - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.clip_start = distancia / 100
    cam.data.clip_end = distancia * 10


def _componer_sobre_blanco(origen: Path, destino: Path) -> None:
    """Pone el render transparente (con su sombra) sobre fondo blanco puro."""
    import numpy as np

    imagen = bpy.data.images.load(str(origen))
    ancho, alto = imagen.size
    pixeles = np.empty(ancho * alto * 4, dtype=np.float32)
    imagen.pixels.foreach_get(pixeles)
    rgba = pixeles.reshape(-1, 4)
    alfa = rgba[:, 3:4]
    rgb = rgba[:, :3] * alfa + (1.0 - alfa)
    resultado = np.concatenate([rgb, np.ones_like(alfa)], axis=1).ravel()

    salida = bpy.data.images.new("blanco", ancho, alto, alpha=True)
    salida.pixels.foreach_set(resultado)
    salida.filepath_raw = str(destino)
    salida.file_format = "PNG"
    salida.save()
    bpy.data.images.remove(imagen)
    bpy.data.images.remove(salida)


def main() -> int:
    args = _args()
    piezas = [parsear_pieza(p) for p in args.piezas]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    escena = bpy.context.scene

    objetos = _importar(piezas)
    centro, radio = _centrar_en_piso(objetos)
    _motor_render(escena)
    _estudio(escena, radio)
    cam = _camara(escena)
    escena.render.resolution_x, escena.render.resolution_y = RESOLUCION

    salida = args.salida.resolve()
    salida.mkdir(parents=True, exist_ok=True)
    base = "".join(c if c.isalnum() or c in "-_" else "_" for c in args.nombre).strip("_") or "pieza"
    for vista, (azimut, elevacion) in VISTAS.items():
        _apuntar(cam, centro, radio, azimut, elevacion)
        transparente = salida / f"{base}_{vista}_transparente.png"
        escena.render.filepath = str(transparente)
        bpy.ops.render.render(write_still=True)
        blanco = salida / f"{base}_{vista}.png"
        _componer_sobre_blanco(transparente, blanco)
        print(f"Render: {blanco}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
