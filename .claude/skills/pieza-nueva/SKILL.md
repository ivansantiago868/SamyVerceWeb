---
name: pieza-nueva
description: Diseña una pieza nueva para imprimir en 3D a partir de fotos, un video o una descripción. La modela en Blender, la lamina para la Bambu Lab A1 con PLA Basic, hace el render final con sus colores y la cotiza para el cliente, deteniéndose a pedir "go" antes de laminar y antes de publicar en samyverce.com. Úsala cuando el usuario pida diseñar, modelar o cotizar una pieza nueva desde una imagen, un video o unas indicaciones.
---

# /pieza-nueva

Flujo de SAMYVERCE para pasar de una referencia (foto, video o texto) a una pieza lista
para imprimir, con fotos de producto y precio. Habla siempre en español.

Herramientas: `herramientas/pieza_nueva/` en este repo (ver su README). Abreviaturas:

```bash
H=/Users/ivancho/Downloads/SamyVerceWeb1/herramientas/pieza_nueva
B=/Applications/Blender.app/Contents/MacOS/Blender
```

## Reglas que no se rompen

- **Dos "go" explícitos.** No laminar ni hacer la entrega sin el GO #1, y no publicar sin el
  GO #2. Un "se ve bien" con dudas no es un go: pregunta.
- **No tocar trabajo existente.** Cada pieza vive en su propia carpeta. No modificar la escena
  que el usuario tenga abierta en Blender ni proyectos anteriores, salvo que lo pida.
- **Generar con IA cuesta dinero.** `generate_3d` (Tripo) o cualquier generación de imagen o
  video gasta créditos: pregunta antes de usarla.
- **Máximo 4 colores** (AMS lite) y solo colores de `paleta.py` o un hex que dé el usuario.
- Si un paso falla, dilo con el error y lo que vas a hacer, sin saltarlo.

## 0. Carpeta de trabajo

```
~/SamyVerce_piezas/<slug>/
  entrada/    fotos, video, instrucciones.txt, fotogramas/
  diseno/     <slug>.py (script del modelo), <slug>.blend, STL por color, preview/
  laminado/   <slug>_A1.3mf, G-code, laminado.json
  entrega/    renders finales, cotizacion.md, ficha.json
```

`<slug>` en minúsculas con guiones (ej. `soporte-control-ps5`). Si el usuario adjuntó imágenes
en el chat y no están en disco, pídele que las deje en `entrada/` o que te dé la ruta.

Si hay video, saca fotogramas y míralos:

```bash
$B -b --python $H/extraer_fotogramas.py -- entrada/video.mp4 --salida entrada/fotogramas --cantidad 8
```

## 1. Ficha técnica

Mira las referencias y propón una ficha corta:

- qué es y para qué se usa;
- medidas generales en mm (de las indicaciones o estimadas; si es algo que encaja con otro
  objeto, pide la medida real);
- piezas en que se divide y color de cada una;
- cara que va sobre la cama, y si necesita soportes.

Pregunta solo lo que falte de verdad. Con la ficha clara, sigue sin esperar.

## 2. Modelado en Blender

Por defecto, escribe `diseno/<slug>.py` y córrelo sin interfaz
(`$B -b --python diseno/<slug>.py`). Así es reproducible y no toca el Blender abierto del
usuario. Usa el MCP de Blender (`mcp__blender__*`) solo para mirar o ajustar en vivo si el
usuario lo pide, y en un archivo nuevo.

Unidades: 1 unidad de Blender = 1 mm. El script guarda `<slug>.blend` y **un STL por color**,
todos en las mismas coordenadas (así el render y el laminado los arman juntos).

Según el tipo de pieza:

- **Mecánica o funcional** (soportes, organizadores, adaptadores): perfiles extruidos con bmesh,
  primitivas y booleanos EXACT, con biseles de 1 a 2 mm. Paredes de al menos 1.2 mm, holgura de
  0.2 a 0.3 mm en encajes, base plana y voladizos de 45° o menos.
- **Pixel art o relieve**: rejilla de píxeles, un color por celda, bandas de altura por color.
- **Orgánica** (figuras, personajes): pregunta si se usa Tripo (`generate_3d`, cuesta un crédito).
  Después escala a la medida, cierra la malla, aplana la base y separa los colores en partes.

Verifica antes de mostrar y corrige hasta que todo salga OK:

```bash
$B -b --python $H/verificar_modelo.py -- --salida diseno diseno/*.stl
```

## 3. Vista previa → GO #1

```bash
$B -b --python $H/render_producto.py -- --salida diseno/preview --nombre "<Nombre>" diseno/cuerpo.stl:rojo ...
```

Muestra las vistas (léelas tú primero para revisar que se vean bien) junto con las medidas y
los colores. Pregunta: **"¿Le doy go al laminado?"** Si pide cambios, ajusta el script y repite
los pasos 2 y 3.

## 4. Laminado (después del GO #1)

```bash
python3 $H/laminar.py diseno/cuerpo.stl:rojo diseno/tapa.stl:negro --nombre "<Nombre>" --salida laminado
```

Usa `--soportes` si hay voladizos de más de 45° o si Bambu avisa. Para varias copias, pasa el
STL varias veces. Revisa los avisos por placa.

## 5. Render final y cotización

```bash
$B -b --python $H/render_producto.py -- --salida entrega --nombre "<Nombre>" diseno/cuerpo.stl:rojo ...
python3 $H/cotizar.py "laminado/laminado.json=<Nombre para el cliente>" --postproceso <h> --empaque <n> --salida entrega
```

Post-proceso: 0 si sale lista de la cama; súmale horas si lleva soportes, lijado o ensamble.

## 6. Entrega → GO #2

Escribe `entrega/ficha.json` (lo usa la publicación):

```json
{
  "nombre": "Nombre para el cliente",
  "descripcion": "Dos o tres frases para el catálogo",
  "categoria": "Hogar",
  "precio": 19000,
  "colores": ["negro"],
  "medidas_mm": [108.3, 108.8, 40.0],
  "imagenes": ["entrega/<Nombre>_tres_cuartos.png", "entrega/<Nombre>_frente.png", "entrega/<Nombre>_lateral.png"],
  "archivo_3mf": "laminado/<slug>_A1.3mf",
  "horas": 1.355,
  "gramos": 61.0,
  "postproceso_horas": 0,
  "empaques": 0
}
```

Envía al usuario el render principal y muestra las dos tablas de `cotizacion.md`. Termina con
**"¿Lo subo a samyverce.com?"**

## 7. Publicación (después del GO #2)

Solo con un GO #2 explícito del usuario:

```bash
python3 $H/publicar.py ~/SamyVerce_piezas/<slug> --usuario <usuario> --si-publicar
```

Usa `--insumo-id` / `--impresora-id` si el usuario indica el rollo o la impresora del
inventario (el precio final se recalcula en el servidor con esos costos). El script sube
los renders y el 3MF, crea la figura y deja `entrega/publicado.json`; si ese archivo ya
existe, no publica de nuevo.

La clave vive en el llavero de macOS. Si el script dice que no la encuentra, pídele al usuario
que corra él mismo (la escribe cuando se la pida, nunca en el chat):

```bash
security add-generic-password -s samyverce.com -a <usuario> -w
```

Después revisa que la figura aparezca en `https://samyverce.com/api/v1/figuras/publico/`
y dile al usuario el número de figura y el precio publicado. La figura queda visible en el
catálogo de inmediato.
