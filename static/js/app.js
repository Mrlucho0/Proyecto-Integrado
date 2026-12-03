// Sin scripts en línea: la política CSP solo permite este archivo.
document.addEventListener("DOMContentLoaded", function () {
  // Formulario de calificación: suma de factores en vivo (la validación definitiva es en el servidor).
  const form = document.getElementById("form-calificacion");
  if (form) {
    const cols = form.querySelectorAll("input[name^='col_']");
    const aviso = document.getElementById("aviso-suma");
    const etiqueta = document.getElementById("etiqueta-valores");
    const dividendo = form.querySelector("input[name='dividendo']");
    const metodo = () => (form.querySelector("input[name='metodo']:checked") || {}).value;
    const actualizar = function () {
      let suma = 0;
      cols.forEach(c => { const v = parseFloat((c.value || "0").replace(",", ".")); if (!isNaN(v)) suma += v; });
      let factor = suma;
      if (metodo() === "MONTO") {
        const d = parseFloat((dividendo.value || "0").replace(",", "."));
        factor = d > 0 ? suma / d : NaN;
        etiqueta.textContent = "Montos por columna (el sistema calcula los factores con 8 decimales)";
      } else {
        etiqueta.textContent = "Factores por columna (entre 0 y 1, máximo 8 decimales)";
      }
      if (isNaN(factor)) { aviso.className = "alert suma-error"; aviso.textContent = "Ingresa un dividendo mayor a 0 para calcular por monto."; return; }
      const ok = Math.round(factor * 1e8) / 1e8 <= 1;
      aviso.className = "alert " + (ok ? "suma-ok" : "suma-error");
      aviso.textContent = "Suma de factores: " + factor.toFixed(8).replace(".", ",") + (ok ? " — válida." : " — no puede ser mayor a 1.");
    };
    form.addEventListener("input", actualizar);
    actualizar();
  }
  // Confirmaciones sin window.confirm: los botones con data-confirmar se habilitan al marcar la casilla.
  document.querySelectorAll("[data-habilita]").forEach(function (chk) {
    const btn = document.getElementById(chk.dataset.habilita);
    chk.addEventListener("change", () => { btn.disabled = !chk.checked; });
  });
});
