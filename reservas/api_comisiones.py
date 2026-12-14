"""API de Comisiones (P-07 · RF-15 · HU-06). Solo la administradora.

GET /api/reservas/comisiones/?desde=AAAA-MM-DD&hasta=AAAA-MM-DD&local=1        datos para la pantalla
GET /api/reservas/comisiones/excel/?desde=...&hasta=...&local=...               el mismo contenido en Excel
"""
from django.http import HttpResponse
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .excel_comisiones import construir_excel_comisiones
from .permissions import EsAdministrador
from .reporte_comisiones import ErrorComisiones, construir_comisiones, leer_filtros


class _BaseComisiones(APIView):
    permission_classes = [IsAuthenticated, EsAdministrador]

    def _datos(self, request):
        try:
            return construir_comisiones(*leer_filtros(request.query_params))
        except ErrorComisiones as e:
            return Response({"detail": e.mensaje}, status=e.codigo)


class ComisionesView(_BaseComisiones):
    def get(self, request):
        datos = self._datos(request)
        return datos if isinstance(datos, Response) else Response(datos)


class ComisionesExcelView(_BaseComisiones):
    def get(self, request):
        datos = self._datos(request)
        if isinstance(datos, Response):
            return datos
        local = datos["local"]["nombre"] if datos["local"] else "Todos los locales"
        nombre = "".join(c if c.isalnum() else "_" for c in local).strip("_")
        periodo = datos["periodo"]
        respuesta = HttpResponse(
            construir_excel_comisiones(datos),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        respuesta["Content-Disposition"] = (
            f'attachment; filename="Comisiones_{nombre}_{periodo["desde"]}_al_{periodo["hasta"]}.xlsx"')
        return respuesta
