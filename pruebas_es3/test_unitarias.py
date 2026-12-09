"""PRUEBAS UNITARIAS (ES3): cada función del módulo por separado, con datos controlados."""
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

from asistencia.models import RegistroDeAsistencia
from catalogo.models import PrecioLocal, es_servicio_otro
from reportes.datos import ErrorReporte, _texto_pct, leer_parametros, porcentaje_variacion
from ventas.boleta import nombre_archivo
from ventas.models import DetalleVenta, RegistroDeVenta

from .base import BaseES3, fecha_cl


class U01PrecioPorLocal(BaseES3):
    def test_u01_precio_en_usa_precio_especial_o_base(self):
        """U-01 precio_en(): precio especial del local o, si no hay, el precio base"""
        PrecioLocal.objects.create(item=self.manicura, local=self.mall, precio=24000)
        self.assertEqual(self.manicura.precio_en(self.mall), 24000)
        self.assertEqual(self.manicura.precio_en(self.centro), 20000)
        self.assertEqual(self.manicura.precio_en(None), 20000)


class U02FactorDescuento(BaseES3):
    def test_u02_factor_descuento_porcentaje_y_monto(self):
        """U-02 factor_descuento: 15 % => 0,85 y descuento en pesos => total / base"""
        venta = RegistroDeVenta(local=self.mall, recepcionista=self.recep, descuento=Decimal("15"))
        self.assertEqual(venta.factor_descuento, Decimal("0.85"))
        venta = RegistroDeVenta(local=self.mall, recepcionista=self.recep, monto_base=85000, descuento_monto=5000)
        self.assertEqual(venta.factor_descuento, Decimal(80000) / Decimal(85000))
        venta = RegistroDeVenta(local=self.mall, recepcionista=self.recep, monto_base=10000, descuento_monto=99999)
        self.assertEqual(venta.factor_descuento, Decimal(0))  # nunca negativo


class U03PorcentajeComision(BaseES3):
    def test_u03_porcentaje_aplicado(self):
        """U-03 porcentaje_aplicado: % guardado en la venta, % base de la trabajadora o 0 sin trabajadora"""
        self.assertEqual(DetalleVenta(porcentaje_comision=Decimal("12")).porcentaje_aplicado, Decimal("12"))
        self.assertEqual(DetalleVenta(trabajador=self.camila).porcentaje_aplicado, Decimal("10"))
        self.assertEqual(DetalleVenta().porcentaje_aplicado, Decimal("0"))


class U04ServicioOtro(BaseES3):
    def test_u04_es_servicio_otro(self):
        """U-04 es_servicio_otro(): solo el servicio llamado «Otro» pide nombre y precio a mano"""
        from catalogo.models import Servicio
        facial = Servicio.objects.create(nombre="Limpieza facial", tipo=Servicio.Tipo.OTRO, precio=28000)
        self.assertTrue(es_servicio_otro(self.otro))
        self.assertFalse(es_servicio_otro(facial))
        self.assertFalse(es_servicio_otro(self.manicura))
        self.assertFalse(es_servicio_otro(self.crema))


class U05ParametrosReporte(BaseES3):
    def test_u05_periodo_maximo_93_dias_y_local(self):
        """U-05 leer_parametros(): acepta 93 días, rechaza 94, fechas invertidas y local inválido"""
        d = date(2026, 9, 1)
        base = {"local_id": str(self.mall.pk), "desde": d.isoformat()}
        local, desde, hasta = leer_parametros({**base, "hasta": (d + timedelta(days=92)).isoformat()})
        self.assertEqual((local, (hasta - desde).days + 1), (self.mall, 93))
        casos = [
            ({**base, "hasta": (d + timedelta(days=93)).isoformat()}, 400),
            ({**base, "hasta": "2026-08-01"}, 400),
            ({**base, "hasta": "2026-02-30"}, 400),
            ({**base, "hasta": "2026-09-10", "local_id": "1 OR 1=1"}, 400),
            ({**base, "hasta": "2026-09-10", "local_id": "999999"}, 404),
        ]
        for params, codigo in casos:
            with self.assertRaises(ErrorReporte) as error:
                leer_parametros(params)
            self.assertEqual(error.exception.codigo, codigo, params)

    def test_u05b_variacion_y_porcentaje_chileno(self):
        """U-05b porcentaje_variacion() y formato chileno del porcentaje (12,5 %)"""
        self.assertEqual(porcentaje_variacion(150, 100), 50.0)
        self.assertEqual(porcentaje_variacion(50, 0), None)
        self.assertEqual(_texto_pct("12.50"), "12,5 %")


class U06HorasTrabajadas(BaseES3):
    def test_u06_horas_descontando_colacion(self):
        """U-06 horas_trabajadas: 09:00-18:00 con 1 h de colación = 8 h; sin salida = 0"""
        a = RegistroDeAsistencia(trabajador=self.camila, local=self.mall,
                                 hora_entrada=fecha_cl(2026, 11, 3, 9), hora_salida=fecha_cl(2026, 11, 3, 18),
                                 inicio_colacion=fecha_cl(2026, 11, 3, 13), fin_colacion=fecha_cl(2026, 11, 3, 14))
        self.assertEqual(a.horas_trabajadas, 8.0)
        a.hora_salida = None
        self.assertEqual(a.horas_trabajadas, 0)
        b = RegistroDeAsistencia(hora_entrada=fecha_cl(2026, 11, 3, 9), hora_salida=fecha_cl(2026, 11, 3, 13, 30))
        self.assertEqual(b.horas_trabajadas, 4.5)


class U07NombreBoleta(BaseES3):
    def test_u07_nombre_del_archivo_de_la_boleta(self):
        """U-07 nombre_archivo(): Boleta_<folio>_<local sin símbolos>_<fecha>.pdf"""
        venta = SimpleNamespace(folio=57, pk=9, local=SimpleNamespace(nombre="Local Centro Espinosa"),
                                fecha=fecha_cl(2026, 11, 18, 12))
        self.assertEqual(nombre_archivo(venta), "Boleta_57_Local_Centro_Espinosa_2026-11-18.pdf")
        venta.local.nombre = "../Mall «Plaza»/Calama"
        self.assertNotIn("/", nombre_archivo(venta))
        self.assertNotIn("..", nombre_archivo(venta))


class U08Folio(BaseES3):
    def test_u08_folio_correlativo_por_local(self):
        """U-08 confirmar_venta(): folio correlativo e independiente en cada local"""
        f_mall = [self.vender([{"item": self.manicura, "cantidad": 1}]).folio for _ in range(3)]
        f_centro = self.vender([{"item": self.manicura, "cantidad": 1}], local=self.centro,
                               recep=self.recep_centro).folio
        self.assertEqual(f_mall, [1, 2, 3])
        self.assertEqual(f_centro, 1)
