from django.test import TestCase
from rest_framework.test import APIClient
from usuarios.models import Usuario
from locales.models import Local
from .models import Producto, Inventario
from django.core.exceptions import ValidationError


class InventarioAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(username='admin', email='admin@test.cl', password='Prueba123!', rol='ADMIN')
        cls.trabajador = Usuario.objects.create_user(username='trab', email='trab@test.cl', rol='TRAB')
        cls.local = Local.objects.create(nombre='Centro', ubicacion='Calama')
        otro = Local.objects.create(nombre='Mall', ubicacion='Calama')
        esmalte = Producto.objects.create(nombre='Esmalte rojo', precio=3000)
        crema = Producto.objects.create(nombre='Crema', precio=5000)
        Inventario.objects.create(producto=esmalte, local=cls.local, cantidad=2, stock_minimo=2)
        Inventario.objects.create(producto=crema, local=otro, cantidad=10, stock_minimo=1)

    def setUp(self):
        self.client = APIClient()

    def test_acceso_restringido(self):
        for url in ['/api/catalogo/inventario/', '/api/catalogo/locales/']:
            self.assertEqual(self.client.get(url).status_code, 401)
            self.client.force_authenticate(self.trabajador)
            self.assertEqual(self.client.get(url).status_code, 403)
            self.client.force_authenticate(None)

    def test_busqueda_y_stock_minimo_inclusivo(self):
        self.client.force_authenticate(self.admin)
        respuesta = self.client.get('/api/catalogo/inventario/', {'busqueda': 'ESMALTE', 'local': self.local.pk, 'bajo_minimo': 'true'})
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(len(respuesta.data["registros"]), 1)
        self.assertTrue(respuesta.data["registros"][0]['bajo_minimo'])
        self.assertEqual(respuesta.data["registros"][0]['producto'], 'Esmalte rojo')

    def test_filtros_invalidos_y_vacios(self):
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.get('/api/catalogo/inventario/', {'local': 'no'}).status_code, 400)
        self.assertEqual(self.client.get('/api/catalogo/inventario/', {'busqueda': 'inexistente'}).data['registros'], [])
        self.assertEqual(len(self.client.get('/api/catalogo/locales/').data), 2)

    def test_login_jwt_y_consulta(self):
        respuesta = self.client.post('/api/login/', {'email': 'admin@test.cl', 'password': 'Prueba123!'}, format='json')
        self.assertEqual(respuesta.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION='Bearer ' + respuesta.data['access'])
        self.assertEqual(len(self.client.get('/api/catalogo/inventario/').data['registros']), 2)

    def test_resumen_general_no_cambia_con_busqueda(self):
        self.client.force_authenticate(self.admin)
        producto = Producto.objects.get(nombre="Esmalte rojo")
        otro = Local.objects.exclude(pk=self.local.pk).first()
        Inventario.objects.create(producto=producto, local=otro, cantidad=3, stock_minimo=1)
        respuesta = self.client.get('/api/catalogo/inventario/', {'busqueda': 'inexistente'})
        self.assertEqual(respuesta.data['registros'], [])
        self.assertEqual(respuesta.data['resumen'], {'total_productos': 2, 'stock_total': 15, 'stock_bajo': 1})



