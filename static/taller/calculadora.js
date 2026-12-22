// Calculadora del taller: pide el precio al servidor mientras escribes.
(function () {
  "use strict";
  const ESPERA_MS = 250;
  const form = document.getElementById("calculadora");
  if (!form) return;
  const el = (id) => document.getElementById(id);
  const campo = (nombre) => form.elements[nombre];
  const pesos = (n) => "$" + Math.round(n).toLocaleString("es-CO");
  const AYUDA = el("calc-mensaje").textContent;
  let espera = null, peticion = null, nombreArchivo = "";

  function mostrarMensaje(texto, esError) {
    el("calc-precio").textContent = "$0";
    el("calc-detalle").hidden = true;
    el("calc-mensaje").hidden = false;
    el("calc-mensaje").textContent = texto;
    el("calc-mensaje").classList.toggle("error", Boolean(esError));
  }

  function mostrarPrecio(d) {
    el("calc-precio").textContent = pesos(d.precio);
    el("calc-mensaje").hidden = true;
    el("calc-detalle").hidden = false;
    el("calc-ganancia").textContent = pesos(d.ganancia);
    el("calc-total").hidden = d.piezas === 1;
    el("calc-total").textContent = `Las ${d.piezas} piezas: ${pesos(d.total)}`;
    const filas = [...d.desglose, { concepto: "Te cuesta", valor: d.costo }];
    el("calc-desglose").replaceChildren(...filas.flatMap((f) => {
      const dt = document.createElement("dt"), dd = document.createElement("dd");
      dt.textContent = f.concepto;
      dd.textContent = pesos(f.valor);
      return [dt, dd];
    }));
    const enlace = el("calc-pedido");
    if (enlace) {
      const datos = new URLSearchParams({ nuevo: "1", precio: d.precio, cantidad: d.piezas, descripcion: nombreArchivo });
      enlace.href = `${enlace.dataset.url}?${datos}`;
    }
  }

  async function calcular() {
    if (peticion) peticion.abort();
    if (!campo("gramos").value || !(campo("horas").value || campo("minutos").value)) {
      mostrarMensaje(AYUDA);
      return;
    }
    const actual = peticion = new AbortController();
    try {
      const r = await fetch(`${form.dataset.url}?${new URLSearchParams(new FormData(form))}`, { signal: actual.signal });
      if (r.redirected) throw new Error("Tu sesión venció. Recarga la página para entrar de nuevo.");
      const d = await r.json();
      if (actual !== peticion) return;
      if (r.ok) mostrarPrecio(d); else mostrarMensaje(d.error, true);
    } catch (e) {
      if (e.name === "AbortError") return;
      mostrarMensaje(e.message.startsWith("Tu sesión") ? e.message : "No pude calcular. Revisa tu conexión e intenta de nuevo.", true);
    }
  }

  function avisarOrigen(texto, esError) {
    el("calc-origen").hidden = !texto;
    el("calc-origen").textContent = texto;
    el("calc-origen").classList.toggle("error", Boolean(esError));
  }

  async function traerArchivo(archivo) {
    try {
      const d = await window.leer3mf(archivo);
      campo("gramos").value = d.gramos;
      campo("horas").value = Math.floor(d.minutos / 60);
      campo("minutos").value = d.minutos % 60;
      nombreArchivo = archivo.name.replace(/(\.gcode)?\.3mf$/i, "").replace(/_/g, " ");
      avisarOrigen(`${archivo.name}${d.camas > 1 ? ` · suma de ${d.camas} camas` : ""}. Revisa cuántas piezas salen.`);
      calcular();
    } catch (e) {
      avisarOrigen(e.message, true);
    }
  }

  form.addEventListener("submit", (e) => { e.preventDefault(); calcular(); });
  form.addEventListener("input", (e) => {
    if (e.target.type === "file") return;
    clearTimeout(espera);
    espera = setTimeout(calcular, ESPERA_MS);
  });
  form.addEventListener("reset", () => {
    nombreArchivo = "";
    avisarOrigen("");
    setTimeout(calcular, 0);
  });
  el("archivo-3mf").addEventListener("change", (e) => {
    const archivo = e.target.files[0];
    if (archivo) traerArchivo(archivo);
    e.target.value = "";  // permite volver a elegir el mismo archivo
  });
  calcular();
})();
