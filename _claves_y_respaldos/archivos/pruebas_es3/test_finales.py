"""PRUEBAS FINALES (ES3, antes de la entrega): folios con ventas simultáneas, fechas límite y zona horaria,
y validación del módulo de Precios (precio base y precio por local)."""
import threading
import unittest
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from django.db import connection
from django.test import TransactionTestCase
from rest_framework.test import APIClient

from catalogo.models import PrecioLocal, Producto, Servicio
from locales.models import Local
from usuarios.models import Usuario
from ventas.models import DetalleVenta, RegistroDeVenta
from ventas.services import registrar_venta

from .base import BaseES3

CL = ZoneInfo("America/Santiago")


# SQLite (CI de GitHub) no admite escrituras simultáneas («database is locked»): la prueba es de PostgreSQL.
@unittest.skipUnless(connection.vendor == "postgresql", "requiere PostgreSQL")
class F01FoliosSimultaneos(TransactionTestCase):
    """Usa transacciones reales (no se revierten) para que varios hilos confirmen ventas a la vez."""

    def test_f01_folios_unicos_y_correlativos_con_ventas_simultaneas(self):
        """F-01 Concurrencia: 4 recepcionistas confirman 40 ventas a la vez en el mismo local; folios 1..40 sin repetir ni saltar"""
        local = Local.objects.create(nombre="Local Centro Espinosa", ubicacion="Calama")
        otro = Local.objects.create(nombre="Local Mall", ubicacion="Calama")
        recepcionistas = [Usuario.objects.create_user(username=f"r{i}@es3.test", email=f"r{i}@es3.test", password="x",
                                                      rol=Usuario.Rol.RECEPCIONISTA, local=local) for i in range(4)]
        servicio = Servicio.objects.create(nombre="Manicura", tipo=Servicio.Tipo.MANICURE, precio=20000)
        errores, barrera = [], threading.Barrier(4)

        def trabajar(recep):
            barrera.wait()
            for _ in range(10):
                try:
                    registrar_venta(local, recep, "EFECTIVO", 0, "", [{"item": servicio, "cantidad": 1}])
                except Exception as e:  # noqa: BLE001 - se cuentan en la aserción
                    errores.append(type(e).__name__)
            connection.close()

        hilos = [threading.Thread(target=trabajar, args=(r,)) for r in recepcionistas]
        [h.start() for h in hilos]
        [h.join() for h in hilos]
        self.assertEqual(errores, [], f"{len(errores)} de 40 ventas fallaron: {sorted(set(errores))}")
        folios = sorted(RegistroDeVenta.objects.filter(local=local).values_list("folio", flat=True))
        self.assertEqual(folios, list(range(1, 41)))
        registrar_venta(otro, recepcionistas[0], "EFECTIVO", 0, "", [{"item": servicio, "cantidad": 1}])
        self.assertEqual(RegistroDeVenta.objects.get(local=otro).folio, 1)  # cada local lleva su numeración


class F02FechasYZonaHoraria(BaseES3):
    def _venta_en(self, momento, monto):
        v = RegistroDeVenta.objects.create(local=self.mall, recepcionista=self.recep, estado="CONFIRMADA",
                                           monto_base=monto, monto_total=monto, fecha=momento)
        DetalleVenta.objects.create(venta=v, item=self.manicura, cantidad=1, precio_unitario=monto)

    def _ganancias(self, desde, hasta):
        r = self.como(self.admin).get("/api/reportes/resumen/", {"local_id": self.mall.pk, "desde": desde, "hasta": hasta})
        return r.data

    def test_f02_medianoche_inicio_y_fin_de_periodo(self):
        """F-02 Fechas límite: 23:59:59 y 00:00:00 de Chile caen en el día correcto; el período incluye su primer y último día"""
        self._venta_en(datetime(2026, 11, 30, 23, 59, 59, tzinfo=CL), 1000)
        self._venta_en(datetime(2026, 12, 1, 0, 0, 0, tzinfo=CL), 2000)
        self._venta_en(datetime(2026, 11, 1, 0, 0, 0, tzinfo=CL), 4000)
        nov = self._ganancias("2026-11-01", "2026-11-30")
        dic1 = self._ganancias("2026-12-01", "2026-12-01")
        self.assertEqual(nov["indicadores"]["ganancias"], 5000)
        self.assertEqual(dic1["indicadores"]["ganancias"], 2000)
        self.assertEqual(len(nov["gananciasDiarias"]), 30)
        # La venta de las 23:59 de Chile es 02:59 UTC del día siguiente: aun así debe contar el 30 de noviembre
        dia30 = next(d for d in nov["gananciasDiarias"] if d["fecha"].endswith("11-30"))
        self.assertEqual(dia30["ganancias"], 1000)

    def test_f02b_cambio_de_horario_de_chile(self):
        """F-02b Cambio de horario: ventas antes y después del adelanto de septiembre y del atraso de abril quedan en su día"""
        self._venta_en(datetime(2026, 9, 5, 23, 30, tzinfo=CL), 100)   # sábado, antes del cambio
        self._venta_en(datetime(2026, 9, 6, 1, 30, tzinfo=CL), 200)    # domingo, después del cambio
        self._venta_en(datetime(2026, 4, 4, 23, 30, tzinfo=CL), 300)   # noche del atraso de abril
        self._venta_en(datetime(2026, 4, 5, 0, 30, tzinfo=CL), 400)
        self.assertEqual(self._ganancias("2026-09-05", "2026-09-05")["indicadores"]["ganancias"], 100)
        self.assertEqual(self._ganancias("2026-09-06", "2026-09-06")["indicadores"]["ganancias"], 200)
        self.assertEqual(self._ganancias("2026-04-04", "2026-04-04")["indicadores"]["ganancias"], 300)
        self.assertEqual(self._ganancias("2026-04-05", "2026-04-05")["indicadores"]["ganancias"], 400)
        r = self._ganancias("2026-08-20", "2026-09-20")  # período que cruza el cambio: 32 días exactos
        self.assertEqual(len(r["gananciasDiarias"]), 32)


