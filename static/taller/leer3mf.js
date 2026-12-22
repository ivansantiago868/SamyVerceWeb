// Lee gramos y tiempo de un 3MF laminado (Bambu Studio u Orca) sin subirlo.
// Un 3MF es un ZIP: solo se leen el índice y Metadata/slice_info.config.
(function (global) {
  "use strict";
  const ARCHIVO_LAMINADO = "Metadata/slice_info.config";
  const FIRMA_FIN = 0x06054b50, FIRMA_INDICE = 0x02014b50, FIRMA_LOCAL = 0x04034b50;
  const TAM_FIN = 22, MAX_COMENTARIO = 65535, MAX_XML = 5 * 1024 * 1024;

  const vista = async (blob) => new DataView(await blob.arrayBuffer());

  async function buscarIndice(archivo) {
    const inicio = Math.max(0, archivo.size - TAM_FIN - MAX_COMENTARIO);
    const cola = await vista(archivo.slice(inicio));
    for (let i = cola.byteLength - TAM_FIN; i >= 0; i--) {
      if (cola.getUint32(i, true) === FIRMA_FIN) {
        return { tam: cola.getUint32(i + 12, true), pos: cola.getUint32(i + 16, true) };
      }
    }
    throw new Error("Ese archivo no es un 3MF.");
  }

  async function buscarEntrada(archivo, nombre) {
    const { tam, pos } = await buscarIndice(archivo);
    const indice = await vista(archivo.slice(pos, pos + tam));
    let i = 0;
    while (i + 46 <= indice.byteLength && indice.getUint32(i, true) === FIRMA_INDICE) {
      const largoNombre = indice.getUint16(i + 28, true);
      const bytes = new Uint8Array(indice.buffer, i + 46, largoNombre);
      if (new TextDecoder().decode(bytes) === nombre) {
        return { metodo: indice.getUint16(i + 10, true), comprimido: indice.getUint32(i + 20, true),
                 tam: indice.getUint32(i + 24, true), pos: indice.getUint32(i + 42, true) };
      }
      i += 46 + largoNombre + indice.getUint16(i + 30, true) + indice.getUint16(i + 32, true);
    }
    return null;
  }

  async function leerTexto(archivo, entrada) {
    if (entrada.tam > MAX_XML) throw new Error("No pude leer los datos de ese 3MF.");
    const local = await vista(archivo.slice(entrada.pos, entrada.pos + 30));
    if (local.getUint32(0, true) !== FIRMA_LOCAL) throw new Error("Ese 3MF está dañado.");
    const inicio = entrada.pos + 30 + local.getUint16(26, true) + local.getUint16(28, true);
    const datos = archivo.slice(inicio, inicio + entrada.comprimido);
    if (entrada.metodo === 0) return datos.text();
    if (entrada.metodo !== 8 || typeof DecompressionStream === "undefined") {
      throw new Error("Tu navegador no puede leer ese 3MF. Actualízalo o escribe los datos a mano.");
    }
    return new Response(datos.stream().pipeThrough(new DecompressionStream("deflate-raw"))).text();
  }

  // Cada <plate> es una cama: prediction son segundos y weight son gramos.
  function camasDe(xml) {
    const valor = (cama, clave) => {
      const m = cama.match(new RegExp(`<metadata\\s+key="${clave}"\\s+value="([^"]*)"`));
      return m ? Number(m[1]) : 0;
    };
    return (xml.match(/<plate>[\s\S]*?<\/plate>/g) || [])
      .map((cama) => ({ gramos: valor(cama, "weight"), segundos: valor(cama, "prediction") }))
      .filter((c) => c.gramos > 0 && c.segundos > 0);
  }

  async function leer3mf(archivo) {
    const entrada = await buscarEntrada(archivo, ARCHIVO_LAMINADO);
    const camas = entrada ? camasDe(await leerTexto(archivo, entrada)) : [];
    if (!camas.length) {
      throw new Error("Ese 3MF no está laminado. En Bambu Studio lamina la cama, exporta el archivo laminado y tráelo.");
    }
    return {
      camas: camas.length,
      gramos: Math.round(camas.reduce((s, c) => s + c.gramos, 0) * 100) / 100,
      minutos: Math.ceil(camas.reduce((s, c) => s + c.segundos, 0) / 60),
    };
  }

  global.leer3mf = leer3mf;
})(typeof window !== "undefined" ? window : globalThis);
