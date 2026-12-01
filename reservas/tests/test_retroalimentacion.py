"""Correcciones de la retroalimentación del 01/12 (Edson).

- No se agenda ni se reprograma en una fecha u hora que ya pasó, ni a más de un año.
- Al corregir los datos de una clienta se puede cambiar solo el nombre, aunque existan clientas
  antiguas con el mismo número escrito de otra forma.
- Los nombres de clientas y especialistas no aceptan números ni símbolos.
"""
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.utils import timezone
from rest_framework import status

from reservas.models import Cliente, Reserva

from .test_api import API, BaseAPI, iso, manana


def bloque_actual():
    ahora = timezone.localtime()
    return ahora.replace(minute=0 if ahora.minute < 30 else 30, second=0, microsecond=0)


class FechasPosiblesTests(BaseAPI):
    def test_no_crea_una_reserva_en_el_pasado(self):
        self.como(self.paola)
        ayer = manana(11) - timedelta(days=2)
        r = self.client.post(API + "reservas/", self.datos_reserva(inicio=ayer), format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("ya pasó", str(r.data["inicio"]))
        self.assertFalse(Reserva.objects.exists())

    def test_no_crea_una_reserva_el_mes_pasado(self):
        self.como(self.paola)
        r = self.client.post(API + "reservas/", self.datos_reserva(inicio=manana(11) - timedelta(days=32)),
                             format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_no_crea_una_reserva_a_mas_de_un_anio(self):
        self.como(self.paola)
        r = self.client.post(API + "reservas/", self.datos_reserva(inicio=manana(11) + timedelta(days=400)),
                             format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("un año", str(r.data["inicio"]))

    def test_acepta_el_bloque_de_30_minutos_en_curso(self):
        reserva = Reserva(local=self.mall, cliente=self.maria, especialista=self.camila,
                          servicio=self.lifting, inicio=bloque_actual())
        reserva.full_clean()                       # no lanza error: quien llega sin hora se puede atender

    def test_la_hora_anterior_al_bloque_en_curso_ya_paso(self):
        reserva = Reserva(local=self.mall, cliente=self.maria, especialista=self.camila,
                          servicio=self.lifting, inicio=bloque_actual() - timedelta(minutes=30))
        with self.assertRaises(ValidationError):
            reserva.full_clean()

    def test_no_reprograma_al_pasado(self):
        reserva = self.reservar(self.camila, manana(11))
        self.como(self.paola)
        r = self.client.post(API + f"reservas/{reserva.pk}/reprogramar/",
                             {"inicio": iso(manana(11) - timedelta(days=3))}, format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        reserva.refresh_from_db()
        self.assertEqual(reserva.inicio, manana(11))

    def test_una_reserva_antigua_igual_puede_cambiar_de_estado(self):
        antigua = self.reservar(self.camila, manana(11) - timedelta(days=5))
        self.como(self.paola)
        r = self.client.post(API + f"reservas/{antigua.pk}/estado/", {"estado": "ATENDIDA"}, format="json")
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)


class CorregirDatosClientaTests(BaseAPI):
    def test_cambia_solo_el_nombre_con_el_mismo_telefono(self):
        self.como(self.paola)
        r = self.client.patch(API + f"clientes/{self.maria.pk}/",
                              {"nombre": "María José González", "telefono": "+56 9 8765 4321"}, format="json")
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.maria.refresh_from_db()
        self.assertEqual(self.maria.nombre, "María José González")

    def test_cambia_el_nombre_aunque_haya_otra_clienta_antigua_con_el_mismo_numero(self):
        # Antes del arreglo del 01/12 se podía registrar el mismo número escrito de dos formas.
        Cliente.objects.create(nombre="Edson", telefono="991809100", consentimiento=True)
        edson = Cliente.objects.create(nombre="Edson P.", telefono="56991809100", consentimiento=True)
        self.como(self.paola)
        r = self.client.patch(API + f"clientes/{edson.pk}/",
                              {"nombre": "Edson Peralta", "telefono": "56991809100"}, format="json")
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        edson.refresh_from_db()
        self.assertEqual((edson.nombre, edson.telefono), ("Edson Peralta", "56991809100"))

    def test_no_cambia_al_telefono_de_otra_clienta(self):
        otra = Cliente.objects.create(nombre="Ana Torres", telefono="+56911111111", consentimiento=True)
        self.como(self.paola)
        r = self.client.patch(API + f"clientes/{self.maria.pk}/", {"telefono": "911111111"}, format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(Cliente.objects.filter(pk=otra.pk, telefono="+56911111111").exists())


class NombresTests(BaseAPI):
    def registrar(self, nombre):
        return self.client.post(API + "clientes/", {"nombre": nombre, "telefono": "912345678",
                                                    "consentimiento": True}, format="json")

    def test_rechaza_nombres_con_numeros_o_simbolos(self):
        self.como(self.paola)
        for nombre in ["Edson 125376", "12345", "<b>Ana</b>", "Ana 😀", "Ana@Torres"]:
            with self.subTest(nombre=nombre):
                r = self.registrar(nombre)
                self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn("nombre", r.data)

    def test_acepta_nombres_con_tilde_guion_y_apostrofo(self):
        self.como(self.paola)
        r = self.registrar("María-José O'Higgins Núñez")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)

    def test_especialista_sin_numeros_en_el_nombre(self):
        self.como(self.admin)
        datos = {"nombre": "Javiera2", "apellido": "Rojas", "email": "javiera@x.cl", "local": self.mall.pk,
                 "cargo": "MANICURISTA", "porcentaje_comision": "40", "clave": "Una-clave-segura-1",
                 "servicios": [{"servicio": self.lifting.pk, "porcentaje_comision": "12"}]}
        r = self.client.post(API + "especialistas/", datos, format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)


class BuscarTelefonoTests(BaseAPI):
    def buscar(self, telefono):
        return self.client.get(API + "clientes/", {"telefono": telefono})

    def test_no_busca_numeros_con_digitos_de_mas(self):
        self.como(self.paola)
        r = self.buscar("+5691809100122121")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("9 dígitos", str(r.data["telefono"]))

    def test_no_busca_numeros_incompletos(self):
        self.como(self.paola)
        self.assertEqual(self.buscar("9876").status_code, status.HTTP_400_BAD_REQUEST)

    def test_un_numero_valido_que_no_existe_devuelve_lista_vacia(self):
        self.como(self.paola)
        r = self.buscar("9 1111 2222")
        self.assertEqual((r.status_code, r.data), (status.HTTP_200_OK, []))

    def test_encuentra_a_la_clienta_en_otro_formato(self):
        self.como(self.paola)
        r = self.buscar("987654321")
        self.assertEqual([c["nombre"] for c in r.data], ["María González"])
