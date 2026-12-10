"""Pruebas de la verificación en dos pasos (MFA)."""
import pyotp
from django.core.cache import cache
from rest_framework.test import APITestCase

from mfa import servicio
from mfa.models import ConfiguracionMFA
from usuarios.models import Usuario

CLAVE = "Clave-larga-de-prueba-2026"


class MFATest(APITestCase):
    def setUp(self):
        cache.clear()  # limpia los contadores de límite de intentos entre pruebas
        self.admin = Usuario.objects.create_user(
            username="admin_mfa", email="admin_mfa@gestantonia.cl",
            password=CLAVE, rol=Usuario.Rol.ADMINISTRADOR,
        )
        self.recep = Usuario.objects.create_user(
            username="recep_mfa", email="recep_mfa@gestantonia.cl",
            password=CLAVE, rol=Usuario.Rol.RECEPCIONISTA,
        )

    # --- helpers ---
    def _enrolar(self, usuario):
        """Configura y activa el MFA; devuelve (secreto, codigos_respaldo)."""
        self.client.force_authenticate(usuario)
        secreto = self.client.post("/api/mfa/configurar/").data["secreto"]
        codigo = pyotp.TOTP(secreto).now()
        codigos = self.client.post("/api/mfa/activar/", {"codigo": codigo}, format="json").data["codigos_respaldo"]
        self.client.force_authenticate(None)
        return secreto, codigos

    # --- permisos ---
    def test_anonimo_no_puede_configurar(self):
        self.assertEqual(self.client.post("/api/mfa/configurar/").status_code, 401)

    def test_recepcionista_puede_activar_mfa(self):
        self.client.force_authenticate(self.recep)
        secreto = self.client.post("/api/mfa/configurar/").data["secreto"]
        r = self.client.post("/api/mfa/activar/", {"codigo": pyotp.TOTP(secreto).now()}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(servicio.mfa_activo(self.recep))

    def test_trabajador_no_puede_configurar(self):
        trab = Usuario.objects.create_user(
            username="trab_mfa", email="trab_mfa@gestantonia.cl",
            password=CLAVE, rol=Usuario.Rol.TRABAJADOR,
        )
        self.client.force_authenticate(trab)
        self.assertEqual(self.client.post("/api/mfa/configurar/").status_code, 403)

    # --- alta ---
    def test_configurar_entrega_secreto_y_uri(self):
        self.client.force_authenticate(self.admin)
        r = self.client.post("/api/mfa/configurar/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("secreto", r.data)
        self.assertIn("otpauth://", r.data["uri"])

    def test_activar_con_codigo_valido(self):
        self.client.force_authenticate(self.admin)
        secreto = self.client.post("/api/mfa/configurar/").data["secreto"]
        r = self.client.post("/api/mfa/activar/", {"codigo": pyotp.TOTP(secreto).now()}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.data["codigos_respaldo"]), servicio.CANTIDAD_CODIGOS_RESPALDO)
        self.assertTrue(ConfiguracionMFA.objects.get(usuario=self.admin).activado)

    def test_activar_con_codigo_invalido(self):
        self.client.force_authenticate(self.admin)
        self.client.post("/api/mfa/configurar/")
        r = self.client.post("/api/mfa/activar/", {"codigo": "000000"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertFalse(servicio.mfa_activo(self.admin))

    # --- login en dos pasos ---
    def test_login_sin_mfa_entrega_tokens(self):
        r = self.client.post("/api/login/", {"email": self.admin.email, "password": CLAVE}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertIn("access", r.data)

    def test_login_con_mfa_pide_codigo(self):
        self._enrolar(self.admin)
        r = self.client.post("/api/login/", {"email": self.admin.email, "password": CLAVE}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.data.get("mfa_requerido"))
        self.assertIn("mfa_token", r.data)
        self.assertNotIn("access", r.data)  # todavía no se entregan los tokens

    def test_verificar_con_codigo_valido_entrega_tokens(self):
        secreto, _ = self._enrolar(self.admin)
        login = self.client.post("/api/login/", {"email": self.admin.email, "password": CLAVE}, format="json")
        r = self.client.post("/api/mfa/verificar/", {
            "mfa_token": login.data["mfa_token"], "codigo": pyotp.TOTP(secreto).now(),
        }, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertIn("access", r.data)
        self.assertEqual(r.data["usuario"]["email"], self.admin.email)

    def test_verificar_con_codigo_incorrecto(self):
        self._enrolar(self.admin)
        login = self.client.post("/api/login/", {"email": self.admin.email, "password": CLAVE}, format="json")
        r = self.client.post("/api/mfa/verificar/", {
            "mfa_token": login.data["mfa_token"], "codigo": "000000",
        }, format="json")
        self.assertEqual(r.status_code, 401)

    def test_codigo_de_respaldo_es_de_un_solo_uso(self):
        _, codigos = self._enrolar(self.admin)
        login = self.client.post("/api/login/", {"email": self.admin.email, "password": CLAVE}, format="json")
        token = login.data["mfa_token"]
        ok = self.client.post("/api/mfa/verificar/", {"mfa_token": token, "codigo": codigos[0]}, format="json")
        self.assertEqual(ok.status_code, 200)
        # el mismo código de respaldo ya no sirve una segunda vez
        login2 = self.client.post("/api/login/", {"email": self.admin.email, "password": CLAVE}, format="json")
        reuso = self.client.post("/api/mfa/verificar/",
                                 {"mfa_token": login2.data["mfa_token"], "codigo": codigos[0]}, format="json")
        self.assertEqual(reuso.status_code, 401)

    def test_desactivar_requiere_codigo_valido(self):
        secreto, _ = self._enrolar(self.admin)
        self.client.force_authenticate(self.admin)
        malo = self.client.post("/api/mfa/desactivar/", {"codigo": "000000"}, format="json")
        self.assertEqual(malo.status_code, 400)
        bueno = self.client.post("/api/mfa/desactivar/", {"codigo": pyotp.TOTP(secreto).now()}, format="json")
        self.assertEqual(bueno.status_code, 200)
        self.assertFalse(servicio.mfa_activo(self.admin))
