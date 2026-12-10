"""Crea un respaldo de la base de datos.

Lo usa la tarea programada de cada 24 h (cron en el servidor / Programador de tareas en Windows):

    python manage.py respaldar_bd            # tipo "auto" (por defecto)
    python manage.py respaldar_bd --tipo manual
"""
from django.core.management.base import BaseCommand, CommandError

from respaldos import core


class Command(BaseCommand):
    help = "Crea un respaldo de la base de datos (copia de seguridad)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--tipo", default="auto", choices=core.TIPOS,
            help="manual, auto (por defecto) o previo.",
        )

    def handle(self, *args, **opciones):
        try:
            respaldo = core.crear(opciones["tipo"])
        except core.ErrorRespaldo as e:
            raise CommandError(str(e))
        self.stdout.write(self.style.SUCCESS(
            f"Respaldo creado: {respaldo.nombre} "
            f"({respaldo.como_dict()['tamano_texto']}) en {core.directorio()}"
        ))