class EditarInventarioAPITests(TestCase):
    """M11: editar producto y reponer stock desde la pantalla de Inventario."""

    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(username='admin', email='admin@test.cl', password='Prueba123!', rol='ADMIN')
        cls.trabajador = Usuario.objects.create_user(username='trab', email='trab@test.cl', rol='TRAB')
        cls.local = Local.objects.create(nombre='Centro', ubicacion='Calama')
        cls.producto = Producto.objects.create(nombre='Esmalte rojo', precio=3000, tipo='VENTA')
        cls.inventario = Inventario.objects.create(producto=cls.producto, local=cls.local, cantidad=5, stock_minimo=2)

    def setUp(self):
        self.client = APIClient()
        self.url = f'/api/catalogo/inventario/{self.inventario.pk}/'
        self.url_ajustar = f'/api/catalogo/inventario/{self.inventario.pk}/ajustar/'

    def test_solo_administradora(self):
        self.assertEqual(self.client.patch(self.url, {'nombre': 'X'}, format='json').status_code, 401)
        self.assertEqual(self.client.post(self.url_ajustar, {'cantidad': 1}, format='json').status_code, 401)
        self.client.force_authenticate(self.trabajador)
        self.assertEqual(self.client.patch(self.url, {'nombre': 'X'}, format='json').status_code, 403)
        self.assertEqual(self.client.post(self.url_ajustar, {'cantidad': 1}, format='json').status_code, 403)

    def test_editar_datos_del_producto_y_stock_minimo(self):
        self.client.force_authenticate(self.admin)
        respuesta = self.client.patch(self.url, {
            'nombre': 'Esmalte rojo pasión', 'marca': 'Essie', 'precio': 3500, 'stock_minimo': 4,
        }, format='json')
        self.assertEqual(respuesta.status_code, 200)
        self.producto.refresh_from_db()
        self.inventario.refresh_from_db()
        self.assertEqual(self.producto.nombre, 'Esmalte rojo pasión')
        self.assertEqual(self.producto.marca, 'Essie')
        self.assertEqual(self.producto.precio, 3500)
        self.assertEqual(self.inventario.stock_minimo, 4)
        self.assertEqual(respuesta.data['producto'], 'Esmalte rojo pasión')

    def test_editar_no_cambia_la_cantidad(self):
        # La cantidad solo cambia con /ajustar/, para que quede el movimiento.
        self.client.force_authenticate(self.admin)
        self.client.patch(self.url, {'cantidad': 999}, format='json')
        self.inventario.refresh_from_db()
        self.assertEqual(self.inventario.cantidad, 5)

    def test_editar_con_datos_invalidos(self):
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.patch(self.url, {'nombre': ''}, format='json').status_code, 400)
        self.assertEqual(self.client.patch(self.url, {'precio': -1}, format='json').status_code, 400)
        self.assertEqual(self.client.patch(self.url, {'stock_minimo': -1}, format='json').status_code, 400)
        self.assertEqual(self.client.patch(self.url, {'tipo': 'OTRO'}, format='json').status_code, 400)

    def test_reponer_stock_deja_movimiento(self):
        self.client.force_authenticate(self.admin)
        respuesta = self.client.post(self.url_ajustar, {'cantidad': 10, 'motivo': 'COMPRA'}, format='json')
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.data['cantidad'], 15)
        self.assertEqual(self.inventario.movimientos.first().cantidad, 10)
        self.assertEqual(self.inventario.movimientos.first().motivo, 'COMPRA')
        listado = self.client.get('/api/catalogo/inventario/').data['registros'][0]
        self.assertEqual(listado['cantidad'], 15)
        self.assertEqual(listado['ultimo_movimiento'], 10)

    def test_no_permite_stock_bajo_cero(self):
        self.client.force_authenticate(self.admin)
        respuesta = self.client.post(self.url_ajustar, {'cantidad': -6, 'motivo': 'DANADO'}, format='json')
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn('Stock insuficiente', respuesta.data['detail'])
        self.inventario.refresh_from_db()
        self.assertEqual(self.inventario.cantidad, 5)
        self.assertFalse(self.inventario.movimientos.exists())

    def test_cantidad_invalida(self):
        self.client.force_authenticate(self.admin)
        for valor in [None, 'diez', 0, 1.5]:
            datos = {'motivo': 'COMPRA'} if valor is None else {'cantidad': valor, 'motivo': 'COMPRA'}
            self.assertEqual(self.client.post(self.url_ajustar, datos, format='json').status_code, 400, valor)

    def test_registro_inexistente(self):
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.patch('/api/catalogo/inventario/9999/', {'nombre': 'X'}, format='json').status_code, 404)
        self.assertEqual(self.client.post('/api/catalogo/inventario/9999/ajustar/', {'cantidad': 1}, format='json').status_code, 404)

    def test_ajuste_requiere_motivo_valido(self):
        self.client.force_authenticate(self.admin)
        casos = [
            {'cantidad': 3},                          # sin motivo
            {'cantidad': 3, 'motivo': 'DANADO'},      # dañado solo sirve para restar
            {'cantidad': -1, 'motivo': 'COMPRA'},     # compra solo sirve para sumar
            {'cantidad': -1, 'motivo': 'VENTA'},      # venta es automático, no se elige
        ]
        for datos in casos:
            self.assertEqual(self.client.post(self.url_ajustar, datos, format='json').status_code, 400, datos)
        self.assertFalse(self.inventario.movimientos.exists())

    def test_motivos_automaticos_desde_ventas(self):
        insumo = Producto.objects.create(nombre='Algodón', precio=0, tipo='INSUMO')
        Inventario.objects.create(producto=insumo, local=self.local, cantidad=5)
        # Así llama Ventas a actualizar_stock(): sin motivo.
        self.producto.actualizar_stock(self.local, -1)
        self.assertEqual(self.inventario.movimientos.first().motivo, 'VENTA')
        self.producto.actualizar_stock(self.local, 1)
        self.assertEqual(self.inventario.movimientos.first().motivo, 'ANULACION')
        insumo.actualizar_stock(self.local, -2)
        self.assertEqual(insumo.inventarios.get().movimientos.first().motivo, 'USO_SERVICIO')

    def test_historial_movimientos(self):
        url = f'/api/catalogo/inventario/{self.inventario.pk}/movimientos/'
        self.assertEqual(self.client.get(url).status_code, 401)
        self.client.force_authenticate(self.trabajador)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_authenticate(self.admin)
        self.client.post(self.url_ajustar, {'cantidad': 10, 'motivo': 'COMPRA'}, format='json')
        self.client.post(self.url_ajustar, {'cantidad': -2, 'motivo': 'DANADO'}, format='json')
        respuesta = self.client.get(url)
        self.assertEqual(respuesta.status_code, 200)
        movimientos = respuesta.data['movimientos']
        # Del más nuevo al más viejo, con el stock que quedó después de cada uno (5 + 10 - 2)
        self.assertEqual([m['cantidad'] for m in movimientos], [-2, 10])
        self.assertEqual([m['motivo'] for m in movimientos], ['DANADO', 'COMPRA'])
        self.assertEqual([m['stock_resultante'] for m in movimientos], [13, 15])
        self.assertEqual(self.client.get('/api/catalogo/inventario/9999/movimientos/').status_code, 404)



