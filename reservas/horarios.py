"""Horario de trabajo y asistencia de hoy: cuándo no se puede agendar a una especialista (Edson).

Tres fuentes, combinadas:
  0. Falta (AusenciaEspecialista): si la especialista falta ese día, el día completo queda bloqueado.
  1. Horario planificado (HorarioEspecialista): inicio, término y desayuno, igual todos los días.
     Sirve para cualquier fecha, también las futuras.
  2. Asistencia de HOY (app asistencia, solo lectura): si la especialista está en colación ahora,
     se bloquea hasta el próximo bloque de 30 minutos; si ya marcó salida, el resto del día.
     Para días futuros no hay marcas, así que solo rige el horario planificado.

Lo usan Reserva.clean() (no deja guardar), la agenda (pinta los bloques) y las sugerencias de horario.
"""
from datetime import datetime, timedelta

from django.utils import timezone

BLOQUE = timedelta(minutes=30)

# Textos cortos para la agenda
DESAYUNO = "DESAYUNO"
FUERA_HORARIO = "FUERA_HORARIO"
EN_COLACION = "EN_COLACION"
SE_RETIRO = "SE_RETIRO"
AUSENTE = "AUSENTE"
TEXTOS = {DESAYUNO: "Desayuno", FUERA_HORARIO: "Fuera de horario", EN_COLACION: "En colación",
          SE_RETIRO: "Se retiró", AUSENTE: "Ausente"}


def _horario(especialista):
    """Horario de la especialista. La agenda lo deja precargado en _horario_cache (una consulta por día)."""
    from .models import HorarioEspecialista
    if hasattr(especialista, "_horario_cache"):
        return especialista._horario_cache
    return HorarioEspecialista.objects.filter(especialista=especialista).first()


def ausencia_del_dia(especialista, dia):
    """Falta registrada de la especialista ese día, o None. La agenda la deja precargada en _ausencias_cache."""
    if hasattr(especialista, "_ausencias_cache"):
        return especialista._ausencias_cache.get(dia)
    from .models import AusenciaEspecialista
    return AusenciaEspecialista.objects.filter(especialista=especialista, fecha=dia).first()


def _a_fecha(dia, hora):
    return timezone.make_aware(datetime.combine(dia, hora))


def _bloque_siguiente(momento):
    """Primer múltiplo de 30 minutos posterior a 'momento' (en hora de Chile)."""
    local = timezone.localtime(momento)
    base = local.replace(minute=0, second=0, microsecond=0)
    while base <= local:
        base += BLOQUE
    return base


def _bloque_anterior(momento):
    local = timezone.localtime(momento)
    return local.replace(minute=0 if local.minute < 30 else 30, second=0, microsecond=0)


def asistencia_de_hoy(especialista, dia=None):
    """Registro de asistencia de hoy de la especialista, o None (solo lectura de la app asistencia)."""
    hoy = timezone.localdate()
    if dia is not None and dia != hoy:
        return None
    if hasattr(especialista, "_asistencia_cache"):
        return especialista._asistencia_cache
    from asistencia.models import RegistroDeAsistencia
    return RegistroDeAsistencia.objects.filter(trabajador=especialista, fecha=hoy).first()


def tramos_bloqueados(especialista, dia, con_asistencia=True):
    """Lista de (inicio, fin, tipo) en que no se puede agendar a la especialista ese día."""
    if ausencia_del_dia(especialista, dia):
        # Falta: todo el día es un solo tramo bloqueado (el horario y la asistencia ya no importan)
        return [(_a_fecha(dia, datetime.min.time()), _a_fecha(dia, datetime.max.time()), AUSENTE)]
    tramos = []
    h = _horario(especialista)
    if h:
        tramos.append((_a_fecha(dia, datetime.min.time()), _a_fecha(dia, h.hora_inicio), FUERA_HORARIO))
        tramos.append((_a_fecha(dia, h.hora_termino), _a_fecha(dia, datetime.max.time()), FUERA_HORARIO))
        if h.desayuno_inicio and h.desayuno_fin:
            tramos.append((_a_fecha(dia, h.desayuno_inicio), _a_fecha(dia, h.desayuno_fin), DESAYUNO))
    registro = asistencia_de_hoy(especialista, dia) if con_asistencia else None
    if registro:
        if registro.hora_salida:
            tramos.append((registro.hora_salida, _a_fecha(dia, datetime.max.time()), SE_RETIRO))
        elif registro.inicio_colacion and not registro.fin_colacion:
            # Está en colación: no se sabe cuándo vuelve, así que se bloquea hasta el próximo bloque.
            tramos.append((_bloque_anterior(registro.inicio_colacion),
                           _bloque_siguiente(timezone.now()), EN_COLACION))
    return tramos


def tipo_bloqueo(especialista, inicio, fin, con_asistencia=True):
    """Tipo del primer tramo bloqueado que se cruza con [inicio, fin), o None si está libre."""
    dia = timezone.localtime(inicio).date()
    for t_inicio, t_fin, tipo in tramos_bloqueados(especialista, dia, con_asistencia):
        if t_inicio < fin and t_fin > inicio:
            return tipo
    return None


def motivo_bloqueo(especialista, inicio, fin, con_asistencia=True):
    """Mensaje para la recepcionista si no se puede agendar en [inicio, fin); None si se puede."""
    tipo = tipo_bloqueo(especialista, inicio, fin, con_asistencia)
    if tipo is None:
        return None
    nombre = especialista.first_name or especialista.get_full_name() or "La especialista"
    if tipo == AUSENTE:
        dia = timezone.localtime(inicio).date()
        return f"{nombre} tiene registrada una falta el {dia:%d/%m}. Elige otra especialista u otro día."
    h = _horario(especialista)
    if tipo == DESAYUNO:
        return (f"{nombre} está en desayuno de {h.desayuno_inicio:%H:%M} a {h.desayuno_fin:%H:%M}. "
                "Elige otro horario.")
    if tipo == FUERA_HORARIO:
        return f"Fuera del horario de {nombre} ({h.hora_inicio:%H:%M} a {h.hora_termino:%H:%M})."
    registro = asistencia_de_hoy(especialista)
    if tipo == EN_COLACION:
        return (f"{nombre} está en colación desde las "
                f"{timezone.localtime(registro.inicio_colacion):%H:%M} (según su asistencia de hoy).")
    return f"{nombre} ya marcó su salida hoy a las {timezone.localtime(registro.hora_salida):%H:%M}."


def estado_de_hoy(especialista):
    """Estado de asistencia de hoy para mostrar en la agenda, o None si no aplica."""
    registro = asistencia_de_hoy(especialista)
    if registro is None:
        return {"tipo": "SIN_ENTRADA", "texto": "Sin marcar entrada"}
    hora = lambda d: timezone.localtime(d).strftime("%H:%M")
    if registro.hora_salida:
        return {"tipo": SE_RETIRO, "texto": f"Se retiró {hora(registro.hora_salida)}"}
    if registro.inicio_colacion and not registro.fin_colacion:
        return {"tipo": EN_COLACION, "texto": f"En colación desde {hora(registro.inicio_colacion)}"}
    if registro.hora_entrada:
        return {"tipo": "EN_JORNADA", "texto": f"Llegó {hora(registro.hora_entrada)}"}
    return {"tipo": "SIN_ENTRADA", "texto": "Sin marcar entrada"}
