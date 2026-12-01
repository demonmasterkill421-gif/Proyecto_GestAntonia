"""python manage.py cargar_demo_reservas [--fecha AAAA-MM-DD] [--simular-colacion]

Deja lista la demostración del módulo Reservas:

1. Ejecuta cargar_datos_demo (locales, cuentas, servicios y productos del repositorio común).
2. Agrega lo que Reservas necesita para mostrarse: una segunda especialista en el Local Mall,
   una recepcionista en el Local Centro 1 y cinco clientes de prueba.
3. Les asigna un horario de trabajo con desayuno (la agenda bloquea esos bloques).
4. Crea las reservas del día indicado (hoy, si no se indica) y una del día siguiente con dos servicios.
5. Con --simular-colacion, deja a Fernanda «en colación» desde hace 5 minutos según su asistencia
   de hoy, para mostrar que la agenda la bloquea en el bloque actual.

Se puede ejecutar las veces que quiera: cada vez borra las reservas de los clientes de prueba y las
vuelve a crear, así la demo parte siempre igual. No toca reservas de otros clientes.
"""
from datetime import date, datetime, time, timedelta

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from catalogo.models import Servicio
from locales.models import Local
from asistencia.models import RegistroDeAsistencia
from reservas.models import Cliente, EspecialistaServicio, HorarioEspecialista, Reserva
from usuarios.management.commands.cargar_datos_demo import CLAVE_DEMO
from usuarios.models import Usuario

CLIENTES_DEMO = [
    ("Valentina Muñoz", "911111111"),
    ("Matías Rojas", "922222222"),
    ("Javiera Soto", "933333333"),
    ("Carolina Díaz", "944444444"),
    ("Benjamín Pérez", "955555555"),
]

# (día: 0 = fecha de la demo, 1 = día siguiente), hora, minuto, especialista, servicio, teléfono del cliente
RESERVAS_DEMO = [
    (0, 10, 0, "fernanda@gestantonia.cl", "Manicura", "911111111"),
    (0, 11, 0, "fernanda@gestantonia.cl", "Esmaltado permanente", "922222222"),   # seguida de la anterior
    (0, 17, 0, "fernanda@gestantonia.cl", "Diseño de uñas N°1", "933333333"),     # 17:00 a 18:30, para el tope
    (0, 10, 30, "camila@gestantonia.cl", "Lifting de pestañas", "933333333"),
    (0, 16, 0, "camila@gestantonia.cl", "Lifting de pestañas", "955555555"),      # se cancela
    (0, 12, 0, "liz@gestantonia.cl", "Depilación de rostro", "944444444"),        # otro local
    (1, 15, 0, "fernanda@gestantonia.cl", ("Manicura", "Esmaltado permanente"), "944444444"),   # 2 servicios: 2 h
]
CANCELADA = ("camila@gestantonia.cl", 16, "El cliente avisó que no puede asistir.")

# Horario de cada especialista: inicio, término y desayuno (igual todos los días)
HORARIOS_DEMO = {
    "fernanda@gestantonia.cl": (time(9, 0), time(19, 0), time(12, 30), time(13, 0)),
    "camila@gestantonia.cl": (time(9, 30), time(18, 0), time(12, 0), time(12, 30)),
    "liz@gestantonia.cl": (time(10, 0), time(19, 0), time(13, 0), time(13, 30)),
}

# Servicios que realiza cada especialista y su % de comisión en cada uno (solo puede agendar esos servicios).
SERVICIOS_DEMO = {
    "fernanda@gestantonia.cl": [("Manicura", 10), ("Esmaltado permanente", 10), ("Diseño de uñas N°1", 12)],
    "camila@gestantonia.cl": [("Lifting de pestañas", 15)],
    "liz@gestantonia.cl": [("Depilación de rostro", 12), ("Manicura", 8)],
}


