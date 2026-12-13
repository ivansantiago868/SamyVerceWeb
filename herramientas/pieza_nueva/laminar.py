"""
Lamina piezas STL para la Bambu Lab A1 (boquilla 0.4, 0.20 mm Standard, PLA Basic)
con Bambu Studio por línea de comandos y deja un resumen en laminado.json.

Uso:
  python3 laminar.py pieza_a.stl:rojo pieza_b.stl:negro --nombre "Mi pieza" --salida ./laminado
  python3 laminar.py soporte.stl --soportes --nombre "Soporte" --salida ./laminado

Cada pieza lleva su color (nombre de la paleta PLA Basic o hex). Cada color distinto
se carga como un filamento del AMS (máximo 4).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from paleta import parsear_pieza  # noqa: E402

BAMBU_CLI = Path("/Applications/BambuStudio.app/Contents/MacOS/BambuStudio")
PERFILES = Path(__file__).parent / "perfiles"
MAX_COLORES_AMS = 4
TIMEOUT_SEGUNDOS = 30 * 60
SEGUNDOS_POR_HORA = 3600


@dataclass(frozen=True)
class Placa:
    numero: int
    horas: float
    gramos: float
    aviso: str


@dataclass(frozen=True)
class ResumenLaminado:
    nombre: str
    placas: tuple[Placa, ...]
    total_horas: float
    total_gramos: float
    colores: tuple[str, ...]
    soportes: bool
    archivo_3mf: str

    def tiempo_legible(self) -> str:
        return horas_legibles(self.total_horas)


def horas_legibles(horas: float) -> str:
    minutos = round(horas * 60)
    return f"{minutos // 60}h{minutos % 60:02d}m"


def resumir_resultado(resultado: dict, *, nombre: str, colores: tuple[str, ...],
                      soportes: bool, archivo_3mf: str) -> ResumenLaminado:
    """Convierte el result.json de Bambu Studio en un resumen de tiempo y gramos."""
    if resultado.get("return_code") != 0:
        raise RuntimeError(f"Bambu Studio falló: {resultado.get('error_string', 'sin detalle')}")
    placas = tuple(
        Placa(
            numero=p["id"],
            horas=round(p["total_predication"] / SEGUNDOS_POR_HORA, 3),
            gramos=round(sum(f["total_used_g"] for f in p.get("filaments", [])), 1),
            aviso=p.get("warning_message", ""),
        )
        for p in resultado.get("sliced_plates", [])
    )
    if not placas:
        raise RuntimeError("Bambu Studio no laminó ninguna placa.")
    return ResumenLaminado(
        nombre=nombre,
        placas=placas,
        total_horas=round(sum(p.horas for p in placas), 3),
        total_gramos=round(sum(p.gramos for p in placas), 1),
        colores=colores,
        soportes=soportes,
        archivo_3mf=archivo_3mf,
    )


def _preparar_perfiles(destino: Path, colores: tuple[str, ...],
                       soportes: bool) -> tuple[Path, Path, list[Path]]:
    destino.mkdir(parents=True, exist_ok=True)
    maquina = PERFILES / "machine.json"

    proceso = json.loads((PERFILES / "process.json").read_text())
    ruta_proceso = destino / "process.json"
    ruta_proceso.write_text(json.dumps({**proceso, "enable_support": "1" if soportes else "0"}, indent=1))

    base_filamento = json.loads((PERFILES / "filament.json").read_text())
    filamentos = []
    for i, color in enumerate(colores, start=1):
        ruta = destino / f"filamento_{i}.json"
        ruta.write_text(json.dumps({**base_filamento, "filament_colour": [color]}, indent=1))
        filamentos.append(ruta)
    return maquina, ruta_proceso, filamentos


def nombre_archivo(nombre: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in nombre).strip("_") or "pieza"


def laminar(piezas: list[tuple[str, str]], *, nombre: str, salida: Path,
            soportes: bool = False, ensamblar: bool = False) -> ResumenLaminado:
    faltantes = [r for r, _ in piezas if not Path(r).is_file()]
    if faltantes:
        raise FileNotFoundError(f"No existen: {', '.join(faltantes)}")
    if not BAMBU_CLI.exists():
        raise FileNotFoundError(f"No encuentro Bambu Studio en {BAMBU_CLI}")

    colores = tuple(dict.fromkeys(c for _, c in piezas))
    if len(colores) > MAX_COLORES_AMS:
        raise ValueError(f"{len(colores)} colores; el AMS lite admite {MAX_COLORES_AMS}.")

    salida = salida.resolve()
    salida.mkdir(parents=True, exist_ok=True)
    (salida / "result.json").unlink(missing_ok=True)
    maquina, proceso, filamentos = _preparar_perfiles(salida / "_perfiles", colores, soportes)
    ids = ",".join(str(colores.index(c) + 1) for _, c in piezas)
    archivo_3mf = salida / f"{nombre_archivo(nombre)}_A1.3mf"

    comando = [
        str(BAMBU_CLI),
        "--load-settings", f"{maquina};{proceso}",
        "--load-filaments", ";".join(str(f) for f in filamentos),
        "--load-filament-ids", ids,
        *(["--assemble"] if ensamblar else []),
        "--arrange", "1", "--orient", "0",
        "--slice", "0",
        # Bambu exige solo el nombre: lo guarda dentro de --outputdir (una ruta absoluta falla).
        "--export-3mf", archivo_3mf.name,
        "--outputdir", str(salida),
        *[str(Path(r).resolve()) for r, _ in piezas],
    ]
    proceso_cli = subprocess.run(comando, capture_output=True, text=True, timeout=TIMEOUT_SEGUNDOS)
    ruta_resultado = salida / "result.json"
    if not ruta_resultado.exists():
        raise RuntimeError(f"Bambu Studio no dejó result.json:\n{proceso_cli.stderr[-2000:]}")

    resumen = resumir_resultado(
        json.loads(ruta_resultado.read_text()),
        nombre=nombre, colores=colores, soportes=soportes, archivo_3mf=str(archivo_3mf),
    )
    (salida / "laminado.json").write_text(json.dumps(asdict(resumen), indent=2, ensure_ascii=False))
    return resumen


def main() -> int:
    parser = argparse.ArgumentParser(description="Lamina STL para la Bambu Lab A1 con PLA Basic.")
    parser.add_argument("piezas", nargs="+", help="ruta.stl[:color] (nombre de la paleta o hex)")
    parser.add_argument("--nombre", required=True, help="Nombre de la pieza para el resumen")
    parser.add_argument("--salida", type=Path, required=True, help="Carpeta de salida")
    parser.add_argument("--soportes", action="store_true", help="Activa soportes tree(auto)")
    parser.add_argument("--ensamblar", action="store_true",
                        help="Une las piezas en un solo objeto multicolor, respetando sus posiciones")
    args = parser.parse_args()

    try:
        resumen = laminar([parsear_pieza(p) for p in args.piezas],
                          nombre=args.nombre, salida=args.salida, soportes=args.soportes,
                          ensamblar=args.ensamblar)
    except (FileNotFoundError, ValueError, RuntimeError, subprocess.TimeoutExpired) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    print(f"{resumen.nombre}: {resumen.tiempo_legible()}, {resumen.total_gramos} g, "
          f"{len(resumen.placas)} placa(s) → {resumen.archivo_3mf}")
    for placa in resumen.placas:
        if placa.aviso:
            print(f"  Aviso placa {placa.numero}: {placa.aviso}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
