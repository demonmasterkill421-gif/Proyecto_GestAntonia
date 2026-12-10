"""API de Reportes (CU-03): resumen para la pantalla y descargas en Excel y PDF.

Las cifras salen de reportes/datos.py, así la pantalla, el Excel y el PDF siempre coinciden.
"""
import logging

from django.http import HttpResponse
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from .datos import ErrorReporte, construir_reporte, leer_parametros

# Se conservan para quien los importaba desde aquí
from .datos import porcentaje_variacion  # noqa: F401

logger = logging.getLogger(__name__)
MENSAJE_ERROR = "No se pudo generar el reporte. Intenta nuevamente en unos minutos."


class LimiteDescargas(UserRateThrottle):
    """Ítem 2 (H02): generar un Excel o un PDF es la operación más pesada del módulo. Una persona
    no descarga 20 archivos por minuto; un script o un ataque sí, y saturaría el servidor.
    La tasa se define aquí para no modificar settings.py (archivo compartido del equipo)."""
    scope = "reportes_descarga"
    rate = "20/min"


class _BaseReporte(APIView):
    permission_classes = [IsAuthenticated]

    def _preparar(self, request):
        """Devuelve (local, desde, hasta) o una Response de error."""
        if not request.user.es_administrador:
            return Response({"detail": "Solo la administradora puede consultar reportes."},
                            status=status.HTTP_403_FORBIDDEN)
        try:
            return leer_parametros(request.query_params)
        except ErrorReporte as e:
            return Response({"detail": e.mensaje}, status=e.codigo)

    def _generar(self, funcion, *args, **kwargs):
        """Ítem 2: un fallo inesperado responde siempre con el mismo formato JSON ({"detail": ...}),
        sin mostrar detalles internos, y queda registrado en el log del servidor para revisarlo."""
        try:
            return funcion(*args, **kwargs)
        except Exception:
            logger.exception("Error al generar el reporte")
            return Response({"detail": MENSAJE_ERROR}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


def _nombre_archivo(reporte, extension):
    local = "".join(c if c.isalnum() else "_" for c in reporte["sucursal"]["name"]).strip("_")
    periodo = reporte["periodo"]
    return f"Reporte_{local}_{periodo['desde']}_al_{periodo['hasta']}.{extension}"


class ResumenReportesView(_BaseReporte):
    """GET /api/reportes/resumen/?local_id=1&desde=YYYY-MM-DD&hasta=YYYY-MM-DD"""

    def get(self, request):
        datos = self._preparar(request)
        if isinstance(datos, Response):
            return datos
        reporte = self._generar(construir_reporte, *datos)
        return reporte if isinstance(reporte, Response) else Response(reporte)


class ExcelReportesView(_BaseReporte):
    """GET /api/reportes/excel/?... · libro de Excel (.xlsx) con hojas de análisis y gráficos."""
    throttle_classes = [LimiteDescargas]

    def get(self, request):
        datos = self._preparar(request)
        if isinstance(datos, Response):
            return datos
        from .excel import construir_excel_reporte

        reporte = self._generar(construir_reporte, *datos, con_detalle=True)
        if isinstance(reporte, Response):
            return reporte
        archivo = self._generar(construir_excel_reporte, reporte)
        if isinstance(archivo, Response):
            return archivo
        respuesta = HttpResponse(
            archivo,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        respuesta["Content-Disposition"] = f'attachment; filename="{_nombre_archivo(reporte, "xlsx")}"'
        return respuesta


class PdfReportesView(_BaseReporte):
    """GET /api/reportes/pdf/?... · el mismo reporte en PDF, listo para imprimir o enviar."""
    throttle_classes = [LimiteDescargas]

    def get(self, request):
        datos = self._preparar(request)
        if isinstance(datos, Response):
            return datos
        from .pdf import construir_pdf_reporte

        reporte = self._generar(construir_reporte, *datos)
        if isinstance(reporte, Response):
            return reporte
        archivo = self._generar(construir_pdf_reporte, reporte)
        if isinstance(archivo, Response):
            return archivo
        respuesta = HttpResponse(archivo, content_type="application/pdf")
        respuesta["Content-Disposition"] = f'attachment; filename="{_nombre_archivo(reporte, "pdf")}"'
        return respuesta
