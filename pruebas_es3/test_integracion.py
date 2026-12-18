"""PRUEBAS DE INTEGRACIÓN (ES3): varios módulos juntos, por la API REST y sobre PostgreSQL."""
from datetime import datetime, time
from io import BytesIO

from django.utils import timezone
from openpyxl import load_workbook
from rest_framework.test import APIClient

from asistencia.models import RegistroDeAsistencia
from catalogo.models import Inventario
from ventas.models import ClaveAnulacion, RegistroDeVenta

from .base import CLAVE, BaseES3


def hoy():
    return timezone.localdate().isoformat()


def a_la_hora(hora):
    """Hora de hoy en America/Santiago (no en UTC), para que coincida con la fecha local del registro."""
    return timezone.make_aware(datetime.combine(timezone.localdate(), time(hora, 0)))


class I01VentaStockFolioBoleta(BaseES3):
    def test_i01_venta_por_api_descuenta_stock_folio_y_boleta(self):
        """I-01 Ventas + Catálogo + Boleta: la venta descuenta stock, asigna folio y genera la boleta PDF"""
        api = self.como(self.recep)
        r = api.post("/api/ventas/", {"metodo_pago": "EFECTIVO", "detalles": [
            {"item": self.manicura.pk, "cantidad": 1, "trabajador": self.camila.pk},
            {"item": self.crema.pk, "cantidad": 3}]}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["folio"], 1)
        self.assertEqual(r.data["monto_total"], 20000 + 3 * 5990)
        self.assertEqual(Inventario.objects.get(producto=self.crema, local=self.mall).cantidad, 17)
        b = api.get(f"/api/ventas/{r.data['id']}/boleta/")
        self.assertEqual(b.status_code, 200)
        self.assertTrue(b.content.startswith(b"%PDF"))
        self.assertIn("Boleta_1_Local_Mall_Plaza_", b["Content-Disposition"])


class I02PrecioVenta(BaseES3):
    def test_i02_precio_editado_por_admin_se_cobra_en_la_venta(self):
        """I-02 Precios + Ventas: el precio que la administradora define para el Mall se cobra en esa venta"""
        r = self.como(self.admin).patch(f"/api/catalogo/precios/{self.manicura.pk}/",
                                        {"precios": {str(self.mall.pk): 26000}}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        api = self.como(self.recep)
        venta = api.post("/api/ventas/", {"metodo_pago": "DEBITO", "detalles": [
            {"item": self.manicura.pk, "cantidad": 1, "trabajador": self.camila.pk}]}, format="json")
        self.assertEqual(venta.data["monto_total"], 26000)
        self.assertEqual(RegistroDeVenta.objects.get(pk=venta.data["id"]).detalles.get().precio_unitario, 26000)


class I03VentaReporte(BaseES3):
    def test_i03_reporte_resumen_excel_y_pdf_cuadran_con_las_ventas(self):
        """I-03 Ventas + Comisiones + Reportes: resumen, Excel y PDF muestran las mismas cifras"""
        self.vender([{"item": self.manicura, "cantidad": 2, "trabajador": self.camila}], descuento=10)
        self.vender([{"item": self.cejas, "cantidad": 1, "trabajador": self.camila}])
        api = self.como(self.admin)
        p = {"local_id": self.mall.pk, "desde": hoy(), "hasta": hoy()}
        r = api.get("/api/reportes/resumen/", p)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["indicadores"]["ganancias"], 36000 + 8000)
        self.assertEqual(r.data["indicadores"]["servicios"], 3)
        self.assertEqual(r.data["trabajadores"][0]["comision"], 3600 + 800)
        x = api.get("/api/reportes/excel/", p)
        self.assertEqual(x.status_code, 200)
        libro = load_workbook(BytesIO(x.content))
        self.assertIn("Detalle de ventas", libro.sheetnames)
        items = [c.value for c in libro["Detalle de ventas"]["G"] if c.value]
        self.assertIn("Manicura", items)
        pdf = api.get("/api/reportes/pdf/", p)
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.content.startswith(b"%PDF"))