class RegistrarProductoAPITests(TestCase):
    """INV: registrar un producto nuevo desde la pantalla de Inventario."""

    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(username='admin', email='admin@test.cl', password='Prueba123!', rol='ADMIN')
        cls.trabajador = Usuario.objects.create_user(username='trab', email='trab@test.cl', rol='TRAB')
        cls.local = Local.objects.create(nombre='Centro', ubicacion='Calama')

    def setUp(self):
        self.client = APIClient()
        self.url = '/api/catalogo/productos/'
        # Mismos campos que envía el formulario (vistos en F12 > Payload)
        self.datos = {
            'nombre': 'Aceite de cutícula',
            'marca': 'prueba',
            'tipo': 'VENTA',
            'precio': 2000,
            'costo': 1500,
            'cantidad': 20,
            'stock_minimo': 5,
            'local': self.local.pk,
            'descripcion': 'Aceite para reparar las cutículas',
        }

    def test_registrar_producto_valido(self):
        self.client.force_authenticate(self.admin)
        respuesta = self.client.post(self.url, self.datos, format='json')
        self.assertEqual(respuesta.status_code, 201)
        producto = Producto.objects.get(nombre='Aceite de cutícula')
        self.assertEqual(producto.marca, 'prueba')
        self.assertEqual(producto.precio, 2000)
        inventario = Inventario.objects.get(producto=producto, local=self.local)
        self.assertEqual(inventario.cantidad, 20)
        self.assertEqual(inventario.stock_minimo, 5)

    def test_registrar_con_datos_invalidos(self):
        self.client.force_authenticate(self.admin)
        casos = [
            {**self.datos, 'nombre': ''},       # nombre vacío
            {**self.datos, 'precio': -1},       # precio negativo
            {**self.datos, 'cantidad': -5},     # stock inicial negativo
            {**self.datos, 'tipo': 'OTRO'},     # tipo que no existe
            {**self.datos, 'local': 9999},      # local que no existe
        ]
        for datos in casos:
            self.assertEqual(self.client.post(self.url, datos, format='json').status_code, 400, datos)
        self.assertFalse(Producto.objects.exists())

    def test_registrar_solo_administradora(self):
        self.assertEqual(self.client.post(self.url, self.datos, format='json').status_code, 401)
        self.client.force_authenticate(self.trabajador)
        self.assertEqual(self.client.post(self.url, self.datos, format='json').status_code, 403)
        self.assertFalse(Producto.objects.exists())



