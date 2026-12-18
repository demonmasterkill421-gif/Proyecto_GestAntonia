"""API de Reportes (CU-03): resumen para la pantalla y descargas en Excel y PDF.

Las cifras salen de reportes/datos.py, así la pantalla, el Excel y el PDF siempre coinciden.
"""
import logging

from django.http import HttpResponse
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from . import cache

from .datos import ErrorReporte, construir_reporte, leer_parametros

# Se conservan para quien los importaba desde aquí
from .datos import porcentaje_variacion  # noqa: F401

logger = logging.getLogger(__name__)
MENSAJE_ERROR = "No se pudo generar el reporte. Intenta nuevamente en unos minutos."


# ESTUDIO: clase padre compartida por los tres endpoints. Valida autenticación y rol.
class _BaseReporte(APIView):
    permission_classes = [IsAuthenticated]

    def _preparar(self, request):
        """Devuelve (local, desde, hasta) o una Response de error."""
        if not request.user.es_administrador:
            return Response({"detail": "Solo la administradora puede consultar reportes."},
                            status=status.HTTP_403_FORBIDDEN)
        try:
            # request.query_params contiene local_id, desde, hasta.
            return leer_parametros(request.query_params)
        except ErrorReporte as e:
            return Response({"detail": e.mensaje}, status=e.codigo)

    def _generar(self, funcion):
        """Ítem 2: un fallo inesperado responde siempre con el mismo formato JSON ({"detail": ...}),
        sin mostrar detalles internos, y queda registrado en el log del servidor para revisarlo."""
        try:
            return funcion()
        except Exception:
            logger.exception("Error al generar el reporte")
            return Response({"detail": MENSAJE_ERROR}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


def _nombre_archivo(local, desde, hasta, extension):
    nombre = "".join(c if c.isalnum() else "_" for c in local.nombre).strip("_")
    return f"Reporte_{nombre}_{desde.isoformat()}_al_{hasta.isoformat()}.{extension}"


class ResumenReportesView(_BaseReporte):
    """GET /api/reportes/resumen/?local_id=1&desde=YYYY-MM-DD&hasta=YYYY-MM-DD"""

    def get(self, request):
        datos = self._preparar(request)
        if isinstance(datos, Response):
            return datos
        local, desde, hasta = datos
        reporte = self._generar(lambda: cache.obtener("resumen", local, desde, hasta, lambda: construir_reporte(*datos)))
        return reporte if isinstance(reporte, Response) else Response(reporte)


class _BaseDescarga(_BaseReporte):
    # Mantiene el límite de descargas del equipo.
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "descargas_reportes"


class ExcelReportesView(_BaseDescarga):
    """GET /api/reportes/excel/?... · libro de Excel (.xlsx) con hojas de análisis y gráficos."""

    def get(self, request):
        datos = self._preparar(request)
        if isinstance(datos, Response):
            return datos
        from .excel import construir_excel_reporte

        local, desde, hasta = datos
        archivo = self._generar(lambda: cache.obtener(
            "excel", local, desde, hasta, lambda: construir_excel_reporte(construir_reporte(*datos, con_detalle=True))))
        if isinstance(archivo, Response):
            return archivo
        respuesta = HttpResponse(
            archivo,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        respuesta["Content-Disposition"] = f'attachment; filename="{_nombre_archivo(local, desde, hasta, "xlsx")}"'
        return respuesta


class PdfReportesView(_BaseDescarga):
    """GET /api/reportes/pdf/?... · el mismo reporte en PDF, listo para imprimir o enviar."""

    def get(self, request):
        datos = self._preparar(request)
        if isinstance(datos, Response):
            return datos
        from .pdf import construir_pdf_reporte

        local, desde, hasta = datos
        archivo = self._generar(lambda: cache.obtener("pdf-v2", local, desde, hasta, lambda: construir_pdf_reporte(
            cache.obtener("resumen", local, desde, hasta, lambda: construir_reporte(*datos)))))
        if isinstance(archivo, Response):
            return archivo
        respuesta = HttpResponse(archivo, content_type="application/pdf")
        respuesta["Content-Disposition"] = f'attachment; filename="{_nombre_archivo(local, desde, hasta, "pdf")}"'
        return respuesta



def _detalle_trabajador(local, desde, hasta, trabajador_id):
    from .trabajador import construir_detalle_trabajador
    # La clave incluye ID, local y fechas: nunca se mezcla información individual.
    return cache.obtener(f"trabajador-v1-{trabajador_id}", local, desde, hasta,
                         lambda: construir_detalle_trabajador(local, desde, hasta, trabajador_id))


class TrabajadorReportesView(_BaseReporte):
    def get(self, request, trabajador_id):
        datos = self._preparar(request)
        if isinstance(datos, Response):
            return datos
        try:
            return Response(_detalle_trabajador(*datos, trabajador_id))
        except ErrorReporte as e:
            return Response({"detail": e.mensaje}, status=e.codigo)


class PdfTrabajadorReportesView(_BaseDescarga):
    def get(self, request, trabajador_id):
        datos = self._preparar(request)
        if isinstance(datos, Response):
            return datos
        from .pdf_trabajador import construir_pdf_trabajador
        local, desde, hasta = datos
        try:
            detalle = _detalle_trabajador(*datos, trabajador_id)
        except ErrorReporte as e:
            return Response({"detail": e.mensaje}, status=e.codigo)
        archivo = cache.obtener(f"pdf-trabajador-v1-{trabajador_id}", local, desde, hasta,
                                 lambda: construir_pdf_trabajador(detalle))
        respuesta = HttpResponse(archivo, content_type="application/pdf")
        respuesta["Content-Disposition"] = f'attachment; filename="Reporte_Trabajador_{trabajador_id}_{desde}_{hasta}.pdf"'
        return respuesta
