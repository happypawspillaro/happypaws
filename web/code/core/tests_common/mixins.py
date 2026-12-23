from constants import MAX_IMAGEN_BYTES, N_MAXIMO_OBJETOS_POR_PAGINA, MAX_IMAGEN_MiB
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse


class UbicacionCompletaTestMixin:
    """Mixin global para probar la propiedad ubicacion_completa en cualquier modelo."""

    def crear_instancia(self, canton, parroquia, barrio):
        """Método que las clases hijas deben implementar obligatoriamente."""
        raise NotImplementedError("Las clases hijas deben implementar crear_instancia")

    def test_formatear_ubicacion_completa(self):
        casos_ubicacion_esperada = [
            ("PI", "SM", "Yacupamba", "Píllaro / San Miguelito / Yacupamba"),
            ("PA", "LA", None, "Patate / Los Andes"),
            ("AM", "IZA", "Yacupamba", "Ambato / Izamba / Yacupamba"),
            ("PE", "GM", None, "Pelileo / García Moreno"),
        ]

        for canton, parroquia, barrio, texto_esperado in casos_ubicacion_esperada:
            with self.subTest(canton=canton, parroquia=parroquia, barrio=barrio):
                instancia = self.crear_instancia(canton=canton, parroquia=parroquia, barrio=barrio)
                self.assertEqual(instancia.ubicacion_completa, texto_esperado)


class PaginacionTestMixin:
    """Mixin genérico para probar la paginación y su combinación con filtros en vistas de listas."""

    N_MAX_PAGINAS = 3
    VIEWS = []  # Rellenado en las clases hijas
    model = None
    context_name = ""
    atributo_busqueda = "nombre"

    def test_paginacion_vistas(self):
        """Prueba que cada página muestre los elementos correctos y oculte los de la siguiente."""
        todos_los_elementos = list(
            self.model.objects.all().order_by("-fecha_avistamiento", "-creado")
            if hasattr(self.model, "fecha_avistamiento")
            else self.model.objects.all()
        )
        for view_name in self.VIEWS:
            with self.subTest(view_name=view_name):
                for n_pagina in range(1, self.N_MAX_PAGINAS + 1):
                    with self.subTest(n_pagina=n_pagina):
                        url = reverse(view_name) + f"?page={n_pagina}"
                        response = self.client.get(url)

                        self.assertEqual(response.status_code, 200)

                        inicio = (n_pagina - 1) * N_MAXIMO_OBJETOS_POR_PAGINA
                        fin = n_pagina * N_MAXIMO_OBJETOS_POR_PAGINA

                        elementos_pagina_actual = todos_los_elementos[inicio:fin]
                        self.assertEqual(list(response.context[self.context_name]), elementos_pagina_actual)

                        if n_pagina < self.N_MAX_PAGINAS:
                            siguiente_elemento = todos_los_elementos[fin]
                            self.assertNotContains(response, getattr(siguiente_elemento, self.atributo_busqueda))

    def test_primera_pagina_por_defecto(self):
        """Prueba que al acceder sin parámetro page se cargue la primera página con su respectivo límite."""
        for view_name in self.VIEWS:
            with self.subTest(view_name=view_name):
                response = self.client.get(reverse(view_name))
                self.assertEqual(response.status_code, 200)
                self.assertTrue(self.context_name in response.context)
                self.assertEqual(response.context[self.context_name].number, 1)
                self.assertEqual(len(response.context[self.context_name]), N_MAXIMO_OBJETOS_POR_PAGINA)

    def test_pagina_invalida_muestra_primera(self):
        """Si pasan letras o parámetros inválidos, debe caer por defecto en la página 1."""
        for view_name in self.VIEWS:
            with self.subTest(view_name=view_name):
                response = self.client.get(reverse(view_name) + "?page=abc")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.context[self.context_name].number, 1)

    def test_pagina_fuera_de_rango(self):
        """Si piden una página muy alta, maneja el límite sin romper la vista."""
        for view_name in self.VIEWS:
            with self.subTest(view_name=view_name):
                response = self.client.get(reverse(view_name) + "?page=999")
                self.assertEqual(response.status_code, 200)

    def assert_paginacion_con_filtro(
        self, view_name, param_query, kwargs_creacion_match, kwargs_creacion_no_match, prefijo_nombre
    ):
        """Método DRY reutilizable para validar la paginación aplicando un filtro específico."""
        self.model.objects.all().delete()

        # 1. Crear suficientes elementos que SÍ coinciden para abarcar al menos 2 páginas
        for i in range(N_MAXIMO_OBJETOS_POR_PAGINA * 2):
            params = {self.atributo_busqueda: f"{prefijo_nombre} Match {i+1}"}
            params.update(kwargs_creacion_match)
            self.crear_objeto(**params)

        # 2. Crear elementos que NO coinciden para asegurar que se excluyen del resultado filtrado
        for i in range(3):
            params = {self.atributo_busqueda: f"{prefijo_nombre} NoMatch {i+1}"}
            params.update(kwargs_creacion_no_match)
            self.crear_objeto(**params)

        # Verificar página 1 del filtro
        url_p1 = reverse(view_name) + f"?{param_query}&page=1"
        res_p1 = self.client.get(url_p1)
        self.assertEqual(res_p1.status_code, 200)
        self.assertEqual(len(res_p1.context[self.context_name]), N_MAXIMO_OBJETOS_POR_PAGINA)
        for i in range(3):
            self.assertNotContains(res_p1, f"{prefijo_nombre} NoMatch {i+1}")

        # Verificar página 2 del filtro
        url_p2 = reverse(view_name) + f"?{param_query}&page=2"
        res_p2 = self.client.get(url_p2)
        self.assertEqual(res_p2.status_code, 200)
        self.assertEqual(len(res_p2.context[self.context_name]), N_MAXIMO_OBJETOS_POR_PAGINA)
        for i in range(3):
            self.assertNotContains(res_p2, f"{prefijo_nombre} NoMatch {i+1}")


