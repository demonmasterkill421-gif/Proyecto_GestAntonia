"""Datos comunes de las pruebas de la ES3 (módulo de Ignacio: reportes, boleta, precios, comisiones,
administración y asistencia)."""
from datetime import datetime
from zoneinfo import ZoneInfo

from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from catalogo.models import Inventario, Producto, Servicio
from locales.models import Local
from usuarios.models import Usuario
from ventas.services import registrar_venta

CLAVE = "PruebaES3-Segura2026!"
CL = ZoneInfo("America/Santiago")


def fecha_cl(*args):
    return datetime(*args, tzinfo=CL)


class BaseES3(TestCase):
    def setUp(self):
        cache.clear()
        self.mall = Local.objects.create(nombre="Local Mall Plaza", ubicacion="Calama")
        self.centro = Local.objects.create(nombre="Local Centro Espinosa", ubicacion="Calama")
        self.admin = Usuario.objects.create_user(username="admin@es3.test", email="admin@es3.test", password=CLAVE,
                                                 first_name="Antonia", rol=Usuario.Rol.ADMINISTRADOR)
        self.recep = Usuario.objects.create_user(username="recep@es3.test", email="recep@es3.test", password=CLAVE,
                                                 first_name="Paola", rol=Usuario.Rol.RECEPCIONISTA, local=self.mall)
        self.recep_centro = Usuario.objects.create_user(username="recep2@es3.test", email="recep2@es3.test",
                                                        password=CLAVE, rol=Usuario.Rol.RECEPCIONISTA,
                                                        local=self.centro)
        self.camila = Usuario.objects.create_user(username="camila@es3.test", email="camila@es3.test",
                                                  password=CLAVE, first_name="Camila", last_name="Soto",
                                                  rol=Usuario.Rol.TRABAJADOR, local=self.mall,
                                                  porcentaje_comision=10)
        self.manicura = Servicio.objects.create(nombre="Manicura", tipo=Servicio.Tipo.MANICURE, precio=20000)
        self.cejas = Servicio.objects.create(nombre="Depilación de cejas", tipo=Servicio.Tipo.DEPILACION,
                                             precio=8000)
        self.crema = Producto.objects.create(nombre="Crema de manos", tipo=Producto.Tipo.VENTA, precio=5990)
        Inventario.objects.create(producto=self.crema, local=self.mall, cantidad=20)
        self.otro = Servicio.objects.get(nombre="Otro", tipo=Servicio.Tipo.OTRO)
        self.api = APIClient()

    def tearDown(self):
        cache.clear()

    def vender(self, items, local=None, recep=None, descuento=0, descuento_monto=0, metodo="DEBITO"):
        return registrar_venta(local or self.mall, recep or self.recep, metodo, descuento, "", items,
                               descuento_monto=descuento_monto)

    def como(self, usuario):
        self.api.force_authenticate(usuario)
        return self.api
