# Guía: importar un modelo de MakerWorld → cotización → Figura en el admin

Objetivo: pegar una URL de MakerWorld (ej.
`https://makerworld.com/es/models/3174389-skiped-v2-wall-mount-hat-holder#profileId-3589313`)
y que SamyVerce:

1. Extraiga los datos del modelo (nombre, gramos, horas, imágenes, categorías, tags).
2. Calcule la cotización con el cotizador existente (`services/cotizador.py`).
3. Cree la **Pieza** (`InventarioPieza`) con todos los costos y la **Figura** en el admin,
   enlazadas con `FiguraPieza`.

---

## 0. Estado: implementado (rama `feat/importar-makerworld`)

| Pieza | Archivo |
|---|---|
| Parseo y validación del modelo, marcador | `apps/produccion/services/makerworld.py` |
| Cotizar + crear Pieza/Figura/imágenes | `apps/produccion/services/importador_modelo.py` |
| Vista del admin | `apps/produccion/views/importar_makerworld.py` → `/admin/produccion/figura/importar-makerworld/` |
| Plantilla | `templates/admin/produccion/figura/importar_makerworld.html` |
| Botón en la lista de Figuras | `templates/admin/produccion/figura/change_list.html` |
| API (JWT) | `apps/produccion/views/importar_makerworld_api.py` → `POST /api/v1/importar/makerworld/` |
| Tests | `apps/produccion/tests/test_makerworld.py`, `test_importador_modelo.py`, `test_importar_makerworld_views.py` |

### Cómo se usa
1. Admin → **Figuras** → botón **🌐 Importar de MakerWorld**.
2. La primera vez: abre «¿Cómo importar desde MakerWorld?» y **arrastra el botón
   «⬇ Importar a SamyVerce» a la barra de marcadores** de Chrome. El marcador ya trae la URL
   de tu servidor (se genera con el dominio desde el que abriste el admin: si lo arrastras desde
   producción apunta a producción; desde `localhost`, a local).
3. En MakerWorld abre el modelo, elige el perfil de impresión y pulsa el marcador.
4. Se abre la vista previa con gramos, horas, imágenes, licencia y la cotización. Ajusta
   insumo, impresora, post-proceso, empaques (y si quieres, nombre/gramos/horas) → **Recalcular**.
5. Marca «Revisé la licencia…» → **Crear pieza y figura**. Te lleva a la figura creada.

Sin marcador: en la misma pantalla llena nombre, URL, gramos y horas a mano.

### Imágenes y archivo 3MF
- El marcador envía hasta **20 imágenes**: portada + fotos del perfil + galería del diseño.
- **3MF**: el marcador pide a MakerWorld el enlace de descarga del perfil
  (`/api/v1/design-service/instance/<id>/f3mf?type=download`). **Requiere haber iniciado sesión en
  MakerWorld** en ese navegador; si no, la vista previa muestra «El 3MF no vino con el marcador».
  En ese caso descarga el 3MF y súbelo en el campo «Archivo 3MF» antes de crear.
- Imágenes y 3MF se descargan **en segundo plano** (evita el timeout de 120 s de gunicorn al subir a
  Drive): tras crear, recarga la figura en unos segundos.
- Seguridad: solo se descargan URLs https de dominios permitidos (`bblmw.com`, `bambulab.com`,
  `amazonaws.com`, `cloudfront.net`), las redirecciones se validan y el 3MF debe ser un ZIP válido.
- Funciona igual en Chrome y Safari. En **local** el navegador bloquea que makerworld.com abra
  `127.0.0.1`: usa la caja «¿No se abrió la pestaña?» y pega con Cmd+V.

### API
```bash
curl -X POST https://TU_DOMINIO/api/v1/importar/makerworld/ \
  -H "Authorization: Bearer <token>" -H "Content-Type: application/json" \
  -d '{"modelo": { ...JSON del marcador... }, "solo_cotizar": true}'
```
Campos: `modelo` (o `nombre`, `url`, `gramos`, `horas`), `insumo_id`, `impresora_id`,
`tiempo_postproceso_horas`, `empaques`, `descargar_imagenes`, `procesar_ia`,
`confirmo_licencia`, `solo_cotizar`. Respuestas: 200 cotización, 201 creada, 400 inválido,
403 sin permiso, 409 ya importado, 424 sin Variables Fijas.

> Las secciones 2–3 son el diseño original; el código real está en los archivos de arriba.