class I04AsistenciaReporte(BaseES3):
    def test_i04_horas_de_asistencia_llegan_al_reporte(self):
        """I-04 Asistencia + Reportes: las horas trabajadas (menos colación) aparecen en el reporte"""
        RegistroDeAsistencia.objects.create(
            trabajador=self.camila, local=self.mall, fecha=timezone.localdate(),
            hora_entrada=a_la_hora(9), estado="COMPLETA", hora_salida=a_la_hora(18),
            inicio_colacion=a_la_hora(13), fin_colacion=a_la_hora(14))
        r = self.como(self.admin).get("/api/reportes/resumen/",
                                      {"local_id": self.mall.pk, "desde": hoy(), "hasta": hoy()})
        fila = next(t for t in r.data["trabajadores"] if t["nombre"].startswith("Camila"))
        self.assertEqual(fila["horas"], 8.0)


class I05UsuarioLogin(BaseES3):
    def test_i05_usuario_creado_por_admin_inicia_sesion_con_jwt(self):
        """I-05 Administración de usuarios + Login JWT: la cuenta creada entra y /api/me/ devuelve su rol"""
        r = self.como(self.admin).post("/api/usuarios/", {
            "nombre": "Daniela", "email": "daniela@es3.test", "rol": "RECEP", "local": self.centro.pk,
            "clave": CLAVE}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        cliente = APIClient()
        login = cliente.post("/api/login/", {"email": "daniela@es3.test", "password": CLAVE}, format="json")
        self.assertEqual(login.status_code, 200)
        cliente.credentials(HTTP_AUTHORIZATION="Bearer " + login.data["access"])
        me = cliente.get("/api/me/")
        self.assertEqual(me.status_code, 200)
        self.assertIn("RECEP", str(me.data))


class I06AnulacionReporte(BaseES3):
    def test_i06_clave_de_anulacion_anula_devuelve_stock_y_sale_del_reporte(self):
        """I-06 Clave de anulación + Ventas + Catálogo + Reportes: anular devuelve stock y la saca de las ganancias"""
        api = self.como(self.admin)
        self.assertEqual(api.post("/api/ventas/clave-anulacion/",
                                  {"clave": "Anula2026!", "repetir_clave": "Anula2026!"},
                                  format="json").status_code, 200)
        self.assertTrue(ClaveAnulacion.objects.exists())
        venta = self.vender([{"item": self.crema, "cantidad": 2}])
        r = api.post(f"/api/ventas/{venta.pk}/anular/", {"motivo": "Error de cobro", "clave": "Anula2026!"},
                     format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(Inventario.objects.get(producto=self.crema, local=self.mall).cantidad, 20)
        rep = api.get("/api/reportes/resumen/", {"local_id": self.mall.pk, "desde": hoy(), "hasta": hoy()})
        self.assertEqual(rep.data["indicadores"]["ganancias"], 0)
        self.assertEqual(rep.data["indicadores"]["anuladas"], 1)


class I07CacheReportes(BaseES3):
    def test_i07_cache_reutiliza_el_reporte_y_se_invalida_con_cada_venta(self):
        """I-07 Caché de reportes + Ventas: el 2.º pedido no recalcula y una venta nueva actualiza las cifras"""
        from unittest import mock
        from reportes import datos, views

        api = self.como(self.admin)
        p = {"local_id": self.mall.pk, "desde": hoy(), "hasta": hoy()}
        with mock.patch.object(views, "construir_reporte", wraps=datos.construir_reporte) as espia:
            self.assertEqual(api.get("/api/reportes/resumen/", p).data["indicadores"]["ganancias"], 0)
            api.get("/api/reportes/resumen/", p)
            self.assertEqual(espia.call_count, 1)  # el segundo vino de la caché
            self.vender([{"item": self.manicura, "cantidad": 1}])
            self.assertEqual(api.get("/api/reportes/resumen/", p).data["indicadores"]["ganancias"], 20000)
            self.assertEqual(espia.call_count, 2)  # la venta invalidó la caché
