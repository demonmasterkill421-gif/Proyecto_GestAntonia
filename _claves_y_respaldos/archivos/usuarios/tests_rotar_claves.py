"""Pruebas del cambio masivo de contraseñas (python manage.py rotar_claves)."""
import io
import os
import tempfile
from pathlib import Path

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.management import CommandError, call_command
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from usuarios.claves import generar_clave
from usuarios.models import Usuario

VIEJA = "Vieja-Clave-2026x"


class RotarClavesTests(TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.salida = Path(self.dir) / "claves.txt"
        self.admin = Usuario.objects.create_user(username="a@x.test", email="a@x.test", password=VIEJA,
                                                 rol=Usuario.Rol.ADMINISTRADOR, first_name="Ana")
        self.recep = Usuario.objects.create_user(username="r@x.test", email="r@x.test", password=VIEJA,
                                                 rol=Usuario.Rol.RECEPCIONISTA, first_name="Rita")
        self.inactiva = Usuario.objects.create_user(username="i@x.test", email="i@x.test", password=VIEJA,
                                                    rol=Usuario.Rol.TRABAJADOR, is_active=False)

    def _correr(self, *extra):
        salida = io.StringIO()
        call_command("rotar_claves", "--salida", str(self.salida), *extra, stdout=salida)
        return salida.getvalue()

    def _claves(self):
        lineas = self.salida.read_text(encoding="utf-8").splitlines()
        inicio = lineas.index("correo;nombre;rol;activa;contraseña nueva") + 1
        return {l.split(";")[0]: l.split(";")[-1] for l in lineas[inicio:] if l}

    def test_sin_confirmar_no_cambia_nada(self):
        texto = self._correr()
        self.assertIn("Se cambiarían 3", texto)
        self.assertFalse(self.salida.exists())
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.check_password(VIEJA))

    def test_cambia_todas_y_las_nuevas_cumplen_las_reglas(self):
        texto = self._correr("--confirmar")
        claves = self._claves()
        self.assertEqual(set(claves), {"a@x.test", "r@x.test", "i@x.test"})
        self.assertEqual(len(set(claves.values())), 3)  # todas distintas
        for u in Usuario.objects.all():
            self.assertFalse(u.check_password(VIEJA))
            self.assertTrue(u.check_password(claves[u.email]))
            validate_password(claves[u.email], user=u)  # no lanza: cumple las reglas nuevas
        for clave in claves.values():
            self.assertNotIn(clave, texto)  # las claves no salen en pantalla
        if os.name != "nt":
            self.assertEqual(self.salida.stat().st_mode & 0o777, 0o600)

    def test_cierra_las_sesiones_abiertas(self):
        refresh = str(RefreshToken.for_user(self.recep))
        self._correr("--confirmar")
        r = APIClient().post("/api/token/refresh/", {"refresh": refresh}, format="json")
        self.assertEqual(r.status_code, 401)

    def test_login_con_la_clave_nueva(self):
        self._correr("--confirmar")
        r = APIClient().post("/api/login/", {"email": "r@x.test", "password": self._claves()["r@x.test"]},
                             format="json")
        self.assertEqual(r.status_code, 200, r.content)

    def test_excepto_y_solo_activos(self):
        self._correr("--confirmar", "--excepto", "A@x.test", "--solo-activos")
        self.assertEqual(set(self._claves()), {"r@x.test"})
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.check_password(VIEJA))

    def test_no_sobrescribe_ni_escribe_dentro_del_proyecto(self):
        self.salida.write_text("anterior")
        with self.assertRaises(CommandError):
            self._correr("--confirmar")
        self.assertEqual(self.salida.read_text(), "anterior")
        with self.assertRaises(CommandError):
            call_command("rotar_claves", "--salida", str(Path(settings.BASE_DIR) / "claves.txt"), "--confirmar")

    def test_generador(self):
        claves = {generar_clave(self.admin) for _ in range(200)}
        self.assertEqual(len(claves), 200)
        for c in claves:
            self.assertRegex(c, r"^[A-Za-z2-9]{4}(-[A-Za-z2-9]{4}){3}$")
            self.assertFalse(set(c) & set("0O1lI"))