---

## 1. Lo que descubrimos de MakerWorld (verificado el 2026-12-03)

### 1.1 No hay API pública oficial
MakerWorld (Bambu Lab) no publica una API documentada. La página es una app Next.js y
**todos los datos vienen embebidos** en el HTML dentro de
`<script id="__NEXT_DATA__" type="application/json">`.

### 1.2 Los servidores bloquean peticiones automatizadas
Un `curl`/`requests` desde un servidor recibe **HTTP 403 (Cloudflare)**. Esto pasará igual
desde Fly.io. Por eso **no conviene** que Django descargue la página directamente
(se rompería en cualquier momento, y saltarse la protección va contra sus términos).

➡️ La extracción debe hacerse **desde tu navegador**, donde la página carga normal.

### 1.3 Dónde está cada dato

Ruta base: `__NEXT_DATA__.props.pageProps.design`

| Dato | Campo en MakerWorld | Ejemplo (modelo 3174389) |
|---|---|---|
| ID del diseño | `design.id` (también en la URL `/models/<id>-slug`) | `3174389` |
| Nombre | `design.title` (ya traducido si la URL es `/es/`) | "Skiped V2 – Soporte de pared para sombreros" |
| Descripción (HTML) | `design.summary` | — |
| Imagen portada | `design.coverUrl` | `https://makerworld.bblmw.com/...png` |
| Galería | `design.designExtension.design_pictures[].url` | varias |
| Categorías | `design.categories[].name` | Organizadores, Herramientas |
| Tags | `design.tags[]` | porta sombreros, montaje en pared… |
| Licencia | `design.license` | "MakerWorld Exclusive License" |
| Perfiles de impresión | `design.instances[]` | 3 perfiles |
| **Perfil seleccionado** | `instances[].id` == número después de `#profileId-` | `3589313` |
| **Gramos** | `instance.weight` | `91` |
| **Tiempo** | `instance.prediction` (**segundos**) | `12112` s → **3,36 h** |
| Filamentos | `instance.extention.modelInfo.plates[].filaments[]` → `type`, `color`, `usedG` | PLA-CF, #A0A0A0, 91 g |
| Nº de materiales / AMS | `instance.materialCnt`, `instance.needAms` | 1, false |

> ⚠️ Ojo: el `#profileId-XXXX` de la URL **no** es `instance.profileId`, es `instance.id`.
> Si la URL no trae `#profileId`, usar `design.defaultInstanceId`.

> ⚠️ Cada perfil tiene gramos y tiempo distintos (en este modelo: 91 g/3,36 h, 53 g/1,96 h, 92 g/3,19 h).
> Siempre cotizar con el perfil que eligió el usuario.

---

## 2. Arquitectura recomendada

```
 MakerWorld (en tu Chrome)                     SamyVerce (Django)
 ┌───────────────────────┐   1. clic marcador  ┌──────────────────────────────────────┐
 │ página del modelo     │ ─────────────────▶ │ /admin/produccion/figura/            │
 │ __NEXT_DATA__ (JSON)  │   datos compactos   │   importar-makerworld/  (GET)        │
 └───────────────────────┘   en la URL         │   → vista previa + cotización        │
                                               │   → elegir insumo/impresora/postproc │
                                               │ (POST "Confirmar")                   │
                                               │   → services/importador_makerworld   │
                                               │       cotizar() → InventarioPieza    │
                                               │       Figura + FiguraPieza           │
                                               │       categorías, etiquetas, imágenes│
                                               └──────────────────────────────────────┘
```

**Por qué un marcador (bookmarklet) y no API directa desde el navegador:**
- Un `fetch` POST desde `makerworld.com` a tu dominio necesitaría CORS + token JWT expuesto.
- Abrir una pestaña con un **GET** a tu admin no necesita CORS y usa tu sesión del admin
  (las cookies `SameSite=Lax` sí viajan en navegaciones GET). El POST final se hace
  desde tu propio dominio, con CSRF normal de Django.

**Plan B (siempre disponible):** en la misma pantalla del admin, una caja para pegar la URL
y escribir gramos/horas a mano. Sirve para modelos de Printables/Thingiverse o si
MakerWorld cambia su estructura.

---

## 3. Pasos de implementación

### Paso 1 — Servicio de parseo: `apps/produccion/services/makerworld.py`
Responsabilidad única: convertir el JSON del marcador en un objeto validado.

