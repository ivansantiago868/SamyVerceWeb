"""
Cotiza piezas laminadas con el cotizador de samyverce.com y arma dos tablas:
una interna (tiempo, filamento, costo real, precio) y otra para el cliente (pieza y precio).

Uso:
  python3 cotizar.py laminado/laminado.json --salida ./entrega
  python3 cotizar.py "a/laminado.json=Elevadores JVC TM-550U (par)" b/laminado.json --postproceso 0.5

Cada entrada es la ruta a un laminado.json, con '=Nombre para el cliente' opcional.
Los precios están en pesos colombianos.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from laminar import horas_legibles  # noqa: E402

API_COTIZADOR = os.environ.get("SAMYVERCE_API", "https://samyverce.com/api/v1") + "/cotizador/"
TIMEOUT_SEGUNDOS = 30


@dataclass(frozen=True)
class Entrada:
    nombre: str
    nombre_cliente: str
    gramos: float
    horas: float


@dataclass(frozen=True)
class Cotizacion:
    entrada: Entrada
    costo_real: float
    precio: int


def leer_entrada(arg: str) -> Entrada:
    ruta, _, nombre_cliente = arg.partition("=")
    datos = json.loads(Path(ruta).read_text())
    for campo in ("nombre", "total_gramos", "total_horas"):
        if campo not in datos:
            raise ValueError(f"{ruta} no tiene '{campo}'; ¿es un laminado.json?")
    return Entrada(
        nombre=datos["nombre"],
        nombre_cliente=nombre_cliente.strip() or datos["nombre"],
        gramos=float(datos["total_gramos"]),
        horas=float(datos["total_horas"]),
    )


def cotizar(entrada: Entrada, *, postproceso_horas: float, empaques: float) -> Cotizacion:
    cuerpo = json.dumps({
        "nombre_pieza": entrada.nombre,
        "peso_gramos": entrada.gramos,
        "tiempo_impresion_horas": entrada.horas,
        "tiempo_postproceso_horas": postproceso_horas,
        "costo_empaque_override": empaques,
    }).encode()
    peticion = urllib.request.Request(API_COTIZADOR, data=cuerpo, method="POST",
                                      headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(peticion, timeout=TIMEOUT_SEGUNDOS) as respuesta:
            datos = json.load(respuesta)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"El cotizador respondió {e.code}: {e.read().decode()[:300]}") from e
    resultado = datos["resultado"]
    return Cotizacion(entrada=entrada, costo_real=resultado["costo_total_real"],
                      precio=int(resultado["precio_venta_sugerido"]))


def pesos(valor: float) -> str:
    return "$" + f"{round(valor):,}".replace(",", ".")


def tabla_interna(cotizaciones: list[Cotizacion]) -> str:
    filas = ["| Pieza | Tiempo | Filamento | Costo real | Precio sugerido |",
             "|---|---|---|---|---|"]
    filas += [
        f"| {c.entrada.nombre} | {horas_legibles(c.entrada.horas)} | {c.entrada.gramos:g} g "
        f"| {pesos(c.costo_real)} | {pesos(c.precio)} |"
        for c in cotizaciones
    ]
    return "\n".join(filas)


def tabla_cliente(cotizaciones: list[Cotizacion]) -> str:
    filas = ["| Pieza | Precio |", "|---|---|"]
    filas += [f"| {c.entrada.nombre_cliente} | {pesos(c.precio)} |" for c in cotizaciones]
    return "\n".join(filas)


def documento(cotizaciones: list[Cotizacion], *, postproceso_horas: float, empaques: float) -> str:
    return (
        "## Tabla interna\n\n" + tabla_interna(cotizaciones)
        + "\n\n## Tabla para el cliente\n\n" + tabla_cliente(cotizaciones)
        + f"\n\nPesos colombianos. Post-proceso: {postproceso_horas:g} h por pieza; "
          f"empaques: {empaques:g}.\n"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Cotiza laminados con el cotizador de SAMYVERCE.")
    parser.add_argument("entradas", nargs="+", help="laminado.json[=Nombre para el cliente]")
    parser.add_argument("--postproceso", type=float, default=0.0, help="Horas de post-proceso por pieza")
    parser.add_argument("--empaque", type=float, default=0.0, help="Cantidad de empaques por pieza")
    parser.add_argument("--salida", type=Path, help="Carpeta donde guardar cotizacion.md")
    args = parser.parse_args()

    try:
        cotizaciones = [cotizar(leer_entrada(e), postproceso_horas=args.postproceso, empaques=args.empaque)
                        for e in args.entradas]
    except (OSError, ValueError, RuntimeError, KeyError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    texto = documento(cotizaciones, postproceso_horas=args.postproceso, empaques=args.empaque)
    print(texto)
    if args.salida:
        args.salida.mkdir(parents=True, exist_ok=True)
        (args.salida / "cotizacion.md").write_text(texto)
    return 0


if __name__ == "__main__":
    sys.exit(main())