class StockModeloUnitTests(TestCase):
    """Pruebas unitarias de Producto.actualizar_stock(), sin pasar por la API."""

    def setUp(self):
        self.local = Local.objects.create(nombre='Centro', ubicacion='Calama')
        self.otro_local = Local.objects.create(nombre='Mall', ubicacion='Calama')
        self.producto = Producto.objects.create(nombre='Lima de uñas', precio=1500, tipo='VENTA')
        self.inventario = Inventario.objects.create(producto=self.producto, local=self.local, cantidad=5, stock_minimo=2)

    def test_salida_resta_la_cantidad(self):
        self.producto.actualizar_stock(self.local, -2)
        self.inventario.refresh_from_db()
        self.assertEqual(self.inventario.cantidad, 3)

    def test_entrada_suma_la_cantidad(self):
        self.producto.actualizar_stock(self.local, 4)
        self.inventario.refresh_from_db()
        self.assertEqual(self.inventario.cantidad, 9)

    def test_cada_cambio_registra_un_movimiento(self):
        self.producto.actualizar_stock(self.local, -1)
        self.producto.actualizar_stock(self.local, 3)
        cantidades = sorted(m.cantidad for m in self.inventario.movimientos.all())
        self.assertEqual(cantidades, [-1, 3])

    def test_cambio_en_un_local_no_afecta_a_otro(self):
        inventario_mall = Inventario.objects.create(producto=self.producto, local=self.otro_local, cantidad=10, stock_minimo=2)
        self.producto.actualizar_stock(self.local, -3)
        inventario_mall.refresh_from_db()
        self.assertEqual(inventario_mall.cantidad, 10)
        self.assertFalse(inventario_mall.movimientos.exists())

    def test_no_permite_dejar_stock_negativo(self):
        # Ventas llama a este método directamente, sin la validación de la API
        with self.assertRaisesMessage(ValidationError, 'Stock insuficiente'):
            self.producto.actualizar_stock(self.local, -10)
        self.inventario.refresh_from_db()
        self.assertEqual(self.inventario.cantidad, 5)

# =====================================================================
# ÍTEM 2 – Pruebas que demuestran cada corrección (pegar al final de tests.py)
# =====================================================================
from unittest import mock

from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext

from .api import LimiteEscritura


def setUpModule():
    cache.clear()  # el límite de peticiones guarda sus contadores en la caché del proyecto


