from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase

from catalogo.models import Inventario, Producto, Servicio
from locales.models import Local
from usuarios.models import Usuario
from ventas.models import RegistroDeVenta


class BaseVentasTestCase(TestCase):

    def setUp(self):
        self.localCentro = Local.objects.create(nombre="Local Centro", ubicacion="Calama")
        self.localMall = Local.objects.create(nombre="Local Mall", ubicacion="Mall Plaza Calama")

        self.recepcionista = Usuario.objects.create_user(
            username="recep@test.cl", email="recep@test.cl", password="ClavePrueba123",
            first_name="Rita", last_name="Recepcion", rol=Usuario.Rol.RECEPCIONISTA,
            local=self.localCentro,
        )

        # Servicio de 20.000
        self.servicioManicure = Servicio.objects.create(
            nombre="Manicure simple", precio=20000, tipo=Servicio.Tipo.MANICURE, duracion=60,
        )
        # Producto de venta de 5.000 con stock de 10 unidades en el local Centro
        self.productoEsmalte = Producto.objects.create(
            nombre="Esmalte gel", precio=5000, tipo=Producto.Tipo.VENTA, costo=2000,
        )
        Inventario.objects.create(producto=self.productoEsmalte, local=self.localCentro, cantidad=10)
        # Insumo: se descuenta del stock pero no se cobra
        self.insumoAlgodon = Producto.objects.create(
            nombre="Algodón", precio=1000, tipo=Producto.Tipo.INSUMO, costo=300,
        )
        Inventario.objects.create(producto=self.insumoAlgodon, local=self.localCentro, cantidad=50)

    def crearVenta(self, local=None):
        """Crea una venta en borrador, como lo hace registrar_venta antes de agregar ítems."""
        return RegistroDeVenta.objects.create(
            local=local or self.localCentro,
            recepcionista=self.recepcionista,
            estado=RegistroDeVenta.Estado.BORRADOR,
        )

    def stockDe(self, producto, local=None):
        return Inventario.objects.get(producto=producto, local=local or self.localCentro).cantidad


class MontosYDescuentosTest(BaseVentasTestCase):
    """RegistroDeVenta.recalcular: cuánto vale la venta."""

    def test_u01_monto_base_suma_lineas(self):
        venta = self.crearVenta()
        venta.agregar_item(self.servicioManicure)               # 1 x 20.000
        venta.agregar_item(self.productoEsmalte, cantidad=2)    # 2 x 5.000

        self.assertEqual(venta.monto_base, 30000)
        self.assertEqual(venta.monto_total, 30000)

    def test_u02_descuento_porcentaje(self):
        venta = self.crearVenta()
        venta.agregar_item(self.servicioManicure)
        venta.agregar_item(self.productoEsmalte, cantidad=2)

        totalConDescuento = venta.aplicar_descuento(10)

        self.assertEqual(totalConDescuento, 27000)
        self.assertEqual(venta.monto_total, 27000)
        self.assertEqual(venta.monto_base, 30000)  # la base no cambia

    def test_u03_descuento_en_pesos(self):
        venta = self.crearVenta()
        venta.agregar_item(self.servicioManicure)
        venta.agregar_item(self.productoEsmalte, cantidad=2)

        venta.aplicar_descuento_monto(5000)

        self.assertEqual(venta.monto_total, 25000)
        # El % queda como referencia: 5.000 de 30.000 = 16,67 %
        self.assertEqual(venta.descuento, Decimal("16.67"))

    def test_u04_descuento_pesos_mayor_al_total(self):
        venta = self.crearVenta()
        venta.agregar_item(self.servicioManicure)  # 20.000

        with self.assertRaises(ValidationError):
            venta.aplicar_descuento_monto(25000)

    def test_u05_descuento_porcentaje_fuera_de_rango(self):
        venta = self.crearVenta()
        venta.agregar_item(self.servicioManicure)

        with self.assertRaises(ValidationError):
            venta.aplicar_descuento(150)

    def test_u06_insumo_precio_cero(self):
        venta = self.crearVenta()
        venta.agregar_item(self.servicioManicure)                 # 20.000
        detalleInsumo = venta.agregar_item(self.insumoAlgodon, cantidad=3)

        self.assertEqual(detalleInsumo.precio_unitario, 0)
        self.assertEqual(venta.monto_base, 20000)  # el insumo no suma

    def test_u07_mismo_item_una_linea(self):
        venta = self.crearVenta()
        venta.agregar_item(self.productoEsmalte, cantidad=1)
        venta.agregar_item(self.productoEsmalte, cantidad=2)

        self.assertEqual(venta.detalles.count(), 1)
        self.assertEqual(venta.detalles.get().cantidad, 3)
        self.assertEqual(venta.monto_base, 15000)

    def test_u08_servicio_otro_lineas_separadas(self):
        servicioOtro = Servicio.objects.create(
            nombre="Otro", precio=0, tipo=Servicio.Tipo.OTRO, duracion=30,
        )
        venta = self.crearVenta()
        venta.agregar_item(servicioOtro, precio_manual=15000, nombre_manual="Limpieza facial")
        venta.agregar_item(servicioOtro, precio_manual=8000, nombre_manual="Cejas")

        self.assertEqual(venta.detalles.count(), 2)  # no se juntan: cada uno tiene su precio
        self.assertEqual(venta.monto_base, 23000)

    def test_u09_cantidad_cero(self):
        venta = self.crearVenta()

        with self.assertRaises(ValidationError):
            venta.agregar_item(self.productoEsmalte, cantidad=0)


