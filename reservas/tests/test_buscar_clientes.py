"""Pantalla Clientes: búsqueda por nombre (exacto, parecido, sin tildes) o por parte del teléfono."""
from rest_framework.test import APITestCase

from locales.models import Local
from reservas.models import Cliente
from usuarios.models import Usuario

URL = "/api/reservas/clientes/buscar/"


class BuscarClientesTests(APITestCase):
    def setUp(self):
        local = Local.objects.create(nombre="Local Mall", ubicacion="Mall")
        crear = lambda nombre, rol, **e: Usuario.objects.create_user(
            username=nombre, email=f"{nombre}@x.cl", password="ClaveSegura123!", rol=rol, local=local, **e)
        self.admin = crear("admin", Usuario.Rol.ADMINISTRADOR)
        self.recep = crear("recep", Usuario.Rol.RECEPCIONISTA)
        self.trab = crear("trab", Usuario.Rol.TRABAJADOR)
        for nombre, telefono in [("Valentina Muñoz", "+56911111111"), ("Valeria Soto", "922222222"),
                                 ("Rocío Pérez", "+56933333333"), ("Ana María López", "+56944445555"),
                                 ("Mariana Vale", "+56966666666")]:
            Cliente.objects.create(nombre=nombre, telefono=telefono, consentimiento=True)

    def buscar(self, q, usuario=None):
        self.client.force_authenticate(usuario or self.recep)
        return self.client.get(URL, {"q": q})

    def nombres(self, q):
        r = self.buscar(q)
        self.assertEqual(r.status_code, 200, r.data)
        return [c["nombre"] for c in r.data["resultados"]]

    def test_permisos(self):
        self.assertEqual(self.client.get(URL, {"q": "vale"}).status_code, 401)
        self.assertEqual(self.buscar("vale", self.trab).status_code, 403)
        self.assertEqual(self.buscar("vale", self.admin).status_code, 200)

    def test_exacto_primero_luego_los_que_empiezan_igual(self):
        self.assertEqual(self.nombres("valentina muñoz")[0], "Valentina Muñoz")
        # «Vale…» empieza igual en dos nombres; «Mariana Vale» la contiene en el apellido
        self.assertEqual(self.nombres("vale"), ["Valentina Muñoz", "Valeria Soto", "Mariana Vale"])

    def test_sin_tildes_ni_mayusculas(self):
        self.assertEqual(self.nombres("ROCIO"), ["Rocío Pérez"])
        self.assertEqual(self.nombres("munoz"), ["Valentina Muñoz"])

    def test_varias_palabras_y_errores_de_tipeo(self):
        self.assertEqual(self.nombres("ana lop"), ["Ana María López"])
        self.assertIn("Valentina Muñoz", self.nombres("valentna"))

    def test_por_parte_del_telefono_en_cualquier_formato(self):
        self.assertEqual(self.nombres("4444"), ["Ana María López"])
        self.assertEqual(self.nombres("+56 9 2222 2222"), ["Valeria Soto"])   # guardada como 922222222
        self.assertEqual(self.nombres("9 1111 1111"), ["Valentina Muñoz"])    # guardada como +569…

    def test_no_lista_la_base_completa(self):
        self.assertEqual(self.buscar("").status_code, 400)
        self.assertEqual(self.buscar("va").status_code, 400)
        self.assertEqual(self.buscar("123").status_code, 400)
        self.assertEqual(self.buscar("a" * 61).status_code, 400)
        for i in range(20):
            Cliente.objects.create(nombre=f"Camila Prueba {chr(65 + i)}", telefono=f"+5697000{i:04d}", consentimiento=True)
        r = self.buscar("camila")
        self.assertEqual(len(r.data["resultados"]), 15)
        self.assertEqual(r.data["total"], 20)

    def test_omite_clientas_con_datos_eliminados(self):
        c = Cliente.objects.get(nombre="Rocío Pérez")
        c.eliminar_datos(self.admin)
        self.assertEqual(self.nombres("rocio"), [])
        self.assertEqual(self.nombres("datos eliminados"), [])

    def test_texto_malicioso_no_hace_nada(self):
        antes = Cliente.objects.count()
        for q in ["' OR 1=1 --", "vale'; DROP TABLE reservas_cliente; --", "%%%%", "<script>alert(1)</script>"]:
            r = self.buscar(q)
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.data["resultados"], [])
        self.assertEqual(Cliente.objects.count(), antes)
