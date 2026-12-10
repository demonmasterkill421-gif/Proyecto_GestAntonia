from django.contrib import admin
from django.urls import include, path
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from usuarios.api import LoginView, LogoutView, MeView
from usuarios.instalacion import InstalacionView

admin.site.site_header = "GestAntonia · Administración"
admin.site.site_title = "GestAntonia"
admin.site.index_title = "Gestión de Estética Antonia"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("reservas/", include("reservas.urls")), #Equipo 4
    path("", include("usuarios.urls")),

    path("api/login/", LoginView.as_view()), #Invoca la clase LoginView y la transforma en un método para retornar la información
    path("api/instalacion/", InstalacionView.as_view()),  # primera administradora (base sin usuarios)
    path("api/usuarios/", include("usuarios.gestion_urls")),  # gestión de usuarios (solo administradora)
    path("api/locales/", include("locales.urls")),  # crear y editar locales (solo administradora)
    path("api/me/", MeView.as_view()), #Invoca a MeView y lo convierte en una vista para que react lo acepte
    path("api/token/refresh/", TokenRefreshView.as_view()),
    path("api/logout/", LogoutView.as_view()),  # invalida el refresh al cerrar sesión (H-10, ES3)
    path("api/reservas/", include("reservas.api_urls")),  # Equipo 4 · Reservas (2.17)
    path("api/", include("asistencia.urls")), #Asistencia con QR
    path("api/", include("ventas.urls")), #Ventas: el router ya agrega "ventas/" y "solicitudes-anulacion/"
    path("api/reportes/", include("reportes.urls")), #Reportes (de main)
    path("api/respaldos/", include("respaldos.urls")),  # Copias de seguridad (solo administradora)
    path("api/mfa/", include("mfa.urls")),  # Verificación en dos pasos (TOTP)
    path("api/catalogo/precios/", include("catalogo.precios_urls")),  # Precios por local
    path("api/catalogo/", include("catalogo.api_urls")),
]