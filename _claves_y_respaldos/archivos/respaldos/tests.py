"""Pruebas de los respaldos. Las que ejecutan pg_dump/pg_restore se saltan con SQLite (CI de GitHub)."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from django.core.management import call_command
from django.db import connection
from django.test import TestCase, TransactionTestCase, override_settings
from rest_framework.test import APIClient

from locales.models import Local
from usuarios.models import Usuario

from . import servicio

CLAVE = "Kx7m-Pq2r-Wt9z-Hb3n"


def _usuario(correo, rol):
    return Usuario.objects.create_user(username=correo, email=correo, password=CLAVE, rol=rol, first_name="Ana")


class _ConCarpeta:
    def setUp(self):
        super().setUp()
        self.dir = tempfile.mkdtemp(prefix="respaldos_")
        self.ajuste = override_settings(RESPALDOS_DIR=self.dir)
        self.ajuste.enable()
        from django.core.cache import cache
        cache.clear()  # throttles y bloqueos de otras pruebas

    def tearDown(self):
        self.ajuste.disable()
        shutil.rmtree(self.dir, ignore_errors=True)
        super().tearDown()


class PermisosYValidacionTests(_ConCarpeta, TestCase):
    """No necesitan PostgreSQL."""

    def setUp(self):
        super().setUp()
        self.admin = _usuario("admin@r.test", Usuario.Rol.ADMINISTRADOR)
        self.recep = _usuario("recep@r.test", Usuario.Rol.RECEPCIONISTA)
        self.api = APIClient()

    def test_sin_sesion_401(self):
        self.assertEqual(self.api.get("/api/respaldos/").status_code, 401)

    def test_recepcionista_no_entra(self):
        self.api.force_authenticate(self.recep)
        self.assertEqual(self.api.get("/api/respaldos/").status_code, 403)
        self.assertEqual(self.api.post("/api/respaldos/").status_code, 403)
        self.assertEqual(self.api.post("/api/respaldos/restaurar/", {"clave": CLAVE, "confirmacion": "RESTAURAR"}).status_code, 403)

    def test_admin_ve_la_lista(self):
        self.api.force_authenticate(self.admin)
        r = self.api.get("/api/respaldos/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["respaldos"], [])
        self.assertFalse(r.data["automatico_al_dia"])

    def test_restaurar_pide_palabra_y_clave(self):
        self.api.force_authenticate(self.admin)
        r = self.api.post("/api/respaldos/restaurar/", {"clave": CLAVE, "confirmacion": "si"})
        self.assertEqual(r.status_code, 400)
        r = self.api.post("/api/respaldos/restaurar/", {"clave": "otra-clave-mala", "confirmacion": "RESTAURAR"})
        self.assertEqual(r.status_code, 403)
        self.assertIn("clave", r.data)

    def test_restaurar_bloquea_tras_5_claves_malas(self):
        self.api.force_authenticate(self.admin)
        for _ in range(5):
            self.api.post("/api/respaldos/restaurar/", {"clave": "mala-mala-mala", "confirmacion": "RESTAURAR"})
        r = self.api.post("/api/respaldos/restaurar/", {"clave": CLAVE, "confirmacion": "RESTAURAR"})
        self.assertEqual(r.status_code, 403)
        self.assertIn("intentos", str(r.data))

    def test_descarga_no_permite_rutas_raras(self):
        self.api.force_authenticate(self.admin)
        for nombre in ["..%2F..%2Fetc%2Fpasswd", "registro.txt", "gestantonia_20260101_000000_manual.dump"]:
            self.assertEqual(self.api.get(f"/api/respaldos/{nombre}/descargar/").status_code, 404, nombre)
        self.assertIsNone(servicio.buscar("../settings.py"))

    def test_lista_solo_archivos_validos_y_conserva_limite(self):
        d = Path(self.dir)
        for i in range(16):
            (d / f"gestantonia_202612{i + 1:02d}_030000_automatico.dump").write_bytes(b"x")
        (d / "otro.dump").write_bytes(b"x")
        servicio._limpiar("automatico")
        lista = servicio.listar()
        self.assertEqual(len(lista), servicio.CONSERVAR["automatico"])
        self.assertEqual(lista[0]["nombre"], "gestantonia_20261216_030000_automatico.dump")  # el más nuevo primero
        self.assertTrue((d / "otro.dump").exists())  # lo que no es un respaldo no se toca

    def test_dos_operaciones_a_la_vez(self):
        with servicio._Candado():
            with self.assertRaises(servicio.ErrorRespaldo):
                with servicio._Candado():
                    pass


@unittest.skipUnless(connection.vendor == "postgresql" and servicio.binario("pg_dump"), "requiere PostgreSQL")
class RespaldoRealTests(_ConCarpeta, TransactionTestCase):
    """Copia y restauración reales con pg_dump / pg_restore sobre la base de pruebas."""

    def setUp(self):
        super().setUp()
        self.admin = _usuario("admin@r.test", Usuario.Rol.ADMINISTRADOR)
        self.api = APIClient()
        self.api.force_authenticate(self.admin)

    def test_crear_desde_el_panel(self):
        r = self.api.post("/api/respaldos/")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["origen"], "manual")
        self.assertEqual(r.data["creado_por"], "Ana")
        meta = json.loads((Path(self.dir) / f"{r.data['nombre']}.json").read_text(encoding="utf-8"))
        self.assertEqual(len(meta["sha256"]), 64)
        lista = self.api.get("/api/respaldos/").data["respaldos"]
        self.assertEqual([x["nombre"] for x in lista], [r.data["nombre"]])
        descarga = self.api.get(f"/api/respaldos/{r.data['nombre']}/descargar/")
        self.assertEqual(descarga.status_code, 200)
        self.assertEqual(b"".join(descarga.streaming_content)[:5], b"PGDMP")  # formato de pg_dump

    def test_comando_automatico_deja_el_estado_al_dia(self):
        call_command("respaldar", stdout=open("/dev/null", "w"))
        estado = self.api.get("/api/respaldos/").data
        self.assertTrue(estado["automatico_al_dia"])
        self.assertEqual(estado["respaldos"][0]["origen"], "automatico")

    def test_restaurar_la_ultima_copia(self):
        Local.objects.create(nombre="Local antes del respaldo")
        self.assertEqual(self.api.post("/api/respaldos/").status_code, 201)
        Local.objects.create(nombre="Local creado después")
        Local.objects.filter(nombre="Local antes del respaldo").update(nombre="Renombrado después")

        r = self.api.post("/api/respaldos/restaurar/", {"clave": CLAVE, "confirmacion": "RESTAURAR"})
        self.assertEqual(r.status_code, 200, r.data)
        nombres = set(Local.objects.values_list("nombre", flat=True))
        self.assertEqual(nombres, {"Local antes del respaldo"})
        self.assertEqual(r.data["copia_previa"]["origen"], "seguridad")

        # Deshacer: restaurar la copia «antes de restaurar» devuelve los cambios.
        r = self.api.post("/api/respaldos/restaurar/", {"clave": CLAVE, "confirmacion": "RESTAURAR",
                                                         "nombre": r.data["copia_previa"]["nombre"]})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(set(Local.objects.values_list("nombre", flat=True)),
                         {"Local creado después", "Renombrado después"})

    def test_no_restaura_un_archivo_alterado(self):
        nombre = self.api.post("/api/respaldos/").data["nombre"]
        with open(Path(self.dir) / nombre, "ab") as f:
            f.write(b"basura")
        r = self.api.post("/api/respaldos/restaurar/", {"clave": CLAVE, "confirmacion": "RESTAURAR"})
        self.assertEqual(r.status_code, 503)
        self.assertIn("dañado", r.data["detail"])

    def test_no_restaura_copia_de_otra_version(self):
        nombre = self.api.post("/api/respaldos/").data["nombre"]
        meta_ruta = Path(self.dir) / f"{nombre}.json"
        meta = json.loads(meta_ruta.read_text(encoding="utf-8"))
        meta["migraciones"] = "0000000000000000"
        meta_ruta.write_text(json.dumps(meta), encoding="utf-8")
        r = self.api.post("/api/respaldos/restaurar/", {"clave": CLAVE, "confirmacion": "RESTAURAR"})
        self.assertEqual(r.status_code, 503)
        self.assertIn("otra versión", r.data["detail"])
