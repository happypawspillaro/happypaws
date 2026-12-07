import logging

from django.test import SimpleTestCase, override_settings


class DisallowedHostTests(SimpleTestCase):
    @override_settings(ALLOWED_HOSTS=["happypawspillaro.org"])
    def test_host_ajeno_responde_400_sin_ensuciar_el_log(self):
        # Los bots mandan el Host de otros sitios (#105): basta con el 400.
        logger = logging.getLogger("django.security.DisallowedHost")
        self.assertFalse(logger.propagate)
        self.assertTrue(all(isinstance(h, logging.NullHandler) for h in logger.handlers))
        self.assertEqual(self.client.get("/", HTTP_HOST="zetasolution.io").status_code, 400)
