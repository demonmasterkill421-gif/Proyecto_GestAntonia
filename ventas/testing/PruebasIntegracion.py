"""
Pruebas de integración del módulo de ventas.

A diferencia de las unitarias, aquí se llama a la API real (rutas, permisos, serializers, servicio,
modelo y base de datos trabajando juntos). Cada prueba simula una petición HTTP de un usuario
con un rol y un local concretos.

Cómo ejecutarlas (desde la carpeta donde está manage.py):
    python manage.py test ventas.testing.PruebasIntegracion -v 2

Estas pruebas protegen las correcciones de los hallazgos H-01 (trabajadora de otro local o inactiva),
H-02 (ítem desactivado) y H-03 (mensajes técnicos). Antes de corregir el código estaban marcadas como
@expectedFailure; después de la corrección pasan como pruebas normales.
"""
from django.core.cache import cache
from rest_framework.test import APITestCase

from catalogo.models import Inventario, Producto, Servicio
from locales.models import Local
from usuarios.models import Usuario
from ventas.models import ClaveAnulacion, RegistroDeVenta, SolicitudAnulacion


class BaseApiTestCase(APITestCase):
    """Datos que comparten todas las pruebas: dos locales, usuarios de cada rol y un catálogo mínimo."""

    urlVentas = "/api/ventas/"
    claveAnulacion = "ClaveSegura123"

    def setUp(self):
        # Los límites de intentos (throttle) guardan su contador en el caché y sobreviven entre
        # ejecuciones. Se limpia para que una ejecución anterior no provoque errores 429 aquí.
        cache.clear()

        self.localA = Local.objects.create(nombre="Local A", ubicacion="Calama")
        self.localB = Local.objects.create(nombre="Local B", ubicacion="Mall")

        self.recepA = self.crearUsuario("recepa@test.cl", Usuario.Rol.RECEPCIONISTA, self.localA)
        self.recepB = self.crearUsuario("recepb@test.cl", Usuario.Rol.RECEPCIONISTA, self.localB)
        self.admin = self.crearUsuario("admin@test.cl", Usuario.Rol.ADMINISTRADOR, self.localA)
        self.trabajadoraA = self.crearUsuario("trabA@test.cl", Usuario.Rol.TRABAJADOR, self.localA)
        self.trabajadoraB = self.crearUsuario("trabB@test.cl", Usuario.Rol.TRABAJADOR, self.localB)

        self.servicio = Servicio.objects.create(
            nombre="Manicure simple", precio=20000, tipo=Servicio.Tipo.MANICURE, duracion=60,
        )
        self.servicioOtro = Servicio.objects.create(
            nombre="Otro", precio=0, tipo=Servicio.Tipo.OTRO, duracion=30,
        )
        self.producto = Producto.objects.create(
            nombre="Esmalte gel", precio=5000, tipo=Producto.Tipo.VENTA, costo=2000,
        )
        Inventario.objects.create(producto=self.producto, local=self.localA, cantidad=10)
        Inventario.objects.create(producto=self.producto, local=self.localB, cantidad=10)

    # ---- ayudas ---------------------------------------------------------------------------
    def crearUsuario(self, correo, rol, local):
        return Usuario.objects.create_user(
            username=correo, email=correo, password="ClavePrueba123",
            first_name=correo.split("@")[0], last_name="Prueba", rol=rol, local=local,
        )

    def detalleServicio(self, trabajadora=None):
        return {"item": self.servicio.id, "cantidad": 1, "trabajador": (trabajadora or self.trabajadoraA).id}

    def detalleProducto(self, cantidad=1):
        return {"item": self.producto.id, "cantidad": cantidad}

    def armarPayload(self, detalles, **extra):
        datos = {
            "metodo_pago": "EFECTIVO", "descuento": 0, "descuento_monto": 0,
            "descripcion": "Venta de prueba", "detalles": detalles,
        }
        datos.update(extra)
        return datos

    def registrar(self, usuario, payload):
        """Hace el POST /api/ventas/ como si fuera el usuario indicado."""
        self.client.force_authenticate(user=usuario)
        return self.client.post(self.urlVentas, payload, format="json")

    def registrarVentaSimple(self, usuario, trabajadora=None):
        payload = self.armarPayload([self.detalleServicio(trabajadora), self.detalleProducto(2)])
        respuesta = self.registrar(usuario, payload)
        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        return respuesta.data

    def listaDe(self, respuesta):
        """Devuelve la lista de ventas, con o sin paginación."""
        datos = respuesta.data
        return datos["results"] if isinstance(datos, dict) and "results" in datos else datos

    def stockDe(self, producto, local):
        return Inventario.objects.get(producto=producto, local=local).cantidad

    def crearClave(self):
        ClaveAnulacion().establecer(self.claveAnulacion, self.admin)


