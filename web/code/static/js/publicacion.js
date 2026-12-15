// Copia el título y el texto de la publicación para redes (#39).
(() => {
	const texto = document.getElementById("texto-publicacion");
	const contador = document.getElementById("contador-publicacion");
	const aviso = document.getElementById("aviso-copiado");

	// Cuenta como Instagram: por caracteres, no por unidades UTF-16.
	if (texto && contador) {
		const contar = () => {
			contador.textContent = [...texto.value].length;
		};
		texto.addEventListener("input", contar);
		contar();
	}

	const avisar = (mensaje) => {
		if (aviso) aviso.textContent = mensaje;
	};

	for (const boton of document.querySelectorAll("[data-copiar]")) {
		const campo = document.getElementById(boton.dataset.copiar);
		if (!campo) continue;
		boton.addEventListener("click", async () => {
			campo.focus();
			try {
				await navigator.clipboard.writeText(campo.value);
				avisar(campo === texto ? "¡Texto copiado!" : "¡Título copiado!");
			} catch {
				campo.select();
				avisar("Selecciona el texto y cópialo con Ctrl+C.");
			}
		});
	}
})();
