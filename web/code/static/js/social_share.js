(() => {
	"use strict";

	async function copyToClipboard(text) {
		if (navigator.clipboard && window.isSecureContext) {
			await navigator.clipboard.writeText(text);
			return;
		}

		const textarea = document.createElement("textarea");

		textarea.value = text;
		textarea.style.position = "fixed";
		textarea.style.opacity = "0";

		document.body.appendChild(textarea);
		textarea.select();

		const successful = document.execCommand("copy");

		textarea.remove();

		if (!successful) {
			throw new Error("Unable to copy URL.");
		}
	}

	document.addEventListener("click", async (event) => {
		const button = event.target.closest("[data-share-copy]");

		if (!button) {
			return;
		}

		const component = button.closest("[data-social-share]");

		if (!component) {
			return;
		}

		const url = component.dataset.shareUrl;
		const status = component.querySelector("[data-share-status]");

		if (!url) {
			if (status) {
				status.textContent = "No hay una URL disponible.";
			}
			return;
		}

		try {
			await copyToClipboard(url);

			if (status) {
				status.textContent = "¡Enlace copiado al portapapeles!";
			}
		} catch {
			if (status) {
				status.textContent = "No fue posible copiar el enlace.";
			}
		}
	});
})();
