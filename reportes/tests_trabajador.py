"""Pruebas de integración para ejecutar dentro del proyecto Django original."""
from datetime import datetime
from zoneinfo import ZoneInfo
from django.test import TestCase
from django.core.cache import cache
from rest_framework.test import APIClient
from catalogo.models import Servicio
from locales.models import Local
from usuarios.models import Usuario
from ventas.models import RegistroDeVenta, DetalleVenta
from asistencia.models import RegistroDeAsistencia


class ReporteIndividualTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.local = Local.objects.create(nombre='Local prueba', ubicacion='Calama')
        self.otro = Local.objects.create(nombre='Otro local', ubicacion='Calama')
        def usuario(nombre, rol, local=None):
            return Usuario.objects.create_user(username=nombre, email=nombre+'@example.org', password='PruebaSegura123!', rol=rol, local=local, porcentaje_comision=10)
        self.admin = usuario('admin-detalle', Usuario.Rol.ADMINISTRADOR)
        self.recep = usuario('recep-detalle', Usuario.Rol.RECEPCIONISTA, self.local)
        self.trab = usuario('trab-detalle', Usuario.Rol.TRABAJADOR, self.local)
        self.otro_trab = usuario('otro-trab-detalle', Usuario.Rol.TRABAJADOR, self.otro)
        servicio = Servicio.objects.create(nombre='Manicure <prueba> & diseño', precio=15000, tipo=Servicio.Tipo.MANICURE, duracion=60)
        zona = ZoneInfo('America/Santiago')
        for local, trabajador, estado in [(self.local,self.trab,RegistroDeVenta.Estado.CONFIRMADA),(self.local,self.trab,RegistroDeVenta.Estado.ANULADA),(self.otro,self.trab,RegistroDeVenta.Estado.CONFIRMADA)]:
            venta = RegistroDeVenta.objects.create(local=local, recepcionista=self.recep, estado=estado, monto_total=30000, fecha=datetime(2026,10,5,13,tzinfo=zona))
            DetalleVenta.objects.create(venta=venta,item=servicio,cantidad=2,precio_unitario=15000,trabajador=trabajador)
        RegistroDeAsistencia.objects.create(local=self.local, trabajador=self.trab, fecha='2026-10-05', hora_entrada=datetime(2026,10,5,9,tzinfo=zona), inicio_colacion=datetime(2026,10,5,13,tzinfo=zona), fin_colacion=datetime(2026,10,5,14,tzinfo=zona), hora_salida=datetime(2026,10,5,18,tzinfo=zona), estado=RegistroDeAsistencia.Estado.COMPLETA)
        self.client = APIClient()
        self.params = {'local_id':self.local.pk,'desde':'2026-10-01','hasta':'2026-10-07'}
        self.url = f'/api/reportes/trabajadores/{self.trab.pk}/'

    def test_permisos(self):
        for url in (self.url, self.url+'pdf/'):
            self.assertEqual(self.client.get(url,self.params).status_code,401)
        self.client.force_authenticate(user=self.recep)
        for url in (self.url, self.url+'pdf/'):
            self.assertEqual(self.client.get(url,self.params).status_code,403)

    def test_detalle_filtra_ventas_y_asistencia(self):
        self.client.force_authenticate(user=self.admin)
        r = self.client.get(self.url,self.params)
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.data['trabajador']['ventas'],30000)
        self.assertEqual(r.data['trabajador']['servicios'],2)
        self.assertEqual(r.data['trabajador']['comision'],3000)
        self.assertEqual(r.data['trabajador']['horas'],8)
        self.assertEqual(len(r.data['gananciasDiarias']),7)
        self.assertEqual(sum(d['ganancias'] for d in r.data['gananciasDiarias']),30000)
        self.assertEqual(r.data['asistencias'][0]['horas'],8)
        self.assertEqual(len(r.data['asistencias']),1)
        self.assertEqual(self.client.get(f'/api/reportes/trabajadores/{self.otro_trab.pk}/', self.params).status_code,404)
        self.assertEqual(self.client.get(self.url,{**self.params,'desde':'incorrecto'}).status_code,400)

    def test_pdf_individual(self):
        self.client.force_authenticate(user=self.admin)
        r=self.client.get(self.url+'pdf/',self.params)
        self.assertEqual(r.status_code,200)
        self.assertEqual(r['Content-Type'],'application/pdf')
        self.assertTrue(r.content.startswith(b'%PDF'))