class RegistrarVentaApiTest(BaseApiTestCase):
    """POST /api/ventas/: el camino feliz y lo que el servidor debe rechazar."""

    def test_i01_venta_completa(self):
        respuesta = self.registrar(
            self.recepA, self.armarPayload([self.detalleServicio(), self.detalleProducto(2)])
        )

        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        self.assertEqual(respuesta.data["estado"], "CONFIRMADA")
        self.assertEqual(respuesta.data["folio"], 1)
        self.assertEqual(respuesta.data["monto_total"], 30000)  # 20.000 + 2 x 5.000
        self.assertEqual(respuesta.data["local"], self.localA.id)
        self.assertEqual(respuesta.data["recepcionista"], self.recepA.id)
        self.assertEqual(self.stockDe(self.producto, self.localA), 8)

    def test_i02_ignora_total_del_cliente(self):
        payload = self.armarPayload([self.detalleServicio()], monto_total=1, monto_base=1, folio=999, estado="ANULADA")

        respuesta = self.registrar(self.recepA, payload)

        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        self.assertEqual(respuesta.data["monto_total"], 20000)  # lo calcula el servidor
        self.assertEqual(respuesta.data["folio"], 1)
        self.assertEqual(respuesta.data["estado"], "CONFIRMADA")

    def test_i03_ignora_precio_del_cliente(self):
        detalle = self.detalleServicio()
        detalle["precio_unitario"] = 1

        respuesta = self.registrar(self.recepA, self.armarPayload([detalle]))

        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        self.assertEqual(respuesta.data["monto_total"], 20000)  # rige el precio del catálogo

    def test_i04_ignora_local_enviado(self):
        payload = self.armarPayload([self.detalleServicio()], local=self.localB.id)

        respuesta = self.registrar(self.recepA, payload)

        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        self.assertEqual(respuesta.data["local"], self.localA.id)  # se usa el local de ella

    def test_i05_sin_sesion(self):
        self.client.force_authenticate(user=None)

        respuesta = self.client.post(
            self.urlVentas, self.armarPayload([self.detalleServicio()]), format="json"
        )

        self.assertIn(respuesta.status_code, (401, 403))

    def test_i06_trabajadora_no_registra(self):
        respuesta = self.registrar(self.trabajadoraA, self.armarPayload([self.detalleServicio()]))

        self.assertEqual(respuesta.status_code, 403)

    def test_i07_sin_detalles(self):
        respuesta = self.registrar(self.recepA, self.armarPayload([]))

        self.assertEqual(respuesta.status_code, 400)
        self.assertIn("detalles", respuesta.data)

    def test_i08_item_inexistente(self):
        # H-03: el mensaje que ve la recepcionista debe ser entendible, no el texto técnico de DRF.
        detalle = {"item": 999999, "cantidad": 1}

        respuesta = self.registrar(self.recepA, self.armarPayload([detalle]))

        self.assertEqual(respuesta.status_code, 400)
        self.assertIn("detalles", respuesta.data)
        self.assertIn("El ítem seleccionado no existe.", str(respuesta.data))
        self.assertNotIn("Clave primaria", str(respuesta.data))
        print("\n[H-03] Respuesta con ítem inexistente:", respuesta.data)

    def test_i09_trabajador_sin_rol(self):
        detalle = {"item": self.servicio.id, "cantidad": 1, "trabajador": self.recepA.id}

        respuesta = self.registrar(self.recepA, self.armarPayload([detalle]))

        self.assertEqual(respuesta.status_code, 400)
        print("\n[H-03] Respuesta con trabajador sin rol TRAB:", respuesta.data)

    def test_i10_servicio_sin_trabajadora(self):
        detalle = {"item": self.servicio.id, "cantidad": 1}

        respuesta = self.registrar(self.recepA, self.armarPayload([detalle]))

        self.assertEqual(respuesta.status_code, 400)

    def test_i11_cantidad_sobre_maximo(self):
        respuesta = self.registrar(self.recepA, self.armarPayload([self.detalleProducto(11)]))

        self.assertEqual(respuesta.status_code, 400)

    def test_i12_descuento_fuera_de_rango(self):
        respuesta = self.registrar(
            self.recepA, self.armarPayload([self.detalleServicio()], descuento=150)
        )

        self.assertEqual(respuesta.status_code, 400)

    def test_i13_dos_tipos_de_descuento(self):
        respuesta = self.registrar(
            self.recepA,
            self.armarPayload([self.detalleServicio()], descuento=10, descuento_monto=1000),
        )

        self.assertEqual(respuesta.status_code, 400)

    def test_i14_precio_manual_servicio_normal(self):
        detalle = self.detalleServicio()
        detalle["precio_manual"] = 100

        respuesta = self.registrar(self.recepA, self.armarPayload([detalle]))

        self.assertEqual(respuesta.status_code, 400)

    def test_i15_servicio_otro_a_mano(self):
        detalle = {
            "item": self.servicioOtro.id, "cantidad": 1, "trabajador": self.trabajadoraA.id,
            "precio_manual": 15000, "nombre_manual": "Limpieza facial",
        }

        respuesta = self.registrar(self.recepA, self.armarPayload([detalle]))

        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        self.assertEqual(respuesta.data["monto_total"], 15000)

    def test_i16_servicio_otro_sin_precio(self):
        detalle = {"item": self.servicioOtro.id, "cantidad": 1, "trabajador": self.trabajadoraA.id}

        respuesta = self.registrar(self.recepA, self.armarPayload([detalle]))

        self.assertEqual(respuesta.status_code, 400)

    def test_i17_sin_stock(self):
        Inventario.objects.filter(producto=self.producto, local=self.localA).update(cantidad=2)

        respuesta = self.registrar(self.recepA, self.armarPayload([self.detalleProducto(3)]))

        self.assertEqual(respuesta.status_code, 400)
        self.assertIn("Stock insuficiente", str(respuesta.data))
        self.assertEqual(RegistroDeVenta.objects.count(), 0)  # la transacción se deshizo
        self.assertEqual(self.stockDe(self.producto, self.localA), 2)

    # ---- Correcciones H-01 y H-02: el servidor debe rechazar estos casos ----------
    def test_i18_trabajadora_otro_local(self):
        respuesta = self.registrar(
            self.recepA, self.armarPayload([self.detalleServicio(self.trabajadoraB)])
        )

        self.assertEqual(respuesta.status_code, 400)

    def test_i19_trabajadora_inactiva(self):
        self.trabajadoraA.is_active = False
        self.trabajadoraA.save(update_fields=["is_active"])

        respuesta = self.registrar(
            self.recepA, self.armarPayload([self.detalleServicio(self.trabajadoraA)])
        )

        self.assertEqual(respuesta.status_code, 400)

    def test_i20_item_desactivado(self):
        Servicio.objects.filter(pk=self.servicio.pk).update(activo=False)

        respuesta = self.registrar(self.recepA, self.armarPayload([self.detalleServicio()]))

        self.assertEqual(respuesta.status_code, 400)