class ConfirmarYAnularTest(BaseVentasTestCase):
    """confirmar_venta y anular: folio, stock y estados."""

    def test_u16_confirmar_venta(self):
        venta = self.crearVenta()
        venta.agregar_item(self.productoEsmalte, cantidad=3)

        venta.confirmar_venta()

        self.assertEqual(venta.estado, RegistroDeVenta.Estado.CONFIRMADA)
        self.assertEqual(venta.folio, 1)
        self.assertEqual(self.stockDe(self.productoEsmalte), 7)  # 10 - 3

    def test_u17_confirmar_sin_stock(self):
        venta = self.crearVenta()
        venta.agregar_item(self.productoEsmalte, cantidad=11)  # solo hay 10

        with self.assertRaises(ValidationError):
            venta.confirmar_venta()

        venta.refresh_from_db()
        self.assertEqual(venta.estado, RegistroDeVenta.Estado.BORRADOR)
        self.assertIsNone(venta.folio)
        self.assertEqual(self.stockDe(self.productoEsmalte), 10)  # el stock no se tocó

    def test_u18_confirmar_sin_detalles(self):
        venta = self.crearVenta()

        with self.assertRaises(ValidationError):
            venta.confirmar_venta()

    def test_u19_folios_por_local(self):
        ventaUno = self.crearVenta(self.localCentro)
        ventaUno.agregar_item(self.servicioManicure)
        ventaUno.confirmar_venta()

        ventaDos = self.crearVenta(self.localCentro)
        ventaDos.agregar_item(self.servicioManicure)
        ventaDos.confirmar_venta()

        ventaMall = self.crearVenta(self.localMall)
        ventaMall.agregar_item(self.servicioManicure)
        ventaMall.confirmar_venta()

        self.assertEqual(ventaUno.folio, 1)
        self.assertEqual(ventaDos.folio, 2)
        self.assertEqual(ventaMall.folio, 1)  # el Mall parte desde 1

    def test_u20_modificar_venta_confirmada(self):
        venta = self.crearVenta()
        venta.agregar_item(self.servicioManicure)
        venta.confirmar_venta()

        with self.assertRaises(ValidationError):
            venta.agregar_item(self.productoEsmalte)

    def test_u21_anular_devuelve_stock(self):
        venta = self.crearVenta()
        venta.agregar_item(self.productoEsmalte, cantidad=3)
        venta.confirmar_venta()
        self.assertEqual(self.stockDe(self.productoEsmalte), 7)

        venta.anular()

        self.assertEqual(venta.estado, RegistroDeVenta.Estado.ANULADA)
        self.assertEqual(self.stockDe(self.productoEsmalte), 10)  # volvió

    def test_u22_anular_solo_confirmada(self):
        venta = self.crearVenta()
        venta.agregar_item(self.servicioManicure)  # sigue en borrador

        with self.assertRaises(ValidationError):
            venta.anular()

    def test_u23_anular_dos_veces(self):
        venta = self.crearVenta()
        venta.agregar_item(self.productoEsmalte, cantidad=3)
        venta.confirmar_venta()
        venta.anular()

        with self.assertRaises(ValidationError):
            venta.anular()

        self.assertEqual(self.stockDe(self.productoEsmalte), 10)  # el stock no se devolvió dos veces


class PrecioManualTest(BaseVentasTestCase):
    """Servicio «Otro»: el precio y el nombre los escribe la recepcionista, pero con límites.

    Límites del modelo: precio entre $1 y $100.000; nombre obligatorio y de hasta 100 caracteres.
    """

    def crearServicioOtro(self):
        return Servicio.objects.create(nombre="Otro", precio=0, tipo=Servicio.Tipo.OTRO, duracion=30)

    def test_u10_precio_manual_maximo(self):
        venta = self.crearVenta()

        venta.agregar_item(self.crearServicioOtro(), precio_manual=100000, nombre_manual="Tratamiento especial")

        self.assertEqual(venta.monto_base, 100000)

    def test_u11_precio_manual_sobre_maximo(self):
        venta = self.crearVenta()

        with self.assertRaises(ValidationError):
            venta.agregar_item(self.crearServicioOtro(), precio_manual=100001, nombre_manual="Tratamiento especial")

        self.assertEqual(venta.detalles.count(), 0)  # no quedó ninguna línea guardada

    def test_u12_precio_manual_cero(self):
        venta = self.crearVenta()

        with self.assertRaises(ValidationError):
            venta.agregar_item(self.crearServicioOtro(), precio_manual=0, nombre_manual="Cortesía")

        self.assertEqual(venta.detalles.count(), 0)

    def test_u13_precio_manual_negativo(self):
        venta = self.crearVenta()

        with self.assertRaises(ValidationError):
            venta.agregar_item(self.crearServicioOtro(), precio_manual=-500, nombre_manual="Ajuste")

        self.assertEqual(venta.detalles.count(), 0)

    def test_u14_nombre_manual_vacio(self):
        venta = self.crearVenta()

        with self.assertRaises(ValidationError):
            venta.agregar_item(self.crearServicioOtro(), precio_manual=15000, nombre_manual="   ")

        self.assertEqual(venta.detalles.count(), 0)

    def test_u15_nombre_manual_muy_largo(self):
        venta = self.crearVenta()
        nombreDe101Letras = "a" * 101

        with self.assertRaises(ValidationError):
            venta.agregar_item(self.crearServicioOtro(), precio_manual=15000, nombre_manual=nombreDe101Letras)

        self.assertEqual(venta.detalles.count(), 0)