"""Caché de reportes (hallazgo H-06 de las pruebas de rendimiento de la ES3).

Armar un reporte de 93 días recorre miles de líneas de venta (~1,5 s). Si varias personas piden el mismo
reporte, o se descarga el Excel justo después de ver la pantalla, se reutiliza el resultado en vez de
recalcularlo. Para no mostrar cifras viejas, cualquier cambio en ventas, asistencia, usuarios, locales o
servicios cambia la "versión" y todos los reportes guardados quedan obsoletos de inmediato.
La caché es la de settings.CACHES (archivos compartidos por los workers de Gunicorn).
"""
import time

from django.core.cache import cache
from django.db.models.signals import post_delete, post_save

CLAVE_VERSION = "reportes:version"
DURACION = 300  # segundos; además de la versión, nada queda guardado más de 5 minutos


def version():
    actual = cache.get(CLAVE_VERSION)
    if actual is None:
        actual = time.time_ns()
        cache.set(CLAVE_VERSION, actual, None)
    return actual


def invalidar(**kwargs):
    cache.set(CLAVE_VERSION, time.time_ns(), None)


def obtener(tipo, local, desde, hasta, construir):
    """Devuelve el valor guardado para (tipo, local, período) o lo construye con construir() y lo guarda."""
    clave = f"reportes:{version()}:{tipo}:{local.pk}:{desde.isoformat()}:{hasta.isoformat()}"
    valor = cache.get(clave)
    if valor is None:
        valor = construir()
        cache.set(clave, valor, DURACION)
    return valor


def conectar_senales():
    """Modelos que cambian las cifras de un reporte: al guardar o borrar cualquiera, se invalida todo."""
    from asistencia.models import RegistroDeAsistencia
    from catalogo.models import Item, Producto, Servicio
    from locales.models import Local
    from usuarios.models import Usuario
    from ventas.models import DetalleVenta, RegistroDeVenta

    for modelo in (RegistroDeVenta, DetalleVenta, RegistroDeAsistencia, Usuario, Local, Item, Servicio, Producto):
        post_save.connect(invalidar, sender=modelo, dispatch_uid=f"reportes-cache-save-{modelo.__name__}")
        post_delete.connect(invalidar, sender=modelo, dispatch_uid=f"reportes-cache-delete-{modelo.__name__}")
