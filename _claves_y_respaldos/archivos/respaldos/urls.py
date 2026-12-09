from django.urls import path

from .api import DescargarView, RespaldosView, RestaurarView

urlpatterns = [
    path("", RespaldosView.as_view()),
    path("restaurar/", RestaurarView.as_view()),
    path("<str:nombre>/descargar/", DescargarView.as_view()),
]
