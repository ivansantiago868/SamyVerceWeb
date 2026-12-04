"""
services/makerworld.py
Convierte los datos de un modelo de MakerWorld (enviados por el marcador del
navegador) o los ingresados a mano en un ModeloImportado validado e inmutable.

MakerWorld no tiene API pública y bloquea peticiones desde servidores (403),
por eso los datos se leen en el navegador del usuario desde __NEXT_DATA__.
Ver docs/importar_makerworld.md.
"""
from __future__ import annotations

import base64
import binascii
import html
import json
import re
from dataclasses import dataclass, field
from urllib.parse import urlparse

from django.utils.html import strip_tags

MAKERWORLD_URL_RE = re.compile(
    r"^https://makerworld\.com/(?:[a-z]{2}(?:-[a-zA-Z]{2,4})?/)?models/(\d+)"
)
CDN_IMAGENES_PERMITIDO = "https://makerworld.bblmw.com/"
# Dominios desde los que el servidor puede descargar (lista blanca anti-SSRF).
# El 3MF llega como enlace firmado temporal del CDN de Bambu Lab.
DOMINIOS_DESCARGA_PERMITIDOS = ("bblmw.com", "bambulab.com", "amazonaws.com", "cloudfront.net")
SEGUNDOS_POR_HORA = 3600
MAX_IMAGENES = 20
MAX_TAGS = 10
MAX_LARGO_NOMBRE = 255
MAX_LARGO_ETIQUETA = 100
MAX_LARGO_DESCRIPCION = 2000
MAX_LARGO_PAYLOAD = 30_000
MAX_LARGO_URL_ARCHIVO = 2000


@dataclass(frozen=True)
class FilamentoImportado:
    tipo: str
    color_hex: str
    gramos: float


@dataclass(frozen=True)
class ArchivoRemoto:
    nombre: str
    url: str


@dataclass(frozen=True)
class ModeloImportado:
    FUENTE_MAKERWORLD = "makerworld"
    FUENTE_MANUAL = "manual"

    fuente: str
    titulo: str
    gramos: float
    tiempo_horas: float
    url: str = ""
    design_id: int | None = None
    instance_id: int | None = None
    perfil: str = ""
    descripcion: str = ""
    licencia: str = ""
    imagenes: tuple[str, ...] = field(default_factory=tuple)
    categorias: tuple[str, ...] = field(default_factory=tuple)
    tags: tuple[str, ...] = field(default_factory=tuple)
    filamentos: tuple[FilamentoImportado, ...] = field(default_factory=tuple)
    archivo_3mf: ArchivoRemoto | None = None
    aviso_3mf: str = ""


# ── Helpers de validación ─────────────────────────────────────────

def url_descarga_permitida(url: str) -> bool:
    """True si la URL es https y su dominio está en la lista blanca."""
    try:
        partes = urlparse(url)
    except ValueError:
        return False
    host = (partes.hostname or "").lower()
    return partes.scheme == "https" and any(
        host == d or host.endswith("." + d) for d in DOMINIOS_DESCARGA_PERMITIDOS
    )


def _archivo_3mf(valor) -> ArchivoRemoto | None:
    if not isinstance(valor, dict):
        return None
    url = str(valor.get("url") or "").strip()
    if len(url) > MAX_LARGO_URL_ARCHIVO or not url_descarga_permitida(url):
        return None
    nombre = re.sub(r"[^\w.\- ]", "_", str(valor.get("nombre") or "modelo.3mf")).strip()[:150]
    if not nombre.lower().endswith(".3mf"):
        nombre = f"{nombre or 'modelo'}.3mf"
    return ArchivoRemoto(nombre=nombre, url=url)

def _numero_positivo(valor, nombre: str) -> float:
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        raise ValueError(f"El valor de {nombre} no es un número válido.")
    if numero <= 0:
        raise ValueError(f"El valor de {nombre} debe ser mayor que cero.")
    return numero


def _entero(valor, nombre: str) -> int:
    try:
        return int(valor)
    except (TypeError, ValueError):
        raise ValueError(f"El identificador {nombre} no es válido.")


def _titulo(valor) -> str:
    titulo = str(valor or "").strip()[:MAX_LARGO_NOMBRE]
    if not titulo:
        raise ValueError("El modelo no tiene nombre.")
    return titulo


