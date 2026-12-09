"""Pruebas de acceso a la API de respaldos (no tocan la base: no ejecutan pg_dump).

El respaldo y la restauración reales se prueban a mano en el servidor; aquí solo se verifica
que únicamente la administradora pueda entrar a estos endpoints.
"""
import os
import tempfile

from rest_framework.test import APITestCase

from usuarios.models import Usuario

CLAVE = "Clave-larga-de-prueba-2026"


class PermisosRespaldosTest(APITestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Que la lista lea una carpeta temporal vacía y no la real del sistema.
        cls._carpeta = tempfile.mkdtemp(prefix="respaldos_test_")
        os.environ["RESPALDOS_DIR"] = cls._carpeta

    def test_anonimo_recibe_401(self):
        self.assertEqual(self.client.get("/api/respaldos/").status_code, 401)

    def test_recepcionista_recibe_403(self):
        recep = Usuario.objects.create_user(
            username="recep_resp", email="recep_resp@gestantonia.cl",
            password=CLAVE, rol=Usuario.Rol.RECEPCIONISTA,
        )
        self.client.force_authenticate(recep)
        self.assertEqual(self.client.get("/api/respaldos/").status_code, 403)

    def test_administradora_lista_ok(self):
        admin = Usuario.objects.create_user(
            username="admin_resp", email="admin_resp@gestantonia.cl",
            password=CLAVE, rol=Usuario.Rol.ADMINISTRADOR,
        )
        self.client.force_authenticate(admin)
        respuesta = self.client.get("/api/respaldos/")
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.data, {"respaldos": []})

    def test_restaurar_sin_confirmacion_recibe_400(self):
        admin = Usuario.objects.create_user(
            username="admin_resp2", email="admin_resp2@gestantonia.cl",
            password=CLAVE, rol=Usuario.Rol.ADMINISTRADOR,
        )
        self.client.force_authenticate(admin)
        respuesta = self.client.post("/api/respaldos/restaurar/", {}, format="json")
        self.assertEqual(respuesta.status_code, 400)
