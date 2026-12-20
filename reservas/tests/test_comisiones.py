"""Pantalla de Comisiones (P-07 · RF-15 · HU-06): permisos, cálculo y coincidencia con Reportes."""
from datetime import datetime
from decimal import Decimal
from io import BytesIO
from zoneinfo import ZoneInfo

from openpyxl import load_workbook
from rest_framework.test import APITestCase

from catalogo.models import Servicio
from locales.models import Local
from reservas.models import EspecialistaServicio
from usuarios.models import Usuario
from ventas.models import RegistroDeVenta

URL = "/api/reservas/comisiones/"
CHILE = ZoneInfo("America/Santiago")
PERIODO = {"desde": "2026-10-01", "hasta": "2026-10-31"}


class BaseComisiones(APITestCase):
    """Datos comunes: dos locales, dos servicios, una recepcionista y dos especialistas."""
    def setUp(self):
        self.mall = Local.objects.create(nombre="Local Mall", ubicacion="Mall")
        self.centro = Local.objects.create(nombre="Local Centro", ubicacion="Centro")
        self.manicura = Servicio.objects.create(nombre="Manicura", precio=10000, tipo=Servicio.Tipo.MANICURE, duracion=60)
        self.lifting = Servicio.objects.create(nombre="Lifting", precio=20000, tipo=Servicio.Tipo.LIFTING, duracion=60)
        self.admin = self.usuario("admin", Usuario.Rol.ADMINISTRADOR, None)
        self.recep = self.usuario("recep", Usuario.Rol.RECEPCIONISTA, self.mall)
        self.fernanda = self.usuario("fernanda", Usuario.Rol.TRABAJADOR, self.mall, first_name="Fernanda",
                                     porcentaje_comision=10)
        self.liz = self.usuario("liz", Usuario.Rol.TRABAJADOR, self.centro, first_name="Liz", porcentaje_comision=8)
        # Fernanda tiene 20 % en Manicura; en Lifting no tiene % propio y cae a su base (10 %)
        EspecialistaServicio.objects.create(especialista=self.fernanda, servicio=self.manicura, porcentaje_comision=20)

    def usuario(self, nombre, rol, local, **extra):
        return Usuario.objects.create_user(username=nombre, email=f"{nombre}@x.cl", password="ClaveSegura123!",
                                           rol=rol, local=local, **extra)

    def venta(self, local, lineas, dia=5, confirmar=True):
        """Venta con [(servicio, trabajadora)], confirmada con fecha del día indicado de octubre 2026."""
        v = RegistroDeVenta.objects.create(local=local, recepcionista=self.recep)
        for servicio, trabajadora in lineas:
            v.agregar_item(servicio, trabajador=trabajadora)
        if confirmar:
            v.confirmar_venta()
            RegistroDeVenta.objects.filter(pk=v.pk).update(fecha=datetime(2026, 10, dia, 12, tzinfo=CHILE))
            v.refresh_from_db()
        return v

    def pedir(self, **params):
        self.client.force_authenticate(self.admin)
        return self.client.get(URL, {**PERIODO, **params})

    def fila(self, datos, trabajadora):
        return next(e for e in datos["especialistas"] if e["id"] == trabajadora.pk)


