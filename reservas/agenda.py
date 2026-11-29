"""Agenda del día como datos (para la API, 2.17 · Edson).

Arma la misma grilla que la pantalla Django de views.agenda_del_dia: una columna por especialista
del local y una fila por bloque de 30 minutos entre APERTURA y CIERRE, ampliada si hay reservas
fuera de ese horario. Usa las mismas constantes y el mismo redondeo de views.py, así que si cambia
el horario de atención allá, cambia también en la API.

Cada celda libre puede venir bloqueada por el horario de la especialista (desayuno o fuera de
horario) o, solo hoy, por su asistencia (en colación o ya se retiró): ver reservas/horarios.py.
"""
from datetime import datetime

from django.db.models import Q
from django.utils import timezone

from usuarios.models import Usuario

from .horarios import asistencia_de_hoy, tramos_bloqueados
from .models import HorarioEspecialista, Reserva
from .views import APERTURA, BLOQUE, CIERRE, _media_hora_anterior


def armar_agenda(local, fecha):
    """Devuelve (especialistas, bloques).

    Cada bloque: {"inicio", "fin", "celdas": [(especialista, reserva|None, bloqueo|None)]}, donde
    bloqueo es DESAYUNO, FUERA_HORARIO, EN_COLACION o SE_RETIRO (solo en celdas sin reserva).
    """
    reservas = list(
        Reserva.objects.filter(local=local, inicio__date=fecha)
        .exclude(estado__in=Reserva.LIBERAN_HORARIO)
        .select_related("cliente", "especialista", "servicio")
        .prefetch_related("lineas_adicionales__servicio")
    )
    # Activas, más las inactivas que tengan reservas ese día (para no esconder una reserva).
    con_reservas = {r.especialista_id for r in reservas}
    especialistas = list(
        Usuario.objects.filter(rol=Usuario.Rol.TRABAJADOR, local=local)
        .filter(Q(is_active=True) | Q(pk__in=con_reservas))
        .order_by("first_name")
    )
    # Horario y asistencia de hoy, precargados (una consulta para todas las especialistas)
    horarios = {h.especialista_id: h for h in HorarioEspecialista.objects.filter(especialista__in=especialistas)}
    tramos = {}
    for esp in especialistas:
        esp._horario_cache = horarios.get(esp.pk)
        esp._asistencia_cache = asistencia_de_hoy(esp, fecha)
        tramos[esp.pk] = tramos_bloqueados(esp, fecha)

    hora = timezone.make_aware(datetime.combine(fecha, APERTURA))
    limite = timezone.make_aware(datetime.combine(fecha, CIERRE)) + BLOQUE
    if reservas:
        hora = min(hora, _media_hora_anterior(timezone.localtime(reservas[0].inicio)))
        limite = max(limite, max(timezone.localtime(r.fin) for r in reservas))

    bloques = []
    while hora < limite:
        fin = hora + BLOQUE
        celdas = []
        for esp in especialistas:
            reserva = next((r for r in reservas
                            if r.especialista_id == esp.pk and r.inicio < fin and r.fin > hora), None)
            bloqueo = None if reserva else next(
                (tipo for t_inicio, t_fin, tipo in tramos[esp.pk] if t_inicio < fin and t_fin > hora), None)
            celdas.append((esp, reserva, bloqueo))
        bloques.append({"inicio": hora, "fin": fin, "celdas": celdas})
        hora = fin
    return especialistas, bloques