class F03Precios(BaseES3):
    def setUp(self):
        super().setUp()
        self.vargas = Local.objects.create(nombre="Local Centro Vargas", ubicacion="Calama")
        self.url = f"/api/catalogo/precios/{self.manicura.pk}/"

    def _patch(self, datos, usuario=None):
        return self.como(usuario or self.admin).patch(self.url, datos, format="json")

    def test_f03_entradas_invalidas_se_rechazan_sin_cambiar_nada(self):
        """F-03 Validación: negativos, decimales, texto, sobre el máximo, base vacía, local inexistente o mal escrito => 400 y nada cambia"""
        m = str(self.mall.pk)
        casos = [{"precio_base": -1}, {"precio_base": 1.5}, {"precio_base": "abc"}, {"precio_base": 10_000_001},
                 {"precio_base": None}, {"precio_base": ""}, {"precios": {m: -100}}, {"precios": {m: 2.5}},
                 {"precios": {m: "mil"}}, {"precios": {m: 10_000_001}}, {"precios": {"9999": 5000}},
                 {"precios": {"abc": 5000}}, {"precios": {"1 OR 1=1": 5000}}, {"precios": [5000]},
                 {"precio_base": 25000, "precios": {"9999": 5000}}]
        for datos in casos:
            self.assertEqual(self._patch(datos).status_code, 400, datos)
        self.manicura.refresh_from_db()
        self.assertEqual(self.manicura.precio, 20000)  # ni siquiera el caso mixto cambió el base
        self.assertFalse(PrecioLocal.objects.exists())

    def test_f03b_permisos_y_items_que_no_tienen_precio_editable(self):
        """F-03b Permisos: recepcionista y especialista 403, sin sesión 401; ítem inexistente, insumo y «Otro» => 404"""
        self.assertEqual(self._patch({"precio_base": 1}, self.recep).status_code, 403)
        self.assertEqual(self._patch({"precio_base": 1}, self.camila).status_code, 403)
        self.assertEqual(APIClient().patch(self.url, {"precio_base": 1}, format="json").status_code, 401)
        insumo = Producto.objects.create(nombre="Algodón", tipo=Producto.Tipo.INSUMO, precio=500)
        api = self.como(self.admin)
        for item_id in (999999, insumo.pk, self.otro.pk):
            self.assertEqual(api.patch(f"/api/catalogo/precios/{item_id}/", {"precio_base": 1}, format="json").status_code, 404)
        self.manicura.refresh_from_db()
        self.assertEqual(self.manicura.precio, 20000)

    def test_f03c_base_y_precio_por_local(self):
        """F-03c Base vs local: el Mall con precio propio no cambia al subir el base; los demás siguen el base; null o igual al base quita el precio propio"""
        m, c, v = str(self.mall.pk), str(self.centro.pk), str(self.vargas.pk)
        r = self._patch({"precios": {m: 26000}})
        self.assertEqual(r.data["precios"], {m: 26000, c: None, v: None})
        r = self._patch({"precio_base": 22000})
        self.assertEqual((r.data["precio_base"], r.data["precios"][m]), (22000, 26000))
        self.manicura.refresh_from_db()
        self.assertEqual((self.manicura.precio_en(self.centro), self.manicura.precio_en(self.mall)), (22000, 26000))
        r = self._patch({"precios": {v: 22000}})       # igual al base: no se guarda un precio propio
        self.assertIsNone(r.data["precios"][v])
        r = self._patch({"precios": {m: None}})        # vaciar: el Mall vuelve al base
        self.assertIsNone(r.data["precios"][m])
        self.assertFalse(PrecioLocal.objects.filter(item=self.manicura).exists())
        self.assertEqual(self._patch({}).status_code, 200)  # sin cambios: no rompe nada

    def test_f03d_los_cambios_solo_afectan_ventas_nuevas(self):
        """F-03d Historial: una venta ya registrada conserva su precio; la venta nueva cobra el precio nuevo de su local"""
        antes = self.vender([{"item": self.manicura, "cantidad": 1, "trabajador": self.camila}])
        self._patch({"precio_base": 21000, "precios": {str(self.mall.pk): 27000}})
        self.manicura.refresh_from_db()  # como en la app, la venta nueva lee el ítem desde la base
        nueva = self.vender([{"item": self.manicura, "cantidad": 1, "trabajador": self.camila}])
        centro = self.vender([{"item": self.manicura, "cantidad": 1}], local=self.centro, recep=self.recep_centro)
        antes.refresh_from_db()
        self.assertEqual((antes.monto_total, nueva.monto_total, centro.monto_total), (20000, 27000, 21000))
        lista = {s["nombre"]: s for s in self.como(self.recep).get("/api/ventas/servicios/").data}
        self.assertEqual((lista["Manicura"]["precio"], lista["Manicura"]["precio_base"]), (27000, 21000))

    def test_f03e_precio_cero(self):
        """F-03e Precio $0: la API lo acepta (venta gratis); se documenta para que la clienta decida si debe permitirse"""
        self.assertEqual(self._patch({"precio_base": 0}).status_code, 200)
        self.manicura.refresh_from_db()
        self.assertEqual(self.vender([{"item": self.manicura, "cantidad": 1, "trabajador": self.camila}]).monto_total, 0)