class ComisionesTests(BaseComisiones):
    # ------------------------------------------------------------------ permisos
    def test_sin_token_401(self):
        self.assertEqual(self.client.get(URL).status_code, 401)

    def test_recepcionista_y_trabajadora_403(self):
        for u in (self.recep, self.fernanda):
            self.client.force_authenticate(u)
            self.assertEqual(self.client.get(URL).status_code, 403)
            self.assertEqual(self.client.get(URL + "excel/").status_code, 403)

    def test_admin_200_y_mes_actual_por_defecto(self):
        self.client.force_authenticate(self.admin)
        r = self.client.get(URL)
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.data["periodo"]["desde"].endswith("-01"))

    # ------------------------------------------------------------------ cálculo
    def test_usa_el_porcentaje_del_servicio_y_cae_a_la_base(self):
        self.venta(self.mall, [(self.manicura, self.fernanda), (self.lifting, self.fernanda)])
        f = self.fila(self.pedir().data, self.fernanda)
        self.assertEqual(f["ventas"], 30000)
        self.assertEqual(f["comision"], 2000 + 2000)           # 20 % de 10.000 + 10 % de 20.000
        self.assertEqual(f["lineasBase"], 1)
        por_servicio = {d["servicio"]: d for d in f["detalle"]}
        self.assertFalse(por_servicio["Manicura"]["comisionBase"])
        self.assertTrue(por_servicio["Lifting"]["comisionBase"])
        self.assertEqual(por_servicio["Lifting"]["porcentaje"], 10.0)

    def test_excluye_anuladas_y_borradores(self):
        self.venta(self.mall, [(self.manicura, self.fernanda)])
        self.venta(self.mall, [(self.lifting, self.fernanda)]).anular()
        self.venta(self.mall, [(self.lifting, self.fernanda)], confirmar=False)
        datos = self.pedir().data
        self.assertEqual(self.fila(datos, self.fernanda)["comision"], 2000)
        self.assertEqual(datos["total"]["comision"], 2000)

    def test_el_porcentaje_guardado_no_cambia_si_se_edita_despues(self):
        self.venta(self.mall, [(self.manicura, self.fernanda)])
        EspecialistaServicio.objects.filter(especialista=self.fernanda).update(porcentaje_comision=50)
        self.fernanda.porcentaje_comision = Decimal(40)
        self.fernanda.save()
        self.assertEqual(self.fila(self.pedir().data, self.fernanda)["comision"], 2000)

    def test_filtra_por_fechas_y_por_local(self):
        self.venta(self.mall, [(self.manicura, self.fernanda)], dia=5)
        self.venta(self.mall, [(self.manicura, self.fernanda)], dia=20)
        self.venta(self.centro, [(self.lifting, self.liz)], dia=5)
        datos = self.pedir(desde="2026-10-01", hasta="2026-10-10").data
        self.assertEqual(self.fila(datos, self.fernanda)["comision"], 2000)
        self.assertEqual(datos["total"]["comision"], 2000 + 1600)
        solo_centro = self.pedir(local=self.centro.pk).data
        self.assertEqual([e["id"] for e in solo_centro["especialistas"]], [self.liz.pk])
        self.assertEqual(solo_centro["total"]["comision"], 1600)

    def test_fechas_invalidas(self):
        self.assertEqual(self.pedir(desde="texto").status_code, 400)
        self.assertEqual(self.pedir(desde="2026-10-10", hasta="2026-10-01").status_code, 400)
        self.assertEqual(self.pedir(local=9999).status_code, 404)

    def test_coincide_con_reportes(self):
        self.venta(self.mall, [(self.manicura, self.fernanda), (self.lifting, self.fernanda)], dia=3)
        v = self.venta(self.mall, [(self.lifting, self.fernanda)], dia=8, confirmar=False)
        v.aplicar_descuento(15)                                  # el descuento se reparte igual que en Reportes
        v.confirmar_venta()
        RegistroDeVenta.objects.filter(pk=v.pk).update(fecha=datetime(2026, 10, 8, 12, tzinfo=CHILE))
        self.venta(self.mall, [(self.manicura, self.fernanda)], dia=9).anular()

        comisiones = self.fila(self.pedir(local=self.mall.pk).data, self.fernanda)
        self.client.force_authenticate(self.admin)
        reporte = self.client.get("/api/reportes/resumen/", {**PERIODO, "local_id": self.mall.pk}).data
        en_reporte = next(t for t in reporte["trabajadores"] if t["id"] == self.fernanda.pk)
        self.assertEqual(comisiones["comision"], en_reporte["comision"])
        self.assertEqual(comisiones["ventas"], en_reporte["ventas"])
        self.assertEqual(comisiones["servicios"], en_reporte["servicios"])

    def test_excel(self):
        self.venta(self.mall, [(self.manicura, self.fernanda)])
        self.client.force_authenticate(self.admin)
        r = self.client.get(URL + "excel/", PERIODO)
        self.assertEqual(r.status_code, 200)
        libro = load_workbook(BytesIO(r.content))
        self.assertEqual(libro.sheetnames, ["Resumen", "Detalle"])
        self.assertEqual(libro["Resumen"]["E2"].value, 2000)


class PorcentajesServicioTests(BaseComisiones):
    """Aviso de Registrar venta: % de cada especialista en un servicio (sin bloquear la venta)."""
    URL_P = "/api/reservas/comisiones/porcentajes/"

    def test_marca_quien_usa_la_comision_base(self):
        otra = self.usuario("camila", Usuario.Rol.TRABAJADOR, self.mall, first_name="Camila", porcentaje_comision=12)
        self.client.force_authenticate(self.recep)
        r = self.client.get(self.URL_P, {"servicio": self.manicura.pk})
        self.assertEqual(r.status_code, 200)
        por_id = {p["especialista"]: p for p in r.data["porcentajes"]}
        self.assertEqual(por_id[self.fernanda.pk], {"especialista": self.fernanda.pk, "porcentaje": 20.0, "configurado": True})
        self.assertEqual(por_id[otra.pk], {"especialista": otra.pk, "porcentaje": 12.0, "configurado": False})
        self.assertNotIn(self.liz.pk, por_id)            # la recepcionista solo ve su local

    def test_permisos_y_servicio_invalido(self):
        self.assertEqual(self.client.get(self.URL_P, {"servicio": self.manicura.pk}).status_code, 401)
        self.client.force_authenticate(self.fernanda)
        self.assertEqual(self.client.get(self.URL_P, {"servicio": self.manicura.pk}).status_code, 403)
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.get(self.URL_P, {"servicio": "1 OR 1=1"}).status_code, 400)
        self.assertEqual(self.client.get(self.URL_P, {"servicio": 99999}).status_code, 404)
        r = self.client.get(self.URL_P, {"servicio": self.lifting.pk})
        self.assertEqual({p["especialista"] for p in r.data["porcentajes"]}, {self.fernanda.pk, self.liz.pk})

    def test_da_lo_mismo_que_la_funcion_que_usa_ventas(self):
        from reservas.comisiones import porcentaje_comision
        self.client.force_authenticate(self.admin)
        for servicio in (self.manicura, self.lifting):
            r = self.client.get(self.URL_P, {"servicio": servicio.pk})
            for p in r.data["porcentajes"]:
                esperado, configurado = porcentaje_comision(Usuario.objects.get(pk=p["especialista"]), servicio)
                self.assertEqual((p["porcentaje"], p["configurado"]), (float(esperado), configurado))
