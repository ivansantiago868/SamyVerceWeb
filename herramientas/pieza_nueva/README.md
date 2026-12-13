# Pieza nueva: laminar, renderizar y cotizar

Herramientas locales (corren en el Mac, no en el servidor) para pasar de un STL a
precio y fotos de producto. Fase 1 del flujo automático `/pieza-nueva`.

Requisitos: Bambu Studio y Blender en `/Applications`, conexión a samyverce.com.

## 1. Laminar (Bambu Lab A1, boquilla 0.4, 0.20 mm Standard, PLA Basic)

```bash
python3 laminar.py cuerpo.stl:rojo tapa.stl:negro --nombre "Mi pieza" --salida ./laminado
python3 laminar.py soporte.stl --soportes --nombre "Soporte" --salida ./laminado
```

Deja `Mi_pieza_A1.3mf`, el G-code por placa y `laminado.json` (horas y gramos).
Colores: un nombre de `paleta.py` (rojo, negro, gris, azul…) o un hex. Máximo 4 (AMS lite).
Para imprimir varias copias, pasa el mismo STL varias veces.

## 2. Render de producto (colores finales PLA Basic)

```bash
/Applications/Blender.app/Contents/MacOS/Blender -b --python render_producto.py -- \
  --salida ./entrega --nombre "Mi pieza" cuerpo.stl:rojo tapa.stl:negro
```

Tres vistas (frente, tres_cuartos, lateral) con fondo blanco y sombra, más una versión
`_transparente.png` de cada una. Cycles en la GPU: ~40 s (la primera vez tarda más
mientras Blender compila la GPU).

## 3. Cotizar (cotizador de samyverce.com)

```bash
python3 cotizar.py "laminado/laminado.json=Nombre para el cliente" --postproceso 0.5 --salida ./entrega
```

Imprime y guarda `cotizacion.md` con la tabla interna y la tabla para el cliente.

## Perfiles

`perfiles/*.json` son los perfiles del sistema de Bambu Studio con la herencia ya resuelta.
Si Bambu Studio se actualiza y el laminado falla, hay que regenerarlos.

## Pruebas

```bash
python3 -m unittest discover -s herramientas/pieza_nueva/tests -t herramientas/pieza_nueva/tests
```

## Otras herramientas (fase 2)

```bash
# ¿Se puede imprimir? Sólido cerrado y cabe en la A1 (256 mm). Deja verificacion.json.
/Applications/Blender.app/Contents/MacOS/Blender -b --python verificar_modelo.py -- --salida ./diseno pieza.stl

# Fotogramas de un video de referencia (sin ffmpeg).
/Applications/Blender.app/Contents/MacOS/Blender -b --python extraer_fotogramas.py -- video.mp4 --salida ./fotogramas --cantidad 8
```

El flujo completo lo lleva la habilidad `/pieza-nueva` (`.claude/skills/pieza-nueva/SKILL.md`).
