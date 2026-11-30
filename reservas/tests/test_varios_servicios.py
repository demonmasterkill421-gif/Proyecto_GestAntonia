"""Reserva con varios servicios seguidos, con la misma especialista (Edson)."""
from catalogo.models import Servicio
from reservas.models import EspecialistaServicio, Reserva

from .test_api import API, BaseAPI, iso, manana


class VariosServiciosTests(BaseAPI):
    def setUp(self):
        super().setUp()
        self.manicura = Servicio.objects.create(nombre="Manicura", precio=12000, tipo=Servicio.Tipo.MANICURE, duracion=60)
        self.esmaltado = Servicio.objects.create(nombre="Esmaltado", precio=9000, tipo=Servicio.Tipo.MANICURE, duracion=30)
        self.como(self.paola)

    def crear(self, adicionales, especialista=None, inicio=None):
        return self.client.post(API + "reservas/", self.datos_reserva(
            especialista=especialista, inicio=inicio, servicios_adicionales=[s.pk for s in adicionales]), format="json")

    def test_la_reserva_dura_la_suma_de_sus_servicios(self):
        r = self.crear([self.manicura, self.esmaltado])            # 60 + 60 + 30 minutos
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["duracion_total"], 150)
        self.assertEqual(r.data["servicio_nombre"], "Lifting + Manicura + Esmaltado")
        self.assertEqual([s["nombre"] for s in r.data["servicios"]], ["Lifting", "Manicura", "Esmaltado"])
        reserva = Reserva.objects.get()
        self.assertEqual(reserva.fin - reserva.inicio, manana(13, 30) - manana(11))

    def test_sin_adicionales_funciona_como_antes(self):
        r = self.client.post(API + "reservas/", self.datos_reserva(), format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["servicio_nombre"], "Lifting")
        self.assertEqual(r.data["duracion_total"], 60)

    def test_el_tope_considera_la_duracion_completa(self):
        self.crear([self.manicura])                                  # 11:00 a 13:00
        r = self.client.post(API + "reservas/", self.datos_reserva(inicio=manana(12, 30)), format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("inicio", r.data)
        self.assertNotIn(iso(manana(12)), [s[:16] for s in r.data["sugerencias"]])

    def test_no_acepta_repetidos_ni_servicios_que_no_realiza(self):
        r = self.crear([self.lifting])                               # el mismo que el principal
        self.assertEqual(r.status_code, 400)
        self.assertIn("servicios_adicionales", r.data)
        EspecialistaServicio.objects.create(especialista=self.camila, servicio=self.lifting, porcentaje_comision=10)
        r = self.crear([self.manicura])                              # Camila solo hace Lifting
        self.assertEqual(r.status_code, 400)
        self.assertIn("Manicura", str(r.data["servicios_adicionales"]))

    def test_se_ve_en_la_agenda_y_al_reprogramar_mantiene_la_duracion(self):
        self.crear([self.manicura])
        r = self.client.get(API + "agenda/", {"fecha": manana(0).date().isoformat()})
        celdas = [c for b in r.data["bloques"] for c in b["celdas"] if c["reserva"]]
        self.assertEqual(len(celdas), 4)                             # 11:00 a 13:00 = 4 bloques
        self.assertEqual(celdas[0]["reserva"]["servicio_nombre"], "Lifting + Manicura")
        reserva = Reserva.objects.get()
        r = self.client.post(f"{API}reservas/{reserva.pk}/reprogramar/", {"inicio": iso(manana(15))}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["fin"][11:16], "17:00")