```python
from dataclasses import dataclass, field
import re

MAKERWORLD_URL_RE = re.compile(r"^https://makerworld\.com/(?:[a-z]{2}(?:-[A-Z]{2})?/)?models/(\d+)")
SEGUNDOS_POR_HORA = 3600
MAX_IMAGENES = 6

@dataclass(frozen=True)
class FilamentoMW:
    tipo: str
    color_hex: str
    gramos: float

@dataclass(frozen=True)
class ModeloMakerWorld:
    design_id: int
    instance_id: int
    url: str
    titulo: str
    descripcion_html: str
    gramos: float
    tiempo_horas: float
    imagenes: tuple[str, ...]
    categorias: tuple[str, ...]
    tags: tuple[str, ...]
    licencia: str
    filamentos: tuple[FilamentoMW, ...] = field(default_factory=tuple)

def parsear_payload(payload: dict) -> ModeloMakerWorld:
    """Valida el JSON enviado por el marcador. Lanza ValueError con mensaje claro."""
    url = str(payload.get("url", ""))
    if not MAKERWORLD_URL_RE.match(url):
        raise ValueError("La URL no es de un modelo de MakerWorld.")
    gramos = float(payload.get("gramos") or 0)
    segundos = float(payload.get("segundos") or 0)
    if gramos <= 0 or segundos <= 0:
        raise ValueError("El modelo no trae gramos/tiempo; ingrésalos a mano.")
    imagenes = tuple(
        u for u in payload.get("imagenes", [])
        if isinstance(u, str) and u.startswith("https://makerworld.bblmw.com/")
    )[:MAX_IMAGENES]          # lista blanca de dominio → evita SSRF al descargar
    return ModeloMakerWorld(
        design_id=int(payload["design_id"]),
        instance_id=int(payload["instance_id"]),
        url=url,
        titulo=str(payload.get("titulo", ""))[:255],
        descripcion_html=str(payload.get("descripcion", "")),
        gramos=round(gramos, 2),
        tiempo_horas=round(segundos / SEGUNDOS_POR_HORA, 2),   # 12112 s → 3.36 h
        imagenes=imagenes,
        categorias=tuple(str(c)[:100] for c in payload.get("categorias", [])),
        tags=tuple(str(t)[:100] for t in payload.get("tags", [])),
        licencia=str(payload.get("licencia", "")),
        filamentos=tuple(
            FilamentoMW(f.get("type", ""), f.get("color", ""), float(f.get("usedG") or 0))
            for f in payload.get("filamentos", [])
        ),
    )
```

### Paso 2 — Servicio de importación: `apps/produccion/services/importador_makerworld.py`
Reutiliza `cotizar()`; todo dentro de una transacción.

```python
from django.db import transaction
from apps.produccion.models import (
    InventarioPieza, Figura, FiguraPieza, FiguraImagen, CategoriaFigura, EtiquetaFigura,
)
from apps.produccion.services.cotizador import cotizar

CAMPOS_COSTO = (
    "costo_material", "costo_energia", "costo_tiempo", "subtotal_produccion",
    "amortizacion_fallos", "depreciacion_pieza", "mantenimiento_preventivo",
    "costo_total_real", "precio_venta_sugerido",
)

def cotizar_modelo(modelo, *, variables, impresora=None, insumo=None,
                   postproceso_horas=0.0, empaques=1):
    return cotizar(
        nombre_pieza=modelo.titulo, peso_gramos=modelo.gramos,
        tiempo_impresion_horas=modelo.tiempo_horas,
        tiempo_postproceso_horas=postproceso_horas, costo_empaque_override=empaques,
        variables=variables, impresora=impresora, insumo=insumo,
    )

@transaction.atomic
def crear_figura_desde_makerworld(modelo, *, empresa, variables, impresora=None,
                                  insumo=None, postproceso_horas=0.0, empaques=1,
                                  descargar_imagenes=True, procesar_ia=False):
    # 1. Evitar duplicados: misma URL de referencia = misma pieza
    url_ref = f"https://makerworld.com/models/{modelo.design_id}#profileId-{modelo.instance_id}"
    if InventarioPieza.objects.filter(empresa=empresa, url_referencia=url_ref).exists():
        raise ValueError("Este modelo/perfil ya fue importado.")

    # 2. Cotizar con la lógica existente
    r = cotizar_modelo(modelo, variables=variables, impresora=impresora, insumo=insumo,
                       postproceso_horas=postproceso_horas, empaques=empaques)

    # 3. Pieza con todos los costos
    pieza = InventarioPieza.objects.create(
        empresa=empresa, nombre=modelo.titulo,
        peso_gramos=modelo.gramos, tiempo_impresion_horas=modelo.tiempo_horas,
        tiempo_postproceso_horas=postproceso_horas, costo_empaque=r.costo_empaque_final,
        url_referencia=url_ref,
        **{c: getattr(r, c) for c in CAMPOS_COSTO},
    )

    # 4. Figura + relación
    figura = Figura.objects.create(empresa=empresa, nombre=modelo.titulo,
                                   descripcion=_limpiar_html(modelo.descripcion_html))
    FiguraPieza.objects.create(figura=figura, pieza=pieza, insumo=insumo, cantidad=1)

    # 5. Categorías y etiquetas (get_or_create por empresa)
    figura.categorias.set([
        CategoriaFigura.objects.get_or_create(empresa=empresa, nombre=n)[0]
        for n in modelo.categorias
    ])
    figura.etiquetas.set([
        EtiquetaFigura.objects.get_or_create(empresa=empresa, nombre=n)[0]
        for n in modelo.tags[:10]
    ])

    # 6. Imágenes (después del commit, para no dejar la transacción abierta con red)
    if descargar_imagenes and modelo.imagenes:
        transaction.on_commit(lambda: _descargar_imagenes(figura.pk, modelo.imagenes, procesar_ia))
    return figura, pieza, r
```

