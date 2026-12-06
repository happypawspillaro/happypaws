// Oculta las sugerencias de coincidencias que el staff descarta (#100).
// Se guardan solo en este navegador: no cambian nada del reporte.
(() => {
	const seccion = document.getElementById("coincidencias");
	if (!seccion) return;
	const CLAVE = "hpp_coincidencias_descartadas";
	const reporte = seccion.dataset.reporte;

	const leer = () => {
		try {
			return JSON.parse(localStorage.getItem(CLAVE)) || [];
		} catch {
			return [];
		}
	};
	const descartadas = new Set(leer());
	const par = (otro) => [reporte, otro].sort().join("-");

	const ocultar = (tarjeta) => {
		tarjeta.hidden = true;
		if (!seccion.querySelector("[data-coincidencia]:not([hidden])")) {
			seccion.hidden = true;
		}
	};

	for (const tarjeta of seccion.querySelectorAll("[data-coincidencia]")) {
		if (descartadas.has(par(tarjeta.dataset.coincidencia))) ocultar(tarjeta);
		const boton = tarjeta.querySelector("[data-descartar-coincidencia]");
		boton?.addEventListener("click", () => {
			descartadas.add(par(tarjeta.dataset.coincidencia));
			try {
				localStorage.setItem(CLAVE, JSON.stringify([...descartadas]));
			} catch {
				// Sin almacenamiento solo se oculta hasta recargar la página.
			}
			ocultar(tarjeta);
		});
	}
})();