class PermisosPorLocalYRolTest(BaseApiTestCase):
    """Cada usuario debe ver y tocar solo lo que le corresponde."""

    def test_i21_recepcionista_lista_su_local(self):
        ventaA = self.registrarVentaSimple(self.recepA)
        ventaB = self.registrarVentaSimple(self.recepB, self.trabajadoraB)

        self.client.force_authenticate(user=self.recepA)
        respuesta = self.client.get(self.urlVentas)

        ids = [venta["id"] for venta in self.listaDe(respuesta)]
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn(ventaA["id"], ids)
        self.assertNotIn(ventaB["id"], ids)

    def test_i22_admin_lista_todos_los_locales(self):
        ventaA = self.registrarVentaSimple(self.recepA)
        ventaB = self.registrarVentaSimple(self.recepB, self.trabajadoraB)

        self.client.force_authenticate(user=self.admin)
        respuesta = self.client.get(self.urlVentas)

        ids = [venta["id"] for venta in self.listaDe(respuesta)]
        self.assertIn(ventaA["id"], ids)
        self.assertIn(ventaB["id"], ids)

    def test_i23_recepcionista_venta_otro_local(self):
        ventaB = self.registrarVentaSimple(self.recepB, self.trabajadoraB)

        self.client.force_authenticate(user=self.recepA)
        respuesta = self.client.get(f"{self.urlVentas}{ventaB['id']}/")

        self.assertEqual(respuesta.status_code, 404)

    def test_i24_recepcionista_lista_trabajadoras(self):
        self.client.force_authenticate(user=self.recepA)

        respuesta = self.client.get(f"{self.urlVentas}trabajadoras/")

        ids = {trabajadora["id"] for trabajadora in respuesta.data}
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(ids, {self.trabajadoraA.id})

    def test_i25_exportar_excel_solo_admin(self):
        venta = self.registrarVentaSimple(self.recepA)

        self.client.force_authenticate(user=self.recepA)
        respuestaRecepcionista = self.client.post(
            f"{self.urlVentas}exportar/", {"ids": [venta["id"]]}, format="json"
        )
        self.client.force_authenticate(user=self.admin)
        respuestaAdmin = self.client.post(
            f"{self.urlVentas}exportar/", {"ids": [venta["id"]]}, format="json"
        )

        self.assertEqual(respuestaRecepcionista.status_code, 403)
        self.assertEqual(respuestaAdmin.status_code, 200)
        self.assertIn("spreadsheetml", respuestaAdmin["Content-Type"])


