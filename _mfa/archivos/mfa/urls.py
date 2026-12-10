from django.urls import path

from .api import (
    ActivarMFAView,
    ConfigurarMFAView,
    DesactivarMFAView,
    EstadoMFAView,
    VerificarMFAView,
)

urlpatterns = [
    path("estado/", EstadoMFAView.as_view()),
    path("configurar/", ConfigurarMFAView.as_view()),
    path("activar/", ActivarMFAView.as_view()),
    path("desactivar/", DesactivarMFAView.as_view()),
    path("verificar/", VerificarMFAView.as_view()),
]
