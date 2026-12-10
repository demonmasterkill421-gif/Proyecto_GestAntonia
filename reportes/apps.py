from django.apps import AppConfig


class ReportesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "reportes"
    verbose_name = "Reportes y panel de control"

    def ready(self):
        from .cache import conectar_senales

        conectar_senales()  # la caché de reportes se invalida con cada venta, asistencia, usuario, etc.