class AnularVentaApiTest(BaseApiTestCase):
    """POST /api/ventas/{id}/anular/: motivo, clave, local y stock."""

    def anular(self, usuario, ventaId, clave, motivo="Error de digitación"):
        self.client.force_authenticate(user=usuario)
        return self.client.post(
            f"{self.urlVentas}{ventaId}/anular/", {"motivo": motivo, "clave": clave}, format="json"
        )

    def test_i26_anular_clave_correcta(self):
        self.crearClave()
        venta = self.registrarVentaSimple(self.recepA)
        self.assertEqual(self.stockDe(self.producto, self.localA), 8)

        respuesta = self.anular(self.recepA, venta["id"], self.claveAnulacion)

        self.assertEqual(respuesta.status_code, 200, respuesta.data)
        self.assertEqual(respuesta.data["estado"], "ANULADA")
        self.assertEqual(self.stockDe(self.producto, self.localA), 10)  # volvió
        bitacora = SolicitudAnulacion.objects.get(venta_id=venta["id"])
        self.assertEqual(bitacora.estado, SolicitudAnulacion.Estado.APROBADA)
        self.assertEqual(bitacora.solicitante, self.recepA)

    def test_i27_anular_clave_incorrecta(self):
        self.crearClave()
        venta = self.registrarVentaSimple(self.recepA)

        respuesta = self.anular(self.recepA, venta["id"], "claveEquivocada")

        self.assertEqual(respuesta.status_code, 400)
        self.assertEqual(RegistroDeVenta.objects.get(pk=venta["id"]).estado, "CONFIRMADA")
        self.assertEqual(self.stockDe(self.producto, self.localA), 8)  # el stock no se tocó

    def test_i28_anular_sin_clave_configurada(self):
        venta = self.registrarVentaSimple(self.recepA)

        respuesta = self.anular(self.recepA, venta["id"], self.claveAnulacion)

        self.assertEqual(respuesta.status_code, 400)
        self.assertEqual(RegistroDeVenta.objects.get(pk=venta["id"]).estado, "CONFIRMADA")

    def test_i29_anular_sin_motivo(self):
        self.crearClave()
        venta = self.registrarVentaSimple(self.recepA)

        respuesta = self.anular(self.recepA, venta["id"], self.claveAnulacion, motivo="")

        self.assertEqual(respuesta.status_code, 400)
        self.assertEqual(RegistroDeVenta.objects.get(pk=venta["id"]).estado, "CONFIRMADA")

    def test_i30_anular_venta_otro_local(self):
        self.crearClave()
        venta = self.registrarVentaSimple(self.recepA)

        respuesta = self.anular(self.recepB, venta["id"], self.claveAnulacion)

        self.assertEqual(respuesta.status_code, 404)
        self.assertEqual(RegistroDeVenta.objects.get(pk=venta["id"]).estado, "CONFIRMADA")

    def test_i31_anular_dos_veces(self):
        self.crearClave()
        venta = self.registrarVentaSimple(self.recepA)
        self.anular(self.recepA, venta["id"], self.claveAnulacion)

        respuesta = self.anular(self.recepA, venta["id"], self.claveAnulacion)

        self.assertEqual(respuesta.status_code, 400)
        self.assertEqual(self.stockDe(self.producto, self.localA), 10)  # no se devolvió dos veces


