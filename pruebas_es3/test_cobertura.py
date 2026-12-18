"""PRUEBAS AGREGADAS EN LA DEPURACIÓN (H-08): exportación de ventas a Excel, vistas de asistencia y CSV del admin.
También son pruebas de regresión de H-01 (fórmulas) y H-02 (texto con «<» en los PDF)."""
from datetime import datetime, time, timedelta
from io import BytesIO

from django.utils import timezone
from openpyxl import load_workbook

from asistencia.models import RegistroDeAsistencia
from gestantonia.seguridad_archivos import texto_csv_seguro

from .base import BaseES3


class C01ExportarVentas(BaseES3):
    def test_c01_excel_de_ventas_filtradas(self):
        """C-01 POST /api/ventas/exportar/: Excel de las ventas elegidas, solo administradora y nombres como texto"""
        v1 = self.vender([{"item": self.manicura, "cantidad": 1, "trabajador": self.camila}])
        v2 = self.vender([{"item": self.otro, "cantidad": 1, "trabajador": self.camila, "precio_manual": 5000,
                           "nombre_manual": "=1+1"}])
        api = self.como(self.admin)
        r = api.post("/api/ventas/exportar/", {"ids": [v1.pk, v2.pk]}, format="json")
        self.assertEqual(r.status_code, 200)
        libro = load_workbook(BytesIO(r.content))
        celdas = [c for h in libro.worksheets for f in h.iter_rows() for c in f if c.value == "=1+1"]
        self.assertTrue(celdas)
        self.assertTrue(all(c.data_type == "s" for c in celdas))  # H-01: texto, no fórmula
        for datos in ({"ids": []}, {"ids": "1,2"}, {"ids": ["a"]}, {}):
            self.assertEqual(api.post("/api/ventas/exportar/", datos, format="json").status_code, 400)
        self.assertEqual(self.como(self.recep).post("/api/ventas/exportar/", {"ids": [v1.pk]},
                                                    format="json").status_code, 403)


class C02Asistencia(BaseES3):
    def setUp(self):
        super().setUp()
        hoy = timezone.localdate()
        # La entrada se arma sobre la fecha local (America/Santiago). Antes se usaba timezone.now() en UTC,
        # y entre las 21:00 y las 24:00 de Chile el día UTC ya es el siguiente: la API rechazaba la
        # corrección con «La entrada debe ser del mismo día que la fecha».
        ahora = timezone.make_aware(datetime.combine(hoy, time(10, 0)))
        self.registro = RegistroDeAsistencia.objects.create(
            trabajador=self.camila, local=self.mall, fecha=hoy, hora_entrada=ahora,
            hora_salida=ahora + timedelta(hours=8), estado="COMPLETA")
        self.p = {"local": self.mall.pk, "desde": (hoy - timedelta(days=6)).isoformat(), "hasta": hoy.isoformat()}

    def test_c02_dia_resumen_y_exportar(self):
        """C-02 Asistencia: día, resumen y exportación a Excel/PDF; errores de período y de permisos"""
        api = self.como(self.admin)
        dia = api.get("/api/asistencias/dia/", {"local": self.mall.pk})
        self.assertEqual(dia.status_code, 200)
        self.assertEqual(dia.data["filas"][0]["trabajador"], self.camila.pk)
        res = api.get("/api/asistencias/resumen/", self.p)
        self.assertEqual(res.data["filas"][0]["horas"], 8.0)
        x = api.get("/api/asistencias/exportar/", self.p)
        self.assertEqual(x.status_code, 200)
        load_workbook(BytesIO(x.content))
        pdf = api.get("/api/asistencias/exportar/", {**self.p, "formato": "pdf"})
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        self.assertEqual(api.get("/api/asistencias/resumen/", {**self.p, "hasta": "2020-01-01"}).status_code, 400)
        self.assertEqual(api.get("/api/asistencias/dia/").status_code, 400)
        self.assertEqual(api.get("/api/asistencias/dia/", {"local": self.mall.pk, "fecha": "x"}).status_code, 400)
        self.assertEqual(self.como(self.recep).get("/api/asistencias/exportar/", self.p).status_code, 403)

    def test_c03_correccion_con_texto_especial_y_eliminar(self):
        """C-03 Corrección con motivo «<b>…» (regresión H-02 en el PDF de asistencia) y eliminación con motivo"""
        api = self.como(self.admin)
        r = api.post("/api/asistencias/corregir/", {
            "trabajador": self.camila.pk, "fecha": self.registro.fecha.isoformat(),
            "hora_entrada": self.registro.hora_entrada.isoformat(),
            "hora_salida": (self.registro.hora_entrada + timedelta(hours=9)).isoformat(),
            "motivo": "Olvidó marcar <b>salida & colación"}, format="json")
        self.assertIn(r.status_code, (200, 201), r.data)
        pdf = api.get("/api/asistencias/exportar/", {**self.p, "formato": "pdf"})
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        url = f"/api/asistencias/{self.registro.pk}/eliminar/"
        self.assertEqual(api.post(url, {"motivo": "x"}, format="json").status_code, 400)
        self.assertEqual(api.post(url, {"motivo": "Registro duplicado"}, format="json").status_code, 200)
        self.assertFalse(RegistroDeAsistencia.objects.filter(pk=self.registro.pk).exists())


class C04Csv(BaseES3):
    def test_c04_csv_del_admin_neutraliza_formulas(self):
        """C-04 CSV del panel de Django: los textos que empiezan con =, +, -, @ llevan un apóstrofo"""
        self.assertEqual(texto_csv_seguro("=HYPERLINK(1)"), "'=HYPERLINK(1)")
        self.assertEqual(texto_csv_seguro("@SUM(A1)"), "'@SUM(A1)")
        self.assertEqual(texto_csv_seguro("Manicura"), "Manicura")
        self.assertEqual(texto_csv_seguro(-5), -5)  # los números no se tocan
