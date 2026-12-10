"""Apaga la verificación en dos pasos de un usuario desde el servidor.

Rescate por si la administradora pierde el teléfono y se queda sin códigos de respaldo:

    python manage.py mfa_desactivar admin@gestantonia.cl
"""
from django.core.management.base import BaseCommand, CommandError

from mfa import servicio
from usuarios.models import Usuario


class Command(BaseCommand):
    help = "Desactiva la verificación en dos pasos (MFA) de un usuario por su correo."

    def add_arguments(self, parser):
        parser.add_argument("correo", help="Correo del usuario.")

    def handle(self, *args, **opciones):
        usuario = Usuario.objects.filter(email=opciones["correo"]).first()
        if usuario is None:
            raise CommandError(f"No existe un usuario con el correo {opciones['correo']}.")
        if not servicio.mfa_activo(usuario):
            self.stdout.write("Ese usuario no tiene la verificación en dos pasos activa.")
            return
        servicio.desactivar(usuario)
        self.stdout.write(self.style.SUCCESS(
            f"Verificación en dos pasos desactivada para {usuario.email}."
        ))