class ListadoPaginadoTest(BaseApiTestCase):
    """H-04: el listado llega por páginas, con el total y el orden calculados en el servidor."""

    def crearVentas(self, cantidad):
        for _ in range(cantidad):
            respuesta = self.registrar(self.recepA, self.armarPayload([self.detalleServicio()]))
            self.assertEqual(respuesta.status_code, 201, respuesta.data)

    def pedir(self, usuario, parametros=""):
        self.client.force_authenticate(user=usuario)
        return self.client.get(f"{self.urlVentas}{parametros}")

    def test_i32_listado_viene_paginado(self):
        self.crearVentas(12)

        respuesta = self.pedir(self.recepA, "?page_size=5")

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.data["count"], 12)
        self.assertEqual(len(respuesta.data["results"]), 5)
        self.assertIsNotNone(respuesta.data["next"])
        sumaConfirmadas = sum(
            RegistroDeVenta.objects.filter(estado=RegistroDeVenta.Estado.CONFIRMADA)
            .values_list("monto_total", flat=True)
        )
        self.assertEqual(respuesta.data["total_confirmado"], sumaConfirmadas)
        print("\n[H-04] Con page_size=5: la página trae", len(respuesta.data["results"]), "ventas de", respuesta.data["count"])

    def test_i33_paginas_sin_repetir_ventas(self):
        self.crearVentas(12)

        idsVistos = []
        for pagina, esperadas in ((1, 5), (2, 5), (3, 2)):
            respuesta = self.pedir(self.recepA, f"?page_size=5&page={pagina}")
            self.assertEqual(respuesta.status_code, 200)
            self.assertEqual(len(respuesta.data["results"]), esperadas)
            idsVistos += [v["id"] for v in respuesta.data["results"]]

        self.assertEqual(len(idsVistos), 12)
        self.assertEqual(len(set(idsVistos)), 12)

    def test_i34_orden_por_folio(self):
        self.crearVentas(6)

        ascendente = self.pedir(self.recepA, "?orden=folio&sentido=asc")
        descendente = self.pedir(self.recepA, "?orden=folio&sentido=desc")

        foliosAsc = [v["folio"] for v in ascendente.data["results"]]
        foliosDesc = [v["folio"] for v in descendente.data["results"]]
        self.assertEqual(foliosAsc, sorted(foliosAsc))
        self.assertEqual(foliosDesc, sorted(foliosDesc, reverse=True))

    def test_i35_busqueda_por_folio(self):
        self.crearVentas(3)
        folioBuscado = RegistroDeVenta.objects.filter(local=self.localA).order_by("folio").first().folio

        respuesta = self.pedir(self.recepA, f"?q={folioBuscado}")

        self.assertEqual(respuesta.status_code, 200)
        folios = [v["folio"] for v in respuesta.data["results"]]
        self.assertIn(folioBuscado, folios)