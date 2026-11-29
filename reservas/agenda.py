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
from .models import AusenciaEspecialista, HorarioEspecialista, Reserva
from .views import APERTURA, BLOQUE, CIERRE, _media_hora_anterior


def armar_agenda(local, fecha):
    """Devuelve (especialistas, bloques).

    Cada bloque: {"inicio", "fin", "celdas": [(especialista, reserva|None, bloqueo|None)]}, donde
    bloqueo es AUSENTE, DESAYUNO, FUERA_HORARIO, EN_COLACION o SE_RETIRO (solo en celdas sin reserva).
    Si la especialista falta ese día, sus reservas siguen en su columna para avisar a las clientas.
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
    faltas = {a.especialista_id: a for a in AusenciaEspecialista.objects.filter(especialista__in=especialistas,
                                                                                 fecha=fecha)}
    tramos = {}
    for esp in especialistas:
        esp._horario_cache = horarios.get(esp.pk)
        esp._ausencias_cache = {fecha: faltas[esp.pk]} if esp.pk in faltas else {}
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


def armar_mi_agenda(especialista, fecha):
    """Día de una especialista para «Mi agenda»: tramos seguidos en vez de celdas de 30 min.

    Recorre su jornada (su horario o, si no tiene, el horario de atención) en bloques de 30 min y junta
    los bloques seguidos que son iguales: una reserva de 2 h sale como un solo tramo, igual que un
    rato libre o el desayuno. Devuelve (reservas_del_dia, tramos); cada tramo es un dict con
    "tipo" (RESERVA, LIBRE o el tipo de bloqueo), "inicio", "fin" y, si es reserva, "reserva".
    """
    reservas = list(
        Reserva.objects.filter(especialista=especialista, inicio__date=fecha)
        .exclude(estado__in=Reserva.LIBERAN_HORARIO)
        .select_related("cliente", "servicio")
        .prefetch_related("lineas_adicionales__servicio")
        .order_by("inicio")
    )
    especialista._horario_cache = HorarioEspecialista.objects.filter(especialista=especialista).first()
    especialista._asistencia_cache = asistencia_de_hoy(especialista, fecha)
    bloqueados = tramos_bloqueados(especialista, fecha)

    # Jornada: su horario si lo tiene; si no, el horario de atención del local
    h = especialista._horario_cache
    desde, hasta = (h.hora_inicio, h.hora_termino) if h else (APERTURA, CIERRE)
    hora = timezone.make_aware(datetime.combine(fecha, desde))
    limite = timezone.make_aware(datetime.combine(fecha, hasta))
    if h is None:
        limite += BLOQUE                   # el último bloque de atención es el de las 20:00
    if reservas:                           # una reserva fuera de su jornada también se muestra
        hora = min(hora, _media_hora_anterior(timezone.localtime(reservas[0].inicio)))
        limite = max(limite, max(timezone.localtime(r.fin) for r in reservas))

    tramos = []
    while hora < limite:
        fin = hora + BLOQUE
        reserva = next((r for r in reservas if r.inicio < fin and r.fin > hora), None)
        if reserva:
            tipo = "RESERVA"
        else:
            tipo = next((t for t_ini, t_fin, t in bloqueados if t_ini < fin and t_fin > hora), "LIBRE")
        anterior = tramos[-1] if tramos else None
        if anterior and anterior["tipo"] == tipo and anterior.get("reserva") is reserva:
            anterior["fin"] = fin          # mismo tramo: se alarga
        else:
            tramos.append({"tipo": tipo, "inicio": hora, "fin": fin, "reserva": reserva})
        hora = fin

    for t in tramos:                       # la reserva muestra su hora real, no la del bloque
        if t["reserva"]:
            t["inicio"], t["fin"] = t["reserva"].inicio, t["reserva"].fin
    return reservas, tramos
