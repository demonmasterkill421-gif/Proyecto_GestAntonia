# ESTUDIO: registra las 3 rutas del módulo. gestantonia/urls.py añade /api/reportes/.
from django.urls import path

from .views import (ExcelReportesView, PdfReportesView, ResumenReportesView,
                    TrabajadorReportesView, PdfTrabajadorReportesView)

urlpatterns = [
    path("resumen/", ResumenReportesView.as_view(), name="reportes-resumen"),
    path("excel/", ExcelReportesView.as_view(), name="reportes-excel"),
    path("pdf/", PdfReportesView.as_view(), name="reportes-pdf"),
    path("trabajadores/<int:trabajador_id>/", TrabajadorReportesView.as_view(), name="reportes-trabajador"),
    path("trabajadores/<int:trabajador_id>/pdf/", PdfTrabajadorReportesView.as_view(), name="reportes-trabajador-pdf"),
]