def _texto_plano(valor) -> str:
    # Espacio antes de cada etiqueta para que "</h2><p>" no pegue las palabras.
    con_espacios = re.sub(r"<", " <", str(valor or ""))
    texto = html.unescape(strip_tags(con_espacios))
    return re.sub(r"\s+", " ", texto).strip()[:MAX_LARGO_DESCRIPCION]


def _lista_textos(valores, limite: int | None = None) -> tuple[str, ...]:
    if not isinstance(valores, list):
        return ()
    limpios = []
    for valor in valores:
        texto = str(valor or "").strip()[:MAX_LARGO_ETIQUETA]
        if texto and texto not in limpios:
            limpios.append(texto)
    return tuple(limpios[:limite] if limite else limpios)


def _imagenes(valores) -> tuple[str, ...]:
    if not isinstance(valores, list):
        return ()
    # Lista blanca de dominio: el servidor descargará estas URLs (evita SSRF).
    validas = [
        u for u in valores
        if isinstance(u, str) and u.startswith(CDN_IMAGENES_PERMITIDO)
    ]
    return tuple(dict.fromkeys(validas))[:MAX_IMAGENES]


def _filamentos(valores) -> tuple[FilamentoImportado, ...]:
    if not isinstance(valores, list):
        return ()
    resultado = []
    for f in valores:
        if not isinstance(f, dict):
            continue
        try:
            gramos = float(f.get("usedG") or 0)
        except (TypeError, ValueError):
            gramos = 0.0
        resultado.append(FilamentoImportado(
            tipo=str(f.get("type") or "")[:50],
            color_hex=str(f.get("color") or "")[:9],
            gramos=round(gramos, 2),
        ))
    return tuple(resultado)


# ── API pública ───────────────────────────────────────────────────

def decodificar_payload(texto: str) -> dict:
    """Acepta JSON plano o JSON en base64 (lo que envía el marcador)."""
    texto = (texto or "").strip()
    if not texto or len(texto) > MAX_LARGO_PAYLOAD:
        raise ValueError("Los datos del modelo están vacíos o son demasiado grandes.")
    if texto.lower().startswith("http"):
        raise ValueError(
            "Pegaste la URL del modelo. MakerWorld no deja leerla desde el servidor: "
            "abre el modelo y pulsa el marcador «Importar a SamyVerce», luego pega lo que copió."
        )
    if not texto.startswith("{"):
        try:
            texto = base64.b64decode(texto, validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError, ValueError):
            raise ValueError("Los datos del modelo no tienen un formato válido.")
    try:
        datos = json.loads(texto)
    except json.JSONDecodeError:
        raise ValueError("Los datos del modelo no son un JSON válido.")
    if not isinstance(datos, dict):
        raise ValueError("Los datos del modelo deben ser un objeto JSON.")
    return datos


def parsear_payload(payload: dict) -> ModeloImportado:
    """Valida el JSON enviado por el marcador de MakerWorld."""
    url = str(payload.get("url") or "").strip()
    if not MAKERWORLD_URL_RE.match(url):
        raise ValueError("La URL no corresponde a un modelo de MakerWorld.")
    gramos = _numero_positivo(payload.get("gramos"), "gramos")
    segundos = _numero_positivo(payload.get("segundos"), "tiempo de impresión")
    return ModeloImportado(
        fuente=ModeloImportado.FUENTE_MAKERWORLD,
        titulo=_titulo(payload.get("titulo")),
        gramos=round(gramos, 2),
        tiempo_horas=round(segundos / SEGUNDOS_POR_HORA, 2),
        url=url,
        design_id=_entero(payload.get("design_id"), "design_id"),
        instance_id=_entero(payload.get("instance_id"), "instance_id"),
        perfil=str(payload.get("perfil") or "")[:MAX_LARGO_NOMBRE],
        descripcion=_texto_plano(payload.get("descripcion")),
        licencia=str(payload.get("licencia") or "")[:MAX_LARGO_ETIQUETA],
        imagenes=_imagenes(payload.get("imagenes")),
        categorias=_lista_textos(payload.get("categorias")),
        tags=_lista_textos(payload.get("tags"), MAX_TAGS),
        filamentos=_filamentos(payload.get("filamentos")),
        archivo_3mf=_archivo_3mf(payload.get("archivo_3mf")),
        aviso_3mf=str(payload.get("aviso_3mf") or "")[:300],
    )