`_descargar_imagenes` usa `requests.get(url, timeout=15)` (las imágenes del CDN
`makerworld.bblmw.com` sí se descargan desde servidor), valida `Content-Type: image/*`
y tamaño máximo, y crea `FiguraImagen` con `ContentFile`. Poner `obj._skip_ia = not procesar_ia`
para decidir si pasa por Vertex (cuesta dinero por imagen).

### Paso 3 — Vista del admin (en `FiguraAdmin.get_urls`)
Agregar a la lista existente en `apps/produccion/admin/figura.py`:

```python
path("importar-makerworld/",
     self.admin_site.admin_view(importar_makerworld_view),
     name="figuras_importar_makerworld"),
```

`apps/produccion/views/importar_makerworld.py`:
- **GET** `?d=<base64-json>` → `parsear_payload` → `cotizar_modelo` → renderiza
  `templates/admin/produccion/figura/importar_makerworld.html` con:
  imágenes, gramos, horas, perfil, licencia, desglose de costos y precio sugerido,
  y un formulario para elegir **insumo**, **impresora**, **horas de post-proceso**,
  **empaques**, "descargar imágenes" y "procesar con IA". Recotiza al cambiar (JS o recarga).
- **GET** sin `d` → formulario manual (Plan B: URL + gramos + horas).
- **POST** "Confirmar" → `crear_figura_desde_makerworld(...)` →
  `messages.success` y redirect a `admin:produccion_figura_change` de la nueva figura.
- Empresa: reutilizar la lógica del `EmpresaMixin` (`request.user.perfil.empresa`).
- Botón "Importar de MakerWorld" en `change_list` de Figuras (como el de catálogo PDF).

### Paso 4 — El marcador (bookmarklet)
Crear un marcador en Chrome cuya URL sea esto (cambiar `TU_DOMINIO`):

```javascript
javascript:(()=>{try{
const D=JSON.parse(document.getElementById('__NEXT_DATA__').textContent).props.pageProps.design;
const m=location.hash.match(/profileId-(\d+)/);
const id=m?+m[1]:D.defaultInstanceId;
const I=D.instances.find(i=>i.id===id)||D.instances[0];
const fil=(I.extention?.modelInfo?.plates||[]).flatMap(p=>p.filaments||[]);
const p={url:location.href.split('?')[0],design_id:D.id,instance_id:I.id,
titulo:D.title,descripcion:(D.summary||'').slice(0,1500),gramos:I.weight,segundos:I.prediction,
perfil:I.title,licencia:D.license,
imagenes:[D.coverUrl,...(D.designExtension?.design_pictures||[]).map(x=>x.url)].slice(0,6),
categorias:(D.categories||[]).map(c=>c.name),tags:(D.tags||[]).slice(0,10),
filamentos:fil.map(f=>({type:f.type,color:f.color,usedG:f.usedG}))};
const b=btoa(unescape(encodeURIComponent(JSON.stringify(p))));
window.open('https://TU_DOMINIO/admin/produccion/figura/importar-makerworld/?d='+encodeURIComponent(b),'_blank');
}catch(e){alert('No pude leer el modelo: '+e.message)}})();
```

