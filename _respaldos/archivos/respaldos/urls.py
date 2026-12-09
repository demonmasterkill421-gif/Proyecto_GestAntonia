from django.urls import path

from .api import RespaldosView, RestaurarView

urlpatterns = [
    path("", RespaldosView.as_view()),
    path("restaurar/", RestaurarView.as_view()),
]
