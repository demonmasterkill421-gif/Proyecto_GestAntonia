from datetime import datetime
from zoneinfo import ZoneInfo

from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from catalogo.models import Servicio
from locales.models import Local
from usuarios.models import Usuario
from ventas.models import DetalleVenta, RegistroDeVenta


class ReporteResumenTests(TestCase):
    def setUp(self):
        self.local = Local.objects.create(nombre="Local de prueba", ubicacion="Calama")
        self.admin = Usuario.objects.create_user(
            username="admin-prueba", email="admin-prueba@example.org", password="PruebaSegura123!",
            rol=Usuario.Rol.ADMINISTRADOR,
        )
        self.recepcionista = Usuario.objects.create_user(
            username="recep-prueba", email="recep-prueba@example.org", password="PruebaSegura123!",
            rol=Usuario.Rol.RECEPCIONISTA, local=self.local,
        )
        self.trabajadora = Usuario.objects.create_user(
            username="trab-prueba", email="trab-prueba@example.org", password="PruebaSegura123!",
            rol=Usuario.Rol.TRABAJADOR, local=self.local, porcentaje_comision=10,
        )
        self.client = APIClient()
        self.url = "/api/reportes/resumen/"
        self.params = {"local_id": self.local.pk, "desde": "2026-10-01", "hasta": "2026-10-10"}

    def test_se_requiere_autenticacion(self):
        respuesta = self.client.get(self.url, self.params)
        self.assertEqual(respuesta.status_code, 401)

    def test_no_administradora_no_puede_leer_reportes(self):
        self.client.force_authenticate(user=self.recepcionista)
        respuesta = self.client.get(self.url, self.params)
        self.assertEqual(respuesta.status_code, 403)

    def test_reporte_vacio_con_trabajadora_activa(self):
        self.client.force_authenticate(user=self.admin)
        respuesta = self.client.get(self.url, self.params)
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.data["indicadores"]["ganancias"], 0)
        self.assertEqual(respuesta.data["indicadores"]["trabajadoresActivos"], 1)
        self.assertIsNone(respuesta.data["indicadores"]["asistencia"])

    def test_ventas_y_servicios_confirmados(self):
        servicio = Servicio.objects.create(
            nombre="Manicure de prueba", precio=15000,
            tipo=Servicio.Tipo.MANICURE, duracion=60,
        )
        venta = RegistroDeVenta.objects.create(
            local=self.local, recepcionista=self.recepcionista,
            estado=RegistroDeVenta.Estado.CONFIRMADA,
            monto_total=30000,
            fecha=datetime(2026, 10, 5, 13, tzinfo=ZoneInfo("America/Santiago")),
        )
        # La trabajadora va en la línea del servicio (ya no en la venta)
        DetalleVenta.objects.create(venta=venta, item=servicio, cantidad=2, precio_unitario=15000,
                                    trabajador=self.trabajadora)
        self.client.force_authenticate(user=self.admin)
        respuesta = self.client.get(self.url, self.params)
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.data["indicadores"]["ganancias"], 30000)
        self.assertEqual(respuesta.data["indicadores"]["servicios"], 2)
        self.assertEqual(respuesta.data["trabajadores"][0]["comision"], 3000)
        self.assertEqual(respuesta.data["serviciosPorTipo"][0]["porcentaje"], 100.0)

    def test_fecha_invalida(self):
        self.client.force_authenticate(user=self.admin)
        respuesta = self.client.get(self.url, {**self.params, "desde": "texto"})
        self.assertEqual(respuesta.status_code, 400)


# =====================================================================
# Ítem 2 – Pruebas de las correcciones del módulo Dashboard y Reportes
# =====================================================================
from unittest import mock

from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext

from catalogo.models import Producto

from rest_framework.throttling import ScopedRateThrottle


def setUpModule():
    cache.clear()  # el límite de descargas guarda sus contadores en la caché del proyecto