def modelo_manual(titulo: str, gramos, horas, url: str = "") -> ModeloImportado:
    """Plan B: datos escritos a mano (cualquier sitio o sin URL)."""
    return ModeloImportado(
        fuente=ModeloImportado.FUENTE_MANUAL,
        titulo=_titulo(titulo),
        gramos=round(_numero_positivo(gramos, "gramos"), 2),
        tiempo_horas=round(_numero_positivo(horas, "horas"), 2),
        url=(url or "").strip()[:500],
    )


def url_referencia(modelo: ModeloImportado) -> str:
    """URL canónica guardada en la pieza; sirve para detectar duplicados."""
    if modelo.fuente == ModeloImportado.FUENTE_MAKERWORLD and modelo.design_id:
        return f"https://makerworld.com/models/{modelo.design_id}#profileId-{modelo.instance_id}"
    return modelo.url


# ── Marcador (bookmarklet) ───────────────────────────────────────
# Sin comillas dobles: se inserta dentro de un atributo href.
_BOOKMARKLET_JS = (
    "(async()=>{"
    "const n=document.getElementById('__NEXT_DATA__');"
    "if(!n){alert('Abre la página de un modelo de MakerWorld.');return;}"
    # La pestaña se abre YA (dentro del clic) para que el bloqueador de ventanas no la frene.
    "const w=window.open('about:blank','_blank');"
    "try{"
    "const D=JSON.parse(n.textContent).props.pageProps.design;"
    "const m=location.hash.match(/profileId-(\\d+)/);"
    "const id=m?Number(m[1]):D.defaultInstanceId;"
    "const I=D.instances.find(i=>i.id===id)||D.instances[0];"
    "const fil=((I.extention&&I.extention.modelInfo&&I.extention.modelInfo.plates)||[])"
    ".flatMap(p=>p.filaments||[]);"
    "const u=x=>typeof x==='string'?x:(x&&x.url);"
    "const pics=[D.coverUrl].concat((I.pictures||[]).map(u),"
    "((D.designExtension&&D.designExtension.design_pictures)||[]).map(u))"
    ".filter((x,i,a)=>x&&a.indexOf(x)===i).slice(0,20);"
    "const p={url:location.origin+location.pathname+location.hash,design_id:D.id,instance_id:I.id,"
    "titulo:D.title,descripcion:(D.summaryTranslated||D.summary||'').slice(0,1000),gramos:I.weight,"
    "segundos:I.prediction,perfil:I.title,licencia:D.license,imagenes:pics,"
    "categorias:(D.categories||[]).map(c=>c.name),tags:(D.tags||[]).slice(0,10),"
    "filamentos:fil.map(f=>({type:f.type,color:f.color,usedG:f.usedG}))};"
    # 3MF: enlace firmado temporal; MakerWorld exige haber iniciado sesión.
    "try{const r=await fetch('/api/v1/design-service/instance/'+I.id+'/f3mf?type=download',"
    "{credentials:'include'});const j=await r.json();"
    "if(r.ok&&j.url){p.archivo_3mf={nombre:j.name||'modelo.3mf',url:j.url};}"
    "else{p.aviso_3mf=j.error||j.message||('MakerWorld respondió '+r.status);}}"
    "catch(e){p.aviso_3mf='No se pudo pedir el 3MF: '+e.message;}"
    "const b=btoa(unescape(encodeURIComponent(JSON.stringify(p))));"
    # También al portapapeles: si el navegador bloquea la pestaña, se pega en la página.
    "try{await navigator.clipboard.writeText(b);}catch(e){}"
    # Los datos van tras el # (el navegador no lo envía al servidor: sin límite de URL
    # ni enlaces firmados en los logs); la página los reenvía por POST.
    "const destino='__DESTINO__#d='+encodeURIComponent(b);"
    "if(w){w.location.href=destino;}else{window.open(destino,'_blank');}"
    "}catch(e){if(w){w.close();}alert('No se pudo leer el modelo: '+e.message);}})();"
)


def construir_bookmarklet(url_destino: str) -> str:
    """Devuelve el código del marcador apuntando a la vista de importación."""
    destino = url_destino.replace("'", "").replace('"', "")
    return "javascript:" + _BOOKMARKLET_JS.replace("__DESTINO__", destino)