Uso: abrir el modelo en MakerWorld → elegir el perfil de impresión → clic en el marcador.

> Si la URL resultante queda muy larga (>8 KB) por la descripción, recortar `descripcion`
> o usar el Plan C: el marcador copia el JSON al portapapeles (`navigator.clipboard.writeText`)
> y la pantalla del admin tiene un `<textarea>` para pegarlo.

### Paso 5 — Endpoint API (opcional, para app móvil o automatizaciones)
`POST /api/v1/importar/makerworld/` (no bajo `figuras/` para no chocar con `figuras/<pk>/` del router) con JWT, mismo payload JSON, mismo servicio.
Con `?solo_cotizar=1` devuelve la cotización sin crear nada. Registrar en `urls.py`
junto a `cotizador_urls`. Si se quisiera llamar desde el navegador en makerworld.com,
habría que habilitar CORS solo para `https://makerworld.com` (`django-cors-headers`).

### Paso 6 — Pruebas (`apps/produccion/tests/test_importar_makerworld.py`)
Guardar un fixture JSON reducido del modelo 3174389 y probar:
- `parsear_payload`: 12112 s → 3.36 h; URL inválida → `ValueError`; gramos 0 → `ValueError`;
  imágenes de otro dominio se descartan.
- `crear_figura_desde_makerworld`: crea 1 Pieza con costos == `cotizar()`, 1 Figura,
  1 FiguraPieza, categorías/etiquetas sin duplicar; segunda importación → error de duplicado.
- Vista admin: GET con `d` muestra precio; POST redirige a la figura (imágenes mockeadas).

---

## 4. Ejemplo con el modelo de referencia

Entrada: perfil "0.2mm capa, 2 paredes, 15% de relleno" → **91 g**, **12112 s = 3,36 h**, PLA-CF.

Con las Variables Fijas por defecto (rollo 80.000 COP/1000 g, 0,15 kW, 850 COP/kWh,
fallos 10 %, ganancia 35 %, impresora 1.500.000/5000 h, mantenimiento 200.000/año),
sin post-proceso ni empaque, el cálculo queda aprox.:

| Concepto | COP |
|---|---|
| Material (91/1000 × 80.000) | 7.280 |
| Energía (0,15 × 3,36 × 850) | 428,40 |
| Subtotal | 7.708,40 |
| Fallos 10 % | 770,84 |
| Depreciación (1.500.000/5000 × 3,36) | 1.008 |
| Mantenimiento (200.000/8760 × 3,36) | 76,71 |
| **Costo total** | **9.563,95** |
| Precio (÷ 0,65) | 14.713,77 |
| **Precio sugerido (redondeo a 1.000)** | **15.000** |

(Los valores reales dependerán de tus Variables Fijas, el insumo y la impresora elegidos.)

---

## 5. Riesgos y decisiones

- **Licencias:** muchos modelos son "MakerWorld Exclusive License" o *Standard Digital File
  License*, que **no permiten vender las impresiones** sin permiso del creador (salvo que el
  creador lo autorice o tenga licencia comercial). Mostrar la licencia en la vista previa y
  pedir confirmación explícita antes de crear la figura para venta.
- **Imágenes:** son del creador. Para el catálogo público conviene usar fotos propias de la
  impresión o las generadas por IA; las de MakerWorld como referencia interna.
- **Cambios de estructura:** MakerWorld puede renombrar campos. El parseo está aislado en el
  marcador + `parsear_payload`, y el Plan B manual siempre funciona.
- **Multi-color (AMS):** si `materialCnt > 1`, cada `filaments[].usedG` puede mapearse a
  `FiguraPiezaMaterial` buscando el `Insumo` activo por tipo y color. Dejarlo para una fase 2.
- **Multi-placa:** el peso/tiempo de la instancia ya es el total de todas las placas; se cotiza
  como una sola pieza. Separar por placa es opcional (fase 2).

## 6. Orden sugerido de trabajo

1. `services/makerworld.py` + tests (TDD).
2. `services/importador_makerworld.py` + tests.
3. Vista admin + plantilla + botón en lista de Figuras.
4. Marcador (bookmarklet) y prueba de punta a punta con el modelo 3174389.
5. (Opcional) endpoint API y multi-color.
