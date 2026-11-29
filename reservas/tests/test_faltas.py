"""Falta de una especialista: su día queda bloqueado y sus reservas quedan por avisar (Edson)."""
from datetime import timedelta

from django.utils import timezone

from reservas.models import AusenciaEspecialista, Reserva

from .test_api import API, BaseAPI, iso, manana

RUTA = API + "ausencias/"


class FaltaTests(BaseAPI):
    def setUp(self):
        super().setUp()
        self.dia = manana(0).date()
        self.como(self.paola)

    def marcar_falta(self, especialista=None, fecha=None, motivo="Licencia médica"):
        return self.client.post(RUTA, {"especialista": (especialista or self.camila).pk,
                                       "fecha": (fecha or self.dia).isoformat(), "motivo": motivo}, format="json")

    def test_marcar_falta_devuelve_las_reservas_afectadas(self):
        reserva = self.reservar(self.camila, manana(10))
        self.reservar(self.fernanda, manana(10))                     # de otra especialista: no se afecta
        r = self.marcar_falta()
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual([a["id"] for a in r.data["afectadas"]], [reserva.pk])
        falta = AusenciaEspecialista.objects.get()
        self.assertEqual(falta.registrada_por, self.paola)

    def test_la_agenda_bloquea_el_dia_y_lista_las_clientas_por_avisar(self):
        reserva = self.reservar(self.camila, manana(10))
        self.marcar_falta()
        r = self.client.get(API + "agenda/", {"fecha": self.dia.isoformat()})
        camila = next(e for e in r.data["especialistas"] if e["id"] == self.camila.pk)
        self.assertEqual(camila["ausencia"]["motivo"], "Licencia médica")
        celdas = {b["hora"]: next(c for c in b["celdas"] if c["especialista"] == self.camila.pk)
                  for b in r.data["bloques"]}
        self.assertEqual(celdas["15:00"]["bloqueo"]["tipo"], "AUSENTE")
        self.assertEqual(celdas["10:00"]["estado"], "OCUPADO")       # su reserva sigue visible
        self.assertEqual([x["id"] for x in r.data["por_avisar"]], [reserva.pk])
        fernanda = next(e for e in r.data["especialistas"] if e["id"] == self.fernanda.pk)
        self.assertIsNone(fernanda["ausencia"])

    def test_no_se_le_agenda_ese_dia(self):
        self.marcar_falta()
        r = self.client.post(API + "reservas/", self.datos_reserva(inicio=manana(15)), format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("falta", str(r.data["inicio"]))
        otra = self.client.post(API + "reservas/", self.datos_reserva(especialista=self.fernanda, inicio=manana(15)),
                                format="json")
        self.assertEqual(otra.status_code, 201, otra.data)

    def test_sus_reservas_se_pueden_suspender_o_mover_a_otro_dia(self):
        a = self.reservar(self.camila, manana(10))
        b = self.reservar(self.camila, manana(12))
        self.marcar_falta()
        r = self.client.post(f"{API}reservas/{a.pk}/estado/", {"estado": "CANCELADA", "motivo": "Especialista con licencia"},
                             format="json")
        self.assertEqual(r.status_code, 200, r.data)
        mismo_dia = self.client.post(f"{API}reservas/{b.pk}/reprogramar/", {"inicio": iso(manana(16))}, format="json")
        self.assertEqual(mismo_dia.status_code, 400)
        otro_dia = self.client.post(f"{API}reservas/{b.pk}/reprogramar/",
                                    {"inicio": iso(manana(16) + timedelta(days=1))}, format="json")
        self.assertEqual(otro_dia.status_code, 200, otro_dia.data)

    def test_quitar_la_falta_libera_el_dia(self):
        falta_id = self.marcar_falta().data["id"]
        self.assertEqual(self.client.delete(f"{RUTA}{falta_id}/").status_code, 204)
        r = self.client.post(API + "reservas/", self.datos_reserva(inicio=manana(15)), format="json")
        self.assertEqual(r.status_code, 201, r.data)

    def test_validaciones(self):
        self.assertEqual(self.marcar_falta().status_code, 201)
        repetida = self.marcar_falta()
        self.assertEqual(repetida.status_code, 400)
        self.assertIn("Ya tiene una falta", str(repetida.data["fecha"]))
        pasada = self.marcar_falta(fecha=timezone.localdate() - timedelta(days=1))
        self.assertIn("ya pasó", str(pasada.data["fecha"]))
        otro_local = self.marcar_falta(especialista=self.liz)
        self.assertIn("otro local", str(otro_local.data["especialista"]))
        no_es_especialista = self.marcar_falta(especialista=self.rocio)
        self.assertEqual(no_es_especialista.status_code, 400)

    def test_recepcion_solo_ve_su_local_y_la_especialista_no_entra(self):
        AusenciaEspecialista.objects.create(especialista=self.liz, fecha=self.dia)
        self.marcar_falta()
        self.assertEqual(len(self.client.get(RUTA).data), 1)
        self.como(self.admin)
        self.assertEqual(len(self.client.get(RUTA, {"fecha": self.dia.isoformat()}).data), 2)
        self.como(self.camila)
        self.assertEqual(self.client.get(RUTA).status_code, 403)

    def test_mi_agenda_muestra_el_dia_ausente(self):
        self.marcar_falta()
        self.como(self.camila)
        r = self.client.get(API + "mi-agenda/", {"fecha": self.dia.isoformat()})
        self.assertEqual(r.data["ausencia"], {"motivo": "Licencia médica"})
        self.assertEqual({t["tipo"] for t in r.data["tramos"]}, {"AUSENTE"})

    def test_hoy_tambien_se_puede_marcar(self):
        r = self.marcar_falta(fecha=timezone.localdate())
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(Reserva.objects.count(), 0)