class CorreccionesDashboardTests(TestCase):
    """H02 (refactorización), manejo de errores y límite de descargas."""

    def setUp(self):
        ReporteResumenTests.setUp(self)   # mismos datos base (local, usuarias y parámetros)
        cache.clear()
        self.client.force_authenticate(user=self.admin)
        self.servicio = Servicio.objects.create(nombre="Manicure de prueba", precio=15000,
                                                tipo=Servicio.Tipo.MANICURE, duracion=60)

    def _venta(self, dia=5):
        venta = RegistroDeVenta.objects.create(
            local=self.local, recepcionista=self.recepcionista, estado=RegistroDeVenta.Estado.CONFIRMADA,
            monto_total=15000, fecha=datetime(2026, 10, dia, 13, tzinfo=ZoneInfo("America/Santiago")))
        DetalleVenta.objects.create(venta=venta, item=self.servicio, cantidad=1, precio_unitario=15000,
                                    trabajador=self.trabajadora)
        return venta

    # ---- H02: refactorización de construir_reporte() ----
    def test_h02_consultas_no_crecen_con_las_ventas(self):
        self._venta()
        with CaptureQueriesContext(connection) as pocas:
            self.client.get(self.url, self.params)
        for i in range(20):
            self._venta(dia=1 + i % 10)
        with CaptureQueriesContext(connection) as muchas:
            respuesta = self.client.get(self.url, self.params)
        self.assertEqual(respuesta.data["indicadores"]["ventas"], 21)
        self.assertEqual(len(muchas), len(pocas))

    def test_h02_lineas_mixtas_mantienen_las_cifras(self):
        otro = Servicio.objects.create(nombre="Otro", precio=0, tipo=Servicio.Tipo.OTRO, duracion=30)
        esmalte = Producto.objects.create(nombre="Esmalte", precio=3000, tipo="VENTA")
        algodon = Producto.objects.create(nombre="Algodón", precio=0, tipo="INSUMO")
        venta = self._venta()
        RegistroDeVenta.objects.filter(pk=venta.pk).update(monto_total=23000)
        DetalleVenta.objects.create(venta=venta, item=esmalte, cantidad=1, precio_unitario=3000)
        DetalleVenta.objects.create(venta=venta, item=algodon, cantidad=2, precio_unitario=0)
        DetalleVenta.objects.create(venta=venta, item=otro, cantidad=1, precio_unitario=5000,
                                    nombre_manual="Limpieza facial", trabajador=self.trabajadora)
        datos = self.client.get(self.url, self.params).data
        self.assertEqual({s["nombre"] for s in datos["servicios"]}, {"Manicure de prueba", "Limpieza facial"})
        self.assertEqual(datos["productos"][0]["nombre"], "Esmalte")
        self.assertEqual(datos["insumos"], [{"nombre": "Algodón", "cantidad": 2}])
        self.assertEqual(datos["trabajadores"][0]["comision"], 2000)   # 10 % de 15.000 + 5.000

    # ---- Gestión de errores ----
    def test_error_inesperado_responde_json_sin_detalles_internos(self):
        with mock.patch("reportes.views.construir_reporte", side_effect=RuntimeError("tabla rota")), \
                self.assertLogs("reportes.views", level="ERROR"):
            respuesta = self.client.get(self.url, self.params)
        self.assertEqual(respuesta.status_code, 500)
        self.assertEqual(respuesta.data["detail"], "No se pudo generar el reporte. Intenta nuevamente en unos minutos.")
        self.assertNotIn("tabla rota", str(respuesta.data))

    # ---- Fortalecimiento: límite de descargas ----
    def test_limite_de_descargas_responde_429(self):
        self._venta()
        with mock.patch.dict(ScopedRateThrottle.THROTTLE_RATES, {"descargas_reportes": "2/min"}):
            codigos = [self.client.get("/api/reportes/pdf/", self.params).status_code for _ in range(3)]
        self.assertEqual(codigos, [200, 200, 429])
