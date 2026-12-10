"""python manage.py restaurar_respaldo [--archivo NOMBRE] [--forzar] [--si]

Vuelve la base al estado de una copia (por defecto, la última manual o automática). Antes guarda una copia
«antes de restaurar» del estado actual, para poder deshacerlo.
    --forzar   restaura aunque la copia sea de otra versión del sistema (después ejecute: manage.py migrate)
    --si       no pide confirmación
"""
from django.core.management.base import BaseCommand, CommandError

from respaldos import servicio


class Command(BaseCommand):
    help = "Restaura la base de datos desde un respaldo."

    def add_arguments(self, parser):
        parser.add_argument("--archivo", help="Nombre del respaldo (ver la lista con --listar).")
        parser.add_argument("--listar", action="store_true", help="Solo muestra las copias disponibles.")
        parser.add_argument("--forzar", action="store_true")
        parser.add_argument("--si", action="store_true")

    def handle(self, *args, archivo, listar, forzar, si, **opts):
        copias = servicio.listar()
        if listar or not copias:
            for c in copias:
                self.stdout.write(f"{c['nombre']}  {c['origen_nombre']:<18} {c['bytes'] / 1024:>8.0f} KB")
            if not copias:
                self.stdout.write("No hay copias.")
            return
        objetivo = archivo or (servicio.ultimo_restaurable() or {}).get("nombre")
        if not objetivo:
            raise CommandError("No hay copias manuales ni automáticas para restaurar.")
        if not si:
            r = input(f"Se reemplazarán TODOS los datos actuales por los de {objetivo}. Escriba RESTAURAR: ")
            if r.strip().upper() != "RESTAURAR":
                raise CommandError("Cancelado.")
        try:
            res = servicio.restaurar(objetivo, forzar=forzar)
        except servicio.ErrorRespaldo as e:
            raise CommandError(str(e))
        self.stdout.write(self.style.SUCCESS(
            f"Base restaurada a {res['restaurado']['nombre']}. Copia previa: {res['copia_previa']['nombre']}"))
        if forzar:
            self.stdout.write("Ejecute ahora: python manage.py migrate")
