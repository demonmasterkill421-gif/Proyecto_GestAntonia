"""Detalle de rendimiento individual, sin tablas nuevas ni cambios de datos."""
from collections import Counter, defaultdict
from datetime import timedelta

from django.utils import timezone

from asistencia.models import RegistroDeAsistencia
from ventas.models import DetalleVenta, RegistroDeVenta
from . import cache
from .datos import ErrorReporte, construir_reporte


def construir_detalle_trabajador(local, desde, hasta, trabajador_id):
    # Reutiliza el resumen para conservar exactamente el mismo alcance y los mismos totales.
    resumen = cache.obtener('resumen', local, desde, hasta,
                             lambda: construir_reporte(local, desde, hasta))
    trabajador = next((t for t in resumen['trabajadores'] if t['id'] == trabajador_id), None)
    if trabajador is None:
        raise ErrorReporte('El trabajador no pertenece al reporte seleccionado.', 404)

    por_dia = defaultdict(lambda: {'ganancias': 0, 'servicios': 0, 'comision': 0})
    servicios = Counter()
    lineas = DetalleVenta.objects.filter(
        trabajador_id=trabajador_id, venta__local=local,
        venta__estado=RegistroDeVenta.Estado.CONFIRMADA,
        venta__fecha__date__range=(desde, hasta),
    ).select_related('venta', 'trabajador', 'item__servicio', 'item__producto')
    for d in lineas:
        fecha = timezone.localtime(d.venta.fecha).date().isoformat()
        fila = por_dia[fecha]
        fila['ganancias'] += d.subtotal_con_descuento
        fila['comision'] += d.comision
        if d.item.es_servicio:
            fila['servicios'] += d.cantidad
            servicios[d.nombre_visible] += d.cantidad
    diarias = []
    for i in range((hasta - desde).days + 1):
        fecha = (desde + timedelta(days=i)).isoformat()
        diarias.append({'fecha': fecha, **por_dia[fecha]})

    def iso(valor):
        return timezone.localtime(valor).isoformat() if valor else None

    asistencias = []
    for a in RegistroDeAsistencia.objects.filter(
        trabajador_id=trabajador_id, local=local, fecha__range=(desde, hasta)
    ).order_by('fecha'):
        asistencias.append({'fecha': a.fecha.isoformat(), 'entrada': iso(a.hora_entrada),
                            'inicioColacion': iso(a.inicio_colacion), 'finColacion': iso(a.fin_colacion),
                            'salida': iso(a.hora_salida), 'horas': a.horas_trabajadas if a.hora_entrada and a.hora_salida else None,
                            'estado': a.get_estado_display()})
    mayor = max(servicios.values(), default=0)
    lideres = [{'nombre': nombre, 'cantidad': cantidad} for nombre, cantidad in sorted(servicios.items()) if cantidad == mayor]
    return {'trabajador': trabajador, 'sucursal': resumen['sucursal'], 'periodo': resumen['periodo'],
            'gananciasDiarias': diarias, 'serviciosMasRealizados': lideres, 'asistencias': asistencias}