class Command(BaseCommand):
    help = "Carga clientes y reservas de prueba para la demostración del módulo Reservas."

    def add_arguments(self, parser):
        parser.add_argument("--fecha", help="Día de la demo en formato AAAA-MM-DD (por defecto, hoy).")
        parser.add_argument("--simular-colacion", action="store_true",
                            help="Deja a Fernanda en colación desde hace 5 minutos (asistencia de hoy).")

    @transaction.atomic
    def handle(self, *args, **opts):
        try:
            fecha = date.fromisoformat(opts["fecha"]) if opts["fecha"] else timezone.localdate()
        except ValueError:
            raise CommandError("La fecha debe tener el formato AAAA-MM-DD, por ejemplo 2026-11-03.")

        call_command("cargar_datos_demo", stdout=self.stdout)
        mall = Local.objects.get(nombre="Local Mall Plaza Calama")
        centro1 = Local.objects.get(nombre="Local Centro 1")

        self._usuario("camila@gestantonia.cl", "Camila", "Soto", Usuario.Rol.TRABAJADOR, mall,
                      cargo=Usuario.Cargo.COSMETOLOGA, porcentaje_comision=10)
        self._usuario("rocio@gestantonia.cl", "Rocío", "Recepción", Usuario.Rol.RECEPCIONISTA, centro1)

        for correo, servicios in SERVICIOS_DEMO.items():
            especialista = Usuario.objects.get(email=correo)
            for nombre_servicio, porcentaje in servicios:
                EspecialistaServicio.objects.update_or_create(
                    especialista=especialista, servicio=Servicio.objects.get(nombre=nombre_servicio),
                    defaults={"porcentaje_comision": porcentaje})

        for correo, (inicio, termino, d_inicio, d_fin) in HORARIOS_DEMO.items():
            HorarioEspecialista.objects.update_or_create(
                especialista=Usuario.objects.get(email=correo),
                defaults={"hora_inicio": inicio, "hora_termino": termino,
                          "desayuno_inicio": d_inicio, "desayuno_fin": d_fin})

        clientes = {}
        for nombre, telefono in CLIENTES_DEMO:
            clientes[telefono] = Cliente.objects.update_or_create(
                telefono=telefono, defaults={"nombre": nombre, "consentimiento": True})[0]

        borradas, _ = Reserva.objects.filter(cliente__telefono__in=clientes).delete()

        for dia, hora, minuto, correo, servicios, telefono in RESERVAS_DEMO:
            especialista = Usuario.objects.get(email=correo)
            nombres = servicios if isinstance(servicios, tuple) else (servicios,)
            principal, *adicionales = [Servicio.objects.get(nombre=n) for n in nombres]
            reserva = Reserva(
                local=especialista.local,
                cliente=clientes[telefono],
                especialista=especialista,
                servicio=principal,
                inicio=timezone.make_aware(datetime.combine(fecha + timedelta(days=dia), time(hora, minuto))),
            )
            reserva._adicionales = adicionales
            reserva._sin_asistencia = True   # la demo no depende de si alguien ya marcó colación hoy
            reserva._permitir_pasado = True  # las reservas de hoy empiezan a las 10:00, aunque ya hayan pasado
            reserva.full_clean()   # pasa por las mismas reglas que el formulario (topes, local, horario)
            reserva.save()
            reserva.guardar_adicionales(adicionales)
            if (correo, hora) == CANCELADA[:2]:
                reserva.cancelar(CANCELADA[2])

        if opts["simular_colacion"]:
            fernanda = Usuario.objects.get(email="fernanda@gestantonia.cl")
            ahora = timezone.now()
            RegistroDeAsistencia.objects.update_or_create(
                trabajador=fernanda, fecha=timezone.localdate(),
                defaults={"local": fernanda.local, "hora_entrada": ahora - timedelta(hours=2),
                          "inicio_colacion": ahora - timedelta(minutes=5), "fin_colacion": None,
                          "hora_salida": None, "estado": RegistroDeAsistencia.Estado.EN_COLACION})
            self.stdout.write("Fernanda quedó en colación desde hace 5 minutos (asistencia de hoy).")

        self.stdout.write(self.style.SUCCESS(
            f"Demo de Reservas lista para el {fecha:%d-%m-%Y}: {len(clientes)} clientes y "
            f"{len(RESERVAS_DEMO)} reservas ({borradas} reservas de prueba anteriores reemplazadas).\n"
            f"Recepcionistas: paola@gestantonia.cl (Local Mall) y rocio@gestantonia.cl (Local Centro 1) · "
            f"clave {CLAVE_DEMO}"))

    @staticmethod
    def _usuario(correo, nombre, apellido, rol, local, **extra):
        u, creado = Usuario.objects.get_or_create(
            email=correo,
            defaults=dict(username=correo, first_name=nombre, last_name=apellido, rol=rol, local=local, **extra),
        )
        if creado:
            u.set_password(CLAVE_DEMO)
            u.save()
        return u
