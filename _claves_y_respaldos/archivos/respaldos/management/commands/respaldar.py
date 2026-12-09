"""python manage.py respaldar  · crea una copia de la base (la usa la tarea programada de cada 24 horas).

    --origen manual        para una copia a mano desde la terminal (por defecto: automatico)
"""
from django.core.management.base import BaseCommand, CommandError

from respaldos import servicio


class Command(BaseCommand):
    help = "Crea un respaldo de la base de datos en RESPALDOS_DIR."

    def add_arguments(self, parser):
        parser.add_argument("--origen", choices=["automatico", "manual"], default="automatico")

    def handle(self, *args, origen, **opts):
        try:
            info = servicio.crear(origen)
        except servicio.ErrorRespaldo as e:
            raise CommandError(str(e))
        self.stdout.write(self.style.SUCCESS(f"Respaldo creado: {info['nombre']} ({info['bytes'] / 1024:.0f} KB)"))
