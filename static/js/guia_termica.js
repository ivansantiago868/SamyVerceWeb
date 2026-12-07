/*
 * guia_termica.js — Sticker de guía de envío para impresoras térmicas de etiquetas.
 *
 * 1. Dibuja el sticker en un <canvas> a 203 dpi (8 puntos por mm).
 * 2. Lo imprime con el diálogo de impresión del navegador (una página por paquete),
 *    en la impresora de etiquetas instalada en el sistema (p. ej. «Etiquetas Y813 100x150»).
 */
(function () {
  "use strict";

  var PUNTOS_POR_MM = 8;               // 203 dpi
  var CLAVE_PREFS = "guia_termica_prefs_v1";
  var MAX_PAQUETES = 50;
  var ESCALA_INICIAL = 1.45;           // se reduce hasta que todo quepa
  var MAX_INTENTOS_AJUSTE = 8;

  var $ = function (id) { return document.getElementById(id); };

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

    // Encabezado negro
    var altoEnc = Math.round(9 * u);
    ctx.fillRect(0, 0, ancho, altoEnc + m);
    ctx.fillStyle = "#fff";
    fuente(5, true);
    ctx.fillText("GUÍA DE ENVÍO", m, m + Math.round(1.5 * u));
    if (d.fecha) {
      fuente(3.4, true);
      ctx.fillText(d.fecha, ancho - m - ctx.measureText(d.fecha).width, m + Math.round(2.4 * u));
    }
    ctx.fillStyle = "#000";
    y = altoEnc + m + Math.round(2.5 * u);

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
    return canvas;
  }

  // ── Diálogo de impresión del sistema ────────────────────────────────────
  function imprimirSistema() {
    var t = tamanoEtiqueta();
    var total = numeroPaquetes();
    var d = datosFormulario();
    var zona = $("g-zona-impresion");
    zona.innerHTML = "";
    for (var p = 1; p <= total; p++) {
      var img = new Image();
      img.alt = "Sticker " + p + " de " + total;
      img.src = renderizar(document.createElement("canvas"), d, p, total).toDataURL("image/png");
      img.style.width = t.anchoMm + "mm";
      img.style.height = t.altoMm + "mm";
      zona.appendChild(img);
    }
    $("g-estilo-pagina").textContent =
      "@page { size: " + t.anchoMm + "mm " + t.altoMm + "mm; margin: 0; }";
    window.print();
  }

  // ── Vista previa e inicialización ───────────────────────────────────────
  function actualizarVista() {
    renderizar($("g-canvas"), datosFormulario(), 1, numeroPaquetes());
    guardarPrefs({ tamano: valor("g-tamano") });
  }

  function iniciar() {
    var prefs = leerPrefs();
    if (prefs.tamano) { $("g-tamano").value = prefs.tamano; }
    $("g-form").addEventListener("input", actualizarVista);
    $("g-form").addEventListener("change", actualizarVista);
    $("g-btn-sistema").addEventListener("click", imprimirSistema);
    actualizarVista();
  }

  document.addEventListener("DOMContentLoaded", iniciar);
})();
