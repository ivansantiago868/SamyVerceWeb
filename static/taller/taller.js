// Panel del taller: abrir y cerrar el panel lateral de "Nuevo pedido".
(function () {
  "use strict";
  const velo = document.querySelector(".velo");

  function abrir(panel) {
    panel.hidden = false;
    if (velo) velo.hidden = false;
    requestAnimationFrame(() => panel.classList.add("abierto"));
    const primero = panel.querySelector("input:not([type=hidden]), textarea, select");
    if (primero) primero.focus();
  }

  function cerrar() {
    document.querySelectorAll(".panel.abierto").forEach((panel) => {
      panel.classList.remove("abierto");
      setTimeout(() => { panel.hidden = true; }, 200);
    });
    if (velo) velo.hidden = true;
  }

  document.querySelectorAll("[data-abrir-panel]").forEach((boton) => {
    boton.addEventListener("click", () => {
      const panel = document.getElementById(boton.dataset.abrirPanel);
      if (panel) abrir(panel);
    });
  });
  document.querySelectorAll("[data-cerrar-panel]").forEach((el) => el.addEventListener("click", cerrar));
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") cerrar(); });

  // Si el formulario volvió con errores, el panel ya viene abierto: enfoca el primer error.
  const conError = document.querySelector(".panel.abierto .con-error input, .panel.abierto .con-error textarea");
  if (conError) conError.focus();
})();

// Botones que no se deshacen fácil: preguntan antes de enviar.
document.addEventListener("click", (e) => {
  const boton = e.target.closest("[data-confirmar]");
  if (boton && !window.confirm(boton.dataset.confirmar)) e.preventDefault();
});