class BotonCompartirTestMixin:
    """Mixin para probar la presencia del botón de compartir en las vistas de detalle."""

    DETAIL_VIEW = ""  # Rellenado en las clases hijas
    model = None

    def test_boton_compartir_presente(self):
        """Prueba que el componente de compartir y la acción de copiar se rendericen."""
        instancia = self.model.objects.first()
        response = self.client.get(reverse(self.DETAIL_VIEW, kwargs={"pk": instancia.pk}))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "data-social-share")
        self.assertContains(response, "data-share-copy")
        self.assertContains(response, "data-share-status")


class TamanoMaximoImagenesMixin:
    """Comprueba el límite de tamaño en todos los formularios configurados."""

    FORM_CASES = ()

    def crear_imagen_simulada(self, tamano_bytes):
        """Crea un JPEG válido del tamaño solicitado, rellenándolo con segmentos APP."""
        from io import BytesIO

        from PIL import Image

        buffer = BytesIO()
        Image.new("RGB", (1, 1)).save(buffer, format="JPEG")
        jpeg = buffer.getvalue()
        bytes_por_agregar = tamano_bytes - len(jpeg)
        if bytes_por_agregar < 0:
            raise ValueError("El tamaño solicitado es menor al de un JPEG válido.")

        tamanos_segmentos = []
        if bytes_por_agregar:
            cantidad_segmentos = (bytes_por_agregar + 65536) // 65537
            tamanos_segmentos = [bytes_por_agregar // cantidad_segmentos] * cantidad_segmentos
            for indice in range(bytes_por_agregar % cantidad_segmentos):
                tamanos_segmentos[indice] += 1
        segmentos = [
            b"\xff\xe0" + (tamano_segmento - 2).to_bytes(2, "big") + (b"\x00" * (tamano_segmento - 4))
            for tamano_segmento in tamanos_segmentos
        ]

        imagen_bytes = jpeg[:2] + b"".join(segmentos) + jpeg[2:]
        if len(imagen_bytes) != tamano_bytes:
            raise AssertionError("El archivo simulado no tiene el tamaño solicitado.")
        return SimpleUploadedFile("imagen_simulada.jpg", imagen_bytes, content_type="image/jpeg")

    def test_subida_imagen_hasta_el_limite(self):
        for form_class, field_name, data in self.FORM_CASES:
            with self.subTest(form=form_class.__name__):
                form = form_class(
                    data=data,
                    files={field_name: self.crear_imagen_simulada(MAX_IMAGEN_BYTES)},
                )
                self.assertTrue(form.is_valid(), form.errors)

    def test_subida_imagen_superior_al_limite(self):
        mensaje = f"El tamaño de la imagen a subir no debe exceder de {MAX_IMAGEN_MiB} MiB."
        for form_class, field_name, data in self.FORM_CASES:
            with self.subTest(form=form_class.__name__):
                form = form_class(
                    data=data,
                    files={field_name: self.crear_imagen_simulada(MAX_IMAGEN_BYTES + 1)},
                )
                self.assertFalse(form.is_valid())
                self.assertIn(mensaje, form.errors[field_name])
