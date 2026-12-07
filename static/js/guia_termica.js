/*
 * guia_termica.js — Sticker de guía de envío para impresoras térmicas de etiquetas.
 *
 * 1. Dibuja el sticker en un <canvas> a 203 dpi (8 puntos por mm).
 * 2. Lo deja en blanco y negro puro (sin grises, como imprime la térmica).
 * 3. Lo imprime con el diálogo de impresión del navegador (una página por paquete),
 *    en la impresora de etiquetas instalada en el sistema (p. ej. «Etiquetas Y813 100x150»).
 */
(function () {
  "use strict";

  var PUNTOS_POR_MM = 8;               // 203 dpi
  var CLAVE_PREFS = "guia_termica_prefs_v1";
  var MAX_PAQUETES = 50;
  var ESCALA_INICIAL = 1.45;           // se reduce hasta que todo quepa
  var MAX_INTENTOS_AJUSTE = 8;
  var UMBRAL_NEGRO = 150;              // luminancia por debajo de esto = punto negro
  var AJUSTE_ALTO_MM = 0.5;            // evita que el redondeo cree una página en blanco
  var ALTO_LOGO_MM = 13;
  var MAX_ANCHO_LOGO_MM = 45;
  var FRACCION_MAX_LOGO = 0.42;         // del ancho útil: deja sitio al título

  var $ = function (id) { return document.getElementById(id); };
  var logo = null;                     // Image ya cargada, o null si la empresa no tiene

  // ── Preferencias del navegador (tamaño) ─────────────────────
  function leerPrefs() {
    try { return JSON.parse(window.localStorage.getItem(CLAVE_PREFS) || "{}"); }
    catch (e) { return {}; }
  }
  function guardarPrefs(prefs) {
    try { window.localStorage.setItem(CLAVE_PREFS, JSON.stringify(prefs)); }
    catch (e) { /* almacenamiento bloqueado: no es crítico */ }
  }

  // ── Lectura del formulario ──────────────────────────────────────────────
  function valor(id) { var el = $(id); return el ? el.value.trim() : ""; }

  function tamanoEtiqueta() {
    var partes = valor("g-tamano").split("x");
    var ancho = parseFloat(partes[0]) || 100;
    var alto = parseFloat(partes[1]) || 150;
    return { anchoMm: ancho, altoMm: alto };
  }

  function numeroPaquetes() {
    var n = parseInt(valor("g-paquetes"), 10);
    if (!(n >= 1)) { return 1; }
    return Math.min(n, MAX_PAQUETES);
  }

  function datosFormulario() {
    return {
      remitenteNombre: valor("g-remitente_nombre"),
      remitenteNit: valor("g-remitente_nit"),
      remitenteTelefono: valor("g-remitente_telefono"),
      remitenteDireccion: valor("g-remitente_direccion"),
      destNombre: valor("g-destinatario_nombre"),
      destDocumento: valor("g-destinatario_documento"),
      destTelefono: valor("g-destinatario_telefono"),
      destDireccion: valor("g-destinatario_direccion"),
      destCiudad: valor("g-destinatario_ciudad"),
      pedidos: valor("g-pedidos"),
      transportadora: valor("g-transportadora"),
      numeroGuia: valor("g-numero_guia"),
      observaciones: valor("g-observaciones"),
      fecha: valor("g-fecha"),
      fragil: $("g-fragil").checked,
    };
  }

  // ── Dibujo del sticker ──────────────────────────────────────────────────
  function partirLineas(ctx, texto, anchoMax, maxLineas) {
    var lineas = [];
    String(texto || "").split(/\n/).forEach(function (parrafo) {
      var actual = "";
      parrafo.split(/\s+/).filter(Boolean).forEach(function (palabra) {
        var prueba = actual ? actual + " " + palabra : palabra;
        if (ctx.measureText(prueba).width <= anchoMax || !actual) {
          actual = prueba;
        } else {
          lineas.push(actual);
          actual = palabra;
        }
      });
      if (actual) { lineas.push(actual); }
    });
    if (lineas.length > maxLineas) {
      lineas = lineas.slice(0, maxLineas);
      lineas[maxLineas - 1] = lineas[maxLineas - 1].replace(/.{0,2}$/, "…");
    }
    return lineas;
  }

  /* Encabezado negro con el título y la fecha (cuando no hay logo). */
  function encabezadoNegro(ctx, d, ancho, m, u) {
    var altoEnc = Math.round(9 * u);
    ctx.fillRect(0, 0, ancho, altoEnc + m);
    ctx.fillStyle = "#fff";
    ctx.font = "bold " + Math.round(5 * u) + "px Arial, Helvetica, sans-serif";
    ctx.fillText("GUÍA DE ENVÍO", m, m + Math.round(1.5 * u));
    if (d.fecha) {
      ctx.font = "bold " + Math.round(3.4 * u) + "px Arial, Helvetica, sans-serif";
      ctx.fillText(d.fecha, ancho - m - ctx.measureText(d.fecha).width, m + Math.round(2.4 * u));
    }
    ctx.fillStyle = "#000";
    return altoEnc + m + Math.round(2.5 * u);
  }

  /* Logo a la izquierda; título y fecha a la derecha; línea gruesa debajo. */
  function encabezadoConLogo(ctx, d, ancho, m, u) {
    var alto = Math.round(ALTO_LOGO_MM * u);
    var anchoLogo = Math.min(Math.round(MAX_ANCHO_LOGO_MM * u),
                             Math.round((ancho - 2 * m) * FRACCION_MAX_LOGO),
                             Math.round(alto * logo.naturalWidth / logo.naturalHeight));
    var altoLogo = Math.round(anchoLogo * logo.naturalHeight / logo.naturalWidth);
    ctx.drawImage(logoTramado(anchoLogo, altoLogo), m, m + Math.round((alto - altoLogo) / 2));
    // El título se achica si no cabe entre el logo y el borde derecho.
    var libre = ancho - 2 * m - anchoLogo - Math.round(3 * u);
    var titulo = "GUÍA DE ENVÍO";
    var tamTitulo = 4.6 * u;
    ctx.font = "bold " + Math.round(tamTitulo) + "px Arial, Helvetica, sans-serif";
    var anchoTitulo = ctx.measureText(titulo).width;
    if (anchoTitulo > libre) {
      tamTitulo *= libre / anchoTitulo;
      ctx.font = "bold " + Math.floor(tamTitulo) + "px Arial, Helvetica, sans-serif";
    }
    ctx.fillText(titulo, ancho - m - ctx.measureText(titulo).width, m + Math.round(2 * u));
    if (d.fecha) {
      ctx.font = "bold " + Math.round(Math.min(3.4 * u, tamTitulo * 0.8)) + "px Arial, Helvetica, sans-serif";
      ctx.fillText(d.fecha, ancho - m - ctx.measureText(d.fecha).width,
                   m + Math.round(2 * u + tamTitulo * 1.35));
    }
    var y = m + alto + Math.round(1.5 * u);
    ctx.fillRect(m, y, ancho - 2 * m, Math.max(3, Math.round(0.8 * u)));
    return y + Math.round(3 * u);
  }

  /* Logo al tamaño final en blanco y negro con tramado (Floyd–Steinberg), para que
     los colores y degradados se vean como puntos en la térmica y no desaparezcan. */
  function logoTramado(ancho, alto) {
    var lienzo = document.createElement("canvas");
    lienzo.width = ancho;
    lienzo.height = alto;
    var ctx = lienzo.getContext("2d");
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, ancho, alto);
    ctx.drawImage(logo, 0, 0, ancho, alto);
    var img = ctx.getImageData(0, 0, ancho, alto);
    var px = img.data;
    var gris = new Float32Array(ancho * alto);
    for (var i = 0; i < gris.length; i++) { gris[i] = px[i * 4]; }
    for (var y = 0; y < alto; y++) {
      for (var x = 0; x < ancho; x++) {
        var k = y * ancho + x;
        var nuevo = gris[k] < 128 ? 0 : 255;
        var error = gris[k] - nuevo;
        gris[k] = nuevo;
        if (x + 1 < ancho) { gris[k + 1] += error * 7 / 16; }
        if (y + 1 < alto) {
          if (x > 0) { gris[k + ancho - 1] += error * 3 / 16; }
          gris[k + ancho] += error * 5 / 16;
          if (x + 1 < ancho) { gris[k + ancho + 1] += error / 16; }
        }
      }
    }
    for (var j = 0; j < gris.length; j++) {
      px[j * 4] = px[j * 4 + 1] = px[j * 4 + 2] = gris[j];
      px[j * 4 + 3] = 255;
    }
    ctx.putImageData(img, 0, 0);
    return lienzo;
  }

  /* Dibuja el contenido y devuelve la altura usada (en puntos). */
  function dibujar(ctx, d, ancho, alto, escala, paquete, total) {
    var m = Math.round(3 * PUNTOS_POR_MM * escala);       // margen
    var util = ancho - 2 * m;
    var y = m;
    var u = PUNTOS_POR_MM * escala;                        // 1 mm escalado

    function fuente(mm, negrita) {
      ctx.font = (negrita ? "bold " : "") + Math.round(mm * u) + "px Arial, Helvetica, sans-serif";
    }
    function texto(t, mm, negrita, maxLineas) {
      if (!t) { return; }
      fuente(mm, negrita);
      partirLineas(ctx, t, util, maxLineas || 1).forEach(function (linea) {
        ctx.fillText(linea, m, y);
        y += Math.round(mm * u * 1.22);
      });
    }
    function etiqueta(t) {
      fuente(2.6, true);
      ctx.fillText(t, m, y);
      y += Math.round(3.6 * u);
    }
    function separador() {
      y += Math.round(1.2 * u);
      ctx.fillRect(m, y, util, Math.max(2, Math.round(0.4 * u)));
      y += Math.round(2 * u);
    }

    ctx.fillStyle = "#000";
    ctx.textBaseline = "top";

    y = logo ? encabezadoConLogo(ctx, d, ancho, m, u) : encabezadoNegro(ctx, d, ancho, m, u);

    etiqueta("REMITENTE");
    texto(d.remitenteNombre, 4, true, 1);
    texto([d.remitenteNit && "NIT " + d.remitenteNit, d.remitenteTelefono && "Tel. " + d.remitenteTelefono]
      .filter(Boolean).join("   "), 3.2, false, 1);
    texto(d.remitenteDireccion, 3.2, false, 2);
    separador();

    etiqueta("DESTINATARIO");
    texto(d.destNombre, 7, true, 2);
    texto(d.destTelefono && "Tel. " + d.destTelefono, 5.5, true, 1);
    texto(d.destDocumento, 3.6, false, 1);
    texto(d.destDireccion, 5, false, 4);
    texto(d.destCiudad && d.destCiudad.toUpperCase(), 6, true, 2);
    separador();

    texto("Pedido: " + (d.pedidos || "—"), 5, true, 2);
    texto([d.transportadora, d.numeroGuia && "Guía " + d.numeroGuia].filter(Boolean).join(" · "), 4.2, true, 1);
    texto(d.observaciones, 3.4, true, 3);

    // Pie: paquete N de M y FRÁGIL, pegado al borde inferior
    y += Math.round(2 * u);
    fuente(4.2, true);
    var caja = Math.round(8 * u);
    var usado = y + caja + m;
    y = Math.max(y, alto - caja - m);
    var txtPaq = "Paquete " + paquete + " de " + total;
    var anchoPaq = ctx.measureText(txtPaq).width + Math.round(4 * u);
    ctx.lineWidth = Math.max(2, Math.round(0.5 * u));
    ctx.strokeRect(ancho - m - anchoPaq, y, anchoPaq, caja);
    ctx.fillText(txtPaq, ancho - m - anchoPaq + Math.round(2 * u), y + Math.round(1.8 * u));
    if (d.fragil) {
      var anchoFr = ctx.measureText("FRÁGIL").width + Math.round(4 * u);
      ctx.fillRect(m, y, anchoFr, caja);
      ctx.fillStyle = "#fff";
      ctx.fillText("FRÁGIL", m + Math.round(2 * u), y + Math.round(1.8 * u));
      ctx.fillStyle = "#000";
    }
    return usado;
  }

  /* La impresora térmica solo imprime negro o blanco: se quitan los grises del
     suavizado para que lo impreso sea igual a la vista previa. */
  function binarizar(canvas) {
    var ctx = canvas.getContext("2d");
    var img = ctx.getImageData(0, 0, canvas.width, canvas.height);
    var px = img.data;
    for (var i = 0; i < px.length; i += 4) {
      var lum = 0.299 * px[i] + 0.587 * px[i + 1] + 0.114 * px[i + 2];
      var v = lum < UMBRAL_NEGRO ? 0 : 255;
      px[i] = px[i + 1] = px[i + 2] = v;
      px[i + 3] = 255;
    }
    ctx.putImageData(img, 0, 0);
  }

  /* Ajusta el tamaño de letra hasta que todo quepa en la etiqueta. */
  function renderizar(canvas, d, paquete, total) {
    var t = tamanoEtiqueta();
    var ancho = Math.round(t.anchoMm * PUNTOS_POR_MM);
    var alto = Math.round(t.altoMm * PUNTOS_POR_MM);
    canvas.width = ancho;
    canvas.height = alto;
    var ctx = canvas.getContext("2d");
    var escala = (ancho / (100 * PUNTOS_POR_MM)) * ESCALA_INICIAL;
    for (var intento = 0; intento < MAX_INTENTOS_AJUSTE; intento++) {
      ctx.fillStyle = "#fff";
      ctx.fillRect(0, 0, ancho, alto);
      var usado = dibujar(ctx, d, ancho, alto, escala, paquete, total);
      if (usado <= alto) { break; }
      escala *= Math.max(0.6, Math.min(0.97, (alto / usado) * 0.99));
    }
    binarizar(canvas);
    return canvas;
  }

  // ── Impresión ───────────────────────────────────────────────────────────
  /* Documento aparte solo con los stickers, al tamaño exacto de la etiqueta: así el
     navegador no encoge la página del admin para que quepa (Safari lo hace). */
  function documentoImpresion(imagenes, t) {
    var ancho = t.anchoMm + "mm";
    var alto = (t.altoMm - AJUSTE_ALTO_MM) + "mm";
    var estilo = "@page{size:" + t.anchoMm + "mm " + t.altoMm + "mm;margin:0}" +
      "html,body{margin:0;padding:0;background:#fff}" +
      "img{display:block;width:" + ancho + ";height:" + alto + ";image-rendering:pixelated;" +
      "break-after:page;page-break-after:always}" +
      "img:last-child{break-after:auto;page-break-after:auto}";
    var cuerpo = imagenes.map(function (src, i) {
      return '<img alt="Sticker ' + (i + 1) + '" src="' + src + '">';
    }).join("");
    return "<!DOCTYPE html><html><head><meta charset='utf-8'><title>Guía de envío</title>" +
      "<style>" + estilo + "</style></head><body>" + cuerpo + "</body></html>";
  }

  function imprimirSistema() {
    var t = tamanoEtiqueta();
    var total = numeroPaquetes();
    var d = datosFormulario();
    var imagenes = [];
    for (var p = 1; p <= total; p++) {
      imagenes.push(renderizar(document.createElement("canvas"), d, p, total).toDataURL("image/png"));
    }
    var anterior = $("g-marco-impresion");
    if (anterior) { anterior.remove(); }
    var marco = document.createElement("iframe");
    marco.id = "g-marco-impresion";
    marco.title = "Impresión de la guía";
    marco.style.cssText = "position:fixed;right:0;bottom:0;width:0;height:0;border:0;visibility:hidden";
    marco.onload = function () {
      marco.contentWindow.focus();
      marco.contentWindow.print();
    };
    marco.srcdoc = documentoImpresion(imagenes, t);
    document.body.appendChild(marco);
  }

  // ── Vista previa e inicialización ───────────────────────────────────────
  function actualizarVista() {
    renderizar($("g-canvas"), datosFormulario(), 1, numeroPaquetes());
    guardarPrefs({ tamano: valor("g-tamano") });
  }

  function cargarLogo(listo) {
    var nodo = $("g-logo");
    var src = nodo ? JSON.parse(nodo.textContent || '""') : "";
    if (!src) { listo(); return; }
    var img = new Image();
    img.onload = function () { logo = img; listo(); };
    img.onerror = function () { listo(); };   // sin logo: se usa el encabezado negro
    img.src = src;
  }

  function iniciar() {
    var prefs = leerPrefs();
    if (prefs.tamano) { $("g-tamano").value = prefs.tamano; }
    $("g-form").addEventListener("input", actualizarVista);
    $("g-form").addEventListener("change", actualizarVista);
    $("g-btn-sistema").addEventListener("click", imprimirSistema);
    actualizarVista();
    cargarLogo(actualizarVista);
  }

  document.addEventListener("DOMContentLoaded", iniciar);
})();
