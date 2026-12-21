"""API de Comisiones (P-07 · RF-15 · HU-06). Solo la administradora.

GET /api/reservas/comisiones/?desde=AAAA-MM-DD&hasta=AAAA-MM-DD&local=1        datos para la pantalla
GET /api/reservas/comisiones/excel/?desde=...&hasta=...&local=...               el mismo contenido en Excel
GET /api/reservas/comisiones/porcentajes/?servicio=<id>    % de cada especialista para ese servicio (aviso en Ventas)
"""
from django.http import HttpResponse
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .excel_comisiones import construir_excel_comisiones
from catalogo.models import Servicio
from usuarios.models import Usuario

from .models import EspecialistaServicio
from .permissions import EsAdministrador, EsRecepcionista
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


class PorcentajesServicioView(APIView):
    """Para el aviso de Registrar venta: qué % de comisión tendrá cada especialista en un servicio.

    configurado=False significa que la especialista no tiene un % para ese servicio en Especialistas
    y se usará su comisión base. Solo informa: la venta no se bloquea (la comisión base es el respaldo
    acordado). Recepcionista: especialistas activas de su local; administradora: todas o ?local=<id>.
    """
    permission_classes = [IsAuthenticated, EsRecepcionista]

    def get(self, request):
        valor = request.query_params.get("servicio", "")
        if not valor.isdecimal():
            return Response({"detail": "Indique el servicio."}, status=400)
        servicio = Servicio.objects.filter(pk=int(valor)).first()
        if servicio is None:
            return Response({"detail": "El servicio no existe."}, status=404)
        especialistas = Usuario.objects.filter(rol=Usuario.Rol.TRABAJADOR, is_active=True)
        if request.user.es_administrador:
            local = request.query_params.get("local", "")
            if local.isdecimal():
                especialistas = especialistas.filter(local_id=int(local))
        else:
            especialistas = especialistas.filter(local_id=request.user.local_id) if request.user.local_id \
                else especialistas.none()
        # Misma regla que porcentaje_comision() (lo que Ventas guarda al confirmar), pero con una sola
        # consulta para todas: el % del servicio si está asignado; si no, la comisión base.
        asignados = dict(EspecialistaServicio.objects.filter(servicio=servicio, especialista__in=especialistas)
                         .values_list("especialista_id", "porcentaje_comision"))
        porcentajes = []
        for e in especialistas:
            configurado = e.pk in asignados
            porcentaje = asignados[e.pk] if configurado else (e.porcentaje_comision or 0)
            porcentajes.append({"especialista": e.pk, "porcentaje": float(porcentaje), "configurado": configurado})
        return Response({"servicio": servicio.pk, "porcentajes": porcentajes})
