"""Pantalla de Comisiones (P-07 · RF-15 · HU-06 · Edson).

No calcula nada nuevo: usa lo que ya guarda Ventas en cada línea (DetalleVenta.porcentaje_comision y
comision_por_servicio) y las mismas propiedades que Reportes (subtotal_con_descuento, porcentaje_aplicado
y comision). Así los montos de esta pantalla son exactamente los mismos que los de Reportes.

- Solo ventas CONFIRMADAS (las anuladas y los borradores no generan comisión).
- El % es el guardado al registrar la venta: si después se cambia en Especialistas, lo pagado no cambia.
- «Comisión base»: la línea no tenía % para ese servicio y se usó el % general de la especialista.
"""
from collections import defaultdict
from datetime import date

from django.utils import timezone

from locales.models import Local
from reportes.datos import _nombre, _texto_pct
from ventas.models import DetalleVenta, RegistroDeVenta

DIAS_MAXIMOS = 366   # hasta un año: la dueña puede revisar un mes, un trimestre o el año completo


class ErrorComisiones(Exception):
    def __init__(self, mensaje, codigo=400):
        super().__init__(mensaje)
        self.mensaje, self.codigo = mensaje, codigo


def _fecha(valor):
    try:
        return date.fromisoformat(valor)
    except (TypeError, ValueError):
        return None


def leer_filtros(params):
    """desde y hasta (por defecto, el mes actual en hora de Chile) y local (vacío = todos).
    Devuelve (desde, hasta, local o None) o lanza ErrorComisiones."""
    hoy = timezone.localdate()
    for campo in ("desde", "hasta"):
        if params.get(campo) and _fecha(params[campo]) is None:
            raise ErrorComisiones(f"Fecha '{campo}' inválida (use AAAA-MM-DD).")
    desde = _fecha(params.get("desde")) or hoy.replace(day=1)
    hasta = _fecha(params.get("hasta")) or hoy
    if hasta < desde:
        raise ErrorComisiones("La fecha final no puede ser anterior a la inicial.")
    if (hasta - desde).days > DIAS_MAXIMOS - 1:
        raise ErrorComisiones(f"Seleccione un período de hasta {DIAS_MAXIMOS} días.")
    local = None
    valor = params.get("local")
    if valor:
        if not str(valor).isdecimal():
            raise ErrorComisiones("Local inválido.")
        local = Local.objects.filter(pk=int(valor)).first()
        if local is None:
            raise ErrorComisiones("El local seleccionado no existe.", 404)
    return desde, hasta, local


def construir_comisiones(desde, hasta, local=None):
    """Comisiones del período: una fila por especialista con su detalle línea a línea y el total general."""
    lineas = (DetalleVenta.objects
              .filter(venta__estado=RegistroDeVenta.Estado.CONFIRMADA,
                      venta__fecha__date__range=(desde, hasta), trabajador__isnull=False)
              .select_related("venta__local", "trabajador__local", "item__servicio")
              .order_by("venta__fecha", "pk"))
    if local is not None:
        lineas = lineas.filter(venta__local=local)

    por_especialista = defaultdict(lambda: {"servicios": 0, "ventas": 0, "comision": 0, "lineasBase": 0,
                                            "detalle": []})
    trabajadoras = {}
    for d in lineas:
        t = d.trabajador
        trabajadoras[t.pk] = t
        fila = por_especialista[t.pk]
        base = d.subtotal_con_descuento          # lo mismo que Reportes llama «ventas»
        comision = d.comision
        usa_base = not d.comision_por_servicio
        fila["servicios"] += d.cantidad if d.item.es_servicio else 0
        fila["ventas"] += base
        fila["comision"] += comision
        fila["lineasBase"] += 1 if usa_base else 0
        fila["detalle"].append({
            "fecha": timezone.localtime(d.venta.fecha).isoformat(),
            "folio": d.venta.folio,
            "local": d.venta.local.nombre,
            "servicio": d.nombre_visible,
            "cantidad": d.cantidad,
            "montoBase": base,
            "porcentaje": float(d.porcentaje_aplicado),
            "porcentajeTexto": _texto_pct(d.porcentaje_aplicado),
            "comision": comision,
            "comisionBase": usa_base,
        })

    especialistas = []
    for tid, datos in por_especialista.items():
        t = trabajadoras[tid]
        especialistas.append({
            "id": tid,
            "nombre": _nombre(t),
            "local": t.local.nombre if t.local_id else "Sin local",
            "activa": t.is_active,
            "servicios": datos["servicios"],
            "ventas": datos["ventas"],
            "comision": datos["comision"],
            "lineasBase": datos["lineasBase"],
            "detalle": datos["detalle"],
        })
    especialistas.sort(key=lambda e: (-e["comision"], e["nombre"].lower()))

    return {
        "periodo": {"desde": desde.isoformat(), "hasta": hasta.isoformat()},
        "local": {"id": local.pk, "nombre": local.nombre} if local else None,
        "especialistas": especialistas,
        "total": {
            "servicios": sum(e["servicios"] for e in especialistas),
            "ventas": sum(e["ventas"] for e in especialistas),
            "comision": sum(e["comision"] for e in especialistas),
            "lineasBase": sum(e["lineasBase"] for e in especialistas),
        },
    }