class CorreccionesItem2Tests(TestCase):
    """H03, H05, sanitización, límite de peticiones y refactorización del listado (H04)."""

    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(username='admin2', email='admin2@test.cl', password='Prueba123!', rol='ADMIN')
        cls.local = Local.objects.create(nombre='Centro', ubicacion='Calama')
        cls.producto = Producto.objects.create(nombre='Esmalte rojo', precio=3000, tipo='VENTA')
        cls.inventario = Inventario.objects.create(producto=cls.producto, local=cls.local, cantidad=5, stock_minimo=2)

    def setUp(self):
        cache.clear()  # el límite de peticiones guarda sus contadores en la caché
        self.client = APIClient()
        self.client.force_authenticate(self.admin)
        self.url_registrar = '/api/catalogo/productos/'
        self.url_editar = f'/api/catalogo/inventario/{self.inventario.pk}/'
        self.datos = {
            'nombre': 'Lima de uñas', 'marca': 'Prueba', 'tipo': 'VENTA', 'precio': 1500, 'costo': 800,
            'cantidad': 10, 'stock_minimo': 3, 'local': self.local.pk, 'descripcion': 'Lima profesional',
        }

    # ---- H03: precio de productos de venta ----
    def test_h03_registrar_venta_con_precio_cero_rechazado(self):
        respuesta = self.client.post(self.url_registrar, {**self.datos, 'precio': 0}, format='json')
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn('precio', respuesta.data)
        self.assertFalse(Producto.objects.filter(nombre='Lima de uñas').exists())

    def test_h03_insumo_puede_tener_precio_cero(self):
        respuesta = self.client.post(self.url_registrar, {**self.datos, 'tipo': 'INSUMO', 'precio': 0}, format='json')
        self.assertEqual(respuesta.status_code, 201)

    def test_h03_editar_venta_a_precio_cero_rechazado(self):
        respuesta = self.client.patch(self.url_editar, {'precio': 0}, format='json')
        self.assertEqual(respuesta.status_code, 400)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.precio, 3000)

    # ---- H05: stock mínimo de al menos 1 ----
    def test_h05_stock_minimo_cero_rechazado(self):
        self.assertEqual(self.client.post(self.url_registrar, {**self.datos, 'stock_minimo': 0}, format='json').status_code, 400)
        self.assertEqual(self.client.patch(self.url_editar, {'stock_minimo': 0}, format='json').status_code, 400)

    # ---- Fortalecimiento: sanitización ----
    def test_sanitiza_etiquetas_html(self):
        datos = {**self.datos, 'nombre': '<script>alert(1)</script>Lima', 'descripcion': '<img src=x onerror=alert(1)>Lima fina'}
        self.assertEqual(self.client.post(self.url_registrar, datos, format='json').status_code, 201)
        producto = Producto.objects.get(marca='Prueba')
        self.assertEqual(producto.nombre, 'alert(1)Lima')
        self.assertEqual(producto.descripcion, 'Lima fina')
        self.assertNotIn('<', producto.nombre + producto.descripcion)

    def test_nombre_solo_con_etiquetas_rechazado(self):
        respuesta = self.client.post(self.url_registrar, {**self.datos, 'nombre': '<b></b>'}, format='json')
        self.assertEqual(respuesta.status_code, 400)

    # ---- Fortalecimiento: límite de peticiones (disponibilidad) ----
    def test_limite_de_escrituras_responde_429(self):
        url = f'/api/catalogo/inventario/{self.inventario.pk}/ajustar/'
        with mock.patch.object(LimiteEscritura, 'rate', '3/min'):
            codigos = [self.client.post(url, {'cantidad': 1, 'motivo': 'COMPRA'}, format='json').status_code for _ in range(4)]
        self.assertEqual(codigos, [200, 200, 200, 429])

    # ---- Refactorización: mismo formato y consultas constantes ----
    def test_listado_mantiene_el_formato(self):
        fila = self.client.get('/api/catalogo/inventario/').data['registros'][0]
        self.assertEqual(set(fila), {
            'id', 'producto_id', 'producto', 'marca', 'descripcion', 'tipo', 'local', 'cantidad',
            'stock_minimo', 'precio', 'activo', 'bajo_minimo', 'ultimo_movimiento', 'ultimo_movimiento_fecha'})
        self.assertEqual(fila['producto'], 'Esmalte rojo')
        self.assertFalse(fila['bajo_minimo'])

    def test_listado_no_hace_una_consulta_por_registro(self):
        with CaptureQueriesContext(connection) as pocas:
            self.client.get('/api/catalogo/inventario/')
        for i in range(30):
            otro = Producto.objects.create(nombre=f'Producto {i}', precio=1000, tipo='VENTA')
            Inventario.objects.create(producto=otro, local=self.local, cantidad=i, stock_minimo=1)
        with CaptureQueriesContext(connection) as muchas:
            respuesta = self.client.get('/api/catalogo/inventario/')
        self.assertEqual(len(respuesta.data['registros']), 31)
        self.assertEqual(len(muchas), len(pocas))
