"""Horario de las especialistas (inicio, término y desayuno) y su asistencia de hoy (Edson)."""
from datetime import datetime, time, timedelta

from django.utils import timezone

from asistencia.models import RegistroDeAsistencia
from reservas.horarios import tramos_bloqueados
from reservas.models import HorarioEspecialista, Reserva

from .test_api import API, BaseAPI, iso, manana


def hoy(hora, minuto=0):
    return timezone.make_aware(datetime.combine(timezone.localdate(), time(hora, minuto)))


class HorarioTests(BaseAPI):
    def setUp(self):
        super().setUp()
        HorarioEspecialista.objects.create(especialista=self.camila, hora_inicio=time(9), hora_termino=time(18),
                                           desayuno_inicio=time(11), desayuno_fin=time(11, 30))
        self.como(self.paola)

    def reservar_api(self, inicio):
        return self.client.post(API + "reservas/", self.datos_reserva(inicio=inicio), format="json")

    def test_no_agenda_durante_el_desayuno_y_sugiere_otros_horarios(self):
        r = self.reservar_api(manana(10, 30))                       # 10:30 a 11:30 pisa el desayuno
        self.assertEqual(r.status_code, 400)
        self.assertIn("desayuno", str(r.data["inicio"]))
        sugeridas = [s[11:16] for s in r.data["sugerencias"]]
        self.assertTrue(sugeridas)
        self.assertNotIn("10:30", sugeridas)
        self.assertNotIn("11:00", sugeridas)

    def test_no_agenda_fuera_de_su_horario(self):
        for inicio in (manana(8, 30), manana(17, 30)):              # empieza antes / termina después
            r = self.reservar_api(inicio)
            self.assertEqual(r.status_code, 400)
            self.assertIn("Fuera del horario", str(r.data["inicio"]))

    def test_agenda_dentro_de_su_horario(self):
        self.assertEqual(self.reservar_api(manana(11, 30)).status_code, 201)

    def test_la_agenda_marca_desayuno_y_fuera_de_horario(self):
        r = self.client.get(API + "agenda/", {"fecha": manana(0).date().isoformat()})
        camila = next(e for e in r.data["especialistas"] if e["id"] == self.camila.pk)
        self.assertEqual(camila["horario"], "09:00 a 18:00 · desayuno 11:00 a 11:30")
        celdas = {b["hora"]: next(c for c in b["celdas"] if c["especialista"] == self.camila.pk)
                  for b in r.data["bloques"]}
        self.assertEqual(celdas["11:00"]["estado"], "BLOQUEADO")
        self.assertEqual(celdas["11:00"]["bloqueo"]["texto"], "Desayuno")
        self.assertEqual(celdas["18:00"]["bloqueo"]["tipo"], "FUERA_HORARIO")
        self.assertEqual(celdas["10:00"]["estado"], "LIBRE")

    def test_un_horario_nuevo_no_impide_cambiar_el_estado_de_una_reserva_antigua(self):
        reserva = self.reservar(self.camila, manana(11))            # creada sin pasar por clean()
        r = self.client.post(f"{API}reservas/{reserva.pk}/estado/", {"estado": "CONFIRMADA"}, format="json")
        self.assertEqual(r.status_code, 200, r.data)

    def test_no_reprograma_al_desayuno(self):
        reserva = self.reservar(self.camila, manana(14))
        r = self.client.post(f"{API}reservas/{reserva.pk}/reprogramar/", {"inicio": iso(manana(11))}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("desayuno", str(r.data["inicio"]))

    def test_sin_horario_se_agenda_como_antes(self):
        r = self.client.post(API + "reservas/", self.datos_reserva(especialista=self.fernanda, inicio=manana(8, 30)),
                             format="json")
        self.assertEqual(r.status_code, 201, r.data)


class HorarioEnEspecialistasTests(BaseAPI):
    def setUp(self):
        super().setUp()
        self.como(self.admin)

    def url(self):
        return f"{API}especialistas/{self.camila.pk}/"

    def test_guarda_edita_y_quita_el_horario(self):
        horario = {"hora_inicio": "09:00", "hora_termino": "18:00", "desayuno_inicio": "11:00", "desayuno_fin": "11:30"}
        r = self.client.patch(self.url(), {"nombre": "Camila", "apellido": "Soto", "cargo": "COSMETOLOGA",
                                           "horario": horario}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["horario"]["texto"], "09:00 a 18:00 · desayuno 11:00 a 11:30")
        r = self.client.patch(self.url(), {"horario": None}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertIsNone(r.data["horario"])
        self.assertFalse(HorarioEspecialista.objects.exists())

    def test_valida_las_horas(self):
        base = {"nombre": "Camila", "apellido": "Soto", "cargo": "COSMETOLOGA"}
        for horario in ({"hora_inicio": "18:00", "hora_termino": "09:00"},
                        {"hora_inicio": "09:00", "hora_termino": "18:00", "desayuno_inicio": "11:00"},
                        {"hora_inicio": "09:00", "hora_termino": "18:00", "desayuno_inicio": "19:00",
                         "desayuno_fin": "19:30"}):
            r = self.client.patch(self.url(), {**base, "horario": horario}, format="json")
            self.assertEqual(r.status_code, 400, horario)
            self.assertIn("horario", r.data)


class AsistenciaDeHoyTests(BaseAPI):
    def setUp(self):
        super().setUp()
        self.como(self.paola)

    def marcar(self, **campos):
        return RegistroDeAsistencia.objects.create(trabajador=self.camila, local=self.mall,
                                                   fecha=timezone.localdate(), **campos)

    def test_si_ya_marco_salida_no_se_le_agenda_despues(self):
        ahora = timezone.now()
        self.marcar(hora_entrada=ahora - timedelta(hours=3), hora_salida=ahora - timedelta(minutes=1),
                    estado=RegistroDeAsistencia.Estado.COMPLETA)
        inicio = (ahora + timedelta(hours=1)).replace(second=0, microsecond=0)
        if timezone.localtime(inicio).date() != timezone.localdate():
            self.skipTest("Muy cerca de la medianoche para probar el resto del día.")
        r = self.client.post(API + "reservas/", self.datos_reserva(inicio=inicio), format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("salida", str(r.data["inicio"]))

    def test_en_colacion_bloquea_el_bloque_actual_y_lo_muestra(self):
        ahora = timezone.now()
        self.marcar(hora_entrada=ahora - timedelta(hours=2), inicio_colacion=ahora - timedelta(minutes=5),
                    estado=RegistroDeAsistencia.Estado.EN_COLACION)
        inicio_colacion = timezone.localtime(ahora - timedelta(minutes=5))
        if inicio_colacion.date() != timezone.localdate():
            self.skipTest("Muy cerca de la medianoche para probar la colación de hoy.")
        # El tramo bloqueado existe a cualquier hora del día
        tipos = {tipo for _, _, tipo in tramos_bloqueados(self.camila, timezone.localdate())}
        self.assertIn("EN_COLACION", tipos)
        r = self.client.get(API + "agenda/")
        camila = next(e for e in r.data["especialistas"] if e["id"] == self.camila.pk)
        self.assertEqual(camila["asistencia"]["tipo"], "EN_COLACION")
        # La grilla solo dibuja el horario de atención (9:00 a 20:30): si el bloque actual cae
        # dentro, la celda debe verse bloqueada por la colación
        bloque = f"{inicio_colacion.hour:02d}:{0 if inicio_colacion.minute < 30 else 30:02d}"
        celdas = {b["hora"]: next(c for c in b["celdas"] if c["especialista"] == self.camila.pk)
                  for b in r.data["bloques"]}
        if bloque in celdas:
            self.assertEqual(celdas[bloque]["bloqueo"]["tipo"], "EN_COLACION")

    def test_la_asistencia_de_hoy_no_afecta_otros_dias(self):
        ahora = timezone.now()
        self.marcar(hora_entrada=ahora - timedelta(hours=3), hora_salida=ahora - timedelta(minutes=1),
                    estado=RegistroDeAsistencia.Estado.COMPLETA)
        self.assertEqual(self.client.post(API + "reservas/", self.datos_reserva(inicio=manana(19)),
                                          format="json").status_code, 201)
        r = self.client.get(API + "agenda/", {"fecha": manana(0).date().isoformat()})
        self.assertIsNone(r.data["especialistas"][0]["asistencia"])
