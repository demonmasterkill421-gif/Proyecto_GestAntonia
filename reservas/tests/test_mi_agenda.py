"""«Mi agenda»: la especialista ve su propio día, solo lectura (Edson)."""
from datetime import time, timedelta

from django.utils import timezone

from asistencia.models import RegistroDeAsistencia
from catalogo.models import Servicio
from reservas.models import HorarioEspecialista, Reserva

from .test_api import API, BaseAPI, manana

RUTA = API + "mi-agenda/"


class MiAgendaTests(BaseAPI):
    def setUp(self):
        super().setUp()
        HorarioEspecialista.objects.create(especialista=self.camila, hora_inicio=time(9), hora_termino=time(18),
                                           desayuno_inicio=time(12), desayuno_fin=time(12, 30))
        self.como(self.camila)

    def dia(self):
        return self.client.get(RUTA, {"fecha": manana(0).date().isoformat()})

    def test_solo_la_especialista_entra(self):
        for usuario in (self.paola, self.admin):
            self.como(usuario)
            self.assertEqual(self.client.get(RUTA).status_code, 403)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(RUTA).status_code, 401)

    def test_ve_solo_sus_reservas_y_sin_telefono(self):
        self.reservar(self.camila, manana(10))
        self.reservar(self.fernanda, manana(10))
        r = self.dia()
        self.assertEqual(r.status_code, 200)
        reservas = [t["reserva"] for t in r.data["tramos"] if t["reserva"]]
        self.assertEqual(len(reservas), 1)
        self.assertEqual(reservas[0]["cliente_nombre"], "María González")
        self.assertNotIn("cliente_telefono", reservas[0])
        self.assertEqual(r.data["resumen"], {"reservas": 1, "desde": "10:00", "hasta": "11:00", "minutos": 60})

    def test_junta_los_bloques_en_tramos(self):
        esmaltado = Servicio.objects.create(nombre="Esmaltado", precio=15000, tipo=Servicio.Tipo.LIFTING,
                                            duracion=60)
        reserva = self.reservar(self.camila, manana(10))
        reserva.guardar_adicionales([esmaltado])
        reserva.fin = reserva.inicio + timedelta(minutes=reserva.duracion_total)
        reserva.save()
        tramos = [(t["tipo"], t["inicio"], t["fin"]) for t in self.dia().data["tramos"]]
        self.assertEqual(tramos, [
            ("LIBRE", "09:00", "10:00"),
            ("RESERVA", "10:00", "12:00"),          # 2 h en un solo tramo
            ("DESAYUNO", "12:00", "12:30"),
            ("LIBRE", "12:30", "18:00"),
        ])

    def test_dia_sin_reservas_y_suspendidas_aparte(self):
        self.reservar(self.camila, manana(15), estado=Reserva.Estado.CANCELADA)
        r = self.dia()
        self.assertEqual(r.data["resumen"]["reservas"], 0)
        self.assertEqual(len(r.data["sin_horario"]), 1)
        self.assertEqual(r.data["sin_horario"][0]["estado_nombre"], "Suspendió")
        self.assertNotIn("RESERVA", {t["tipo"] for t in r.data["tramos"]})

    def test_asistencia_solo_hoy(self):
        RegistroDeAsistencia.objects.create(trabajador=self.camila, local=self.mall, fecha=timezone.localdate(),
                                            hora_entrada=timezone.now() - timedelta(hours=1))
        self.assertEqual(self.client.get(RUTA).data["asistencia"]["tipo"], "EN_JORNADA")
        self.assertIsNone(self.dia().data["asistencia"])

    def test_sin_horario_usa_el_horario_de_atencion(self):
        self.como(self.fernanda)
        tramos = self.dia().data["tramos"]
        self.assertEqual((tramos[0]["inicio"], tramos[-1]["fin"]), ("09:00", "20:30"))

    def test_fecha_mal_escrita(self):
        self.assertEqual(self.client.get(RUTA, {"fecha": "30-11-2026"}).status_code, 400)
