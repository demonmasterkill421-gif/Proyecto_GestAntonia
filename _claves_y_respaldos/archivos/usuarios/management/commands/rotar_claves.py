"""python manage.py rotar_claves --salida RUTA --confirmar

Cambia la contraseña de TODAS las cuentas del sistema (administradoras, recepcionistas, especialistas y la
cuenta técnica) por claves aleatorias que cumplen las reglas nuevas (sin palabras de la estética).

- Las claves nuevas se escriben SOLO en el archivo de --salida (nunca en pantalla ni en el repositorio).
  Entréguelas en persona y borre el archivo después.
- Cierra todas las sesiones abiertas: los refresh tokens pasan a la lista negra y las sesiones del admin
  de Django dejan de servir al cambiar la clave.
- Todo o nada: si algo falla, no cambia ninguna clave y borra el archivo.

Opciones:
    --excepto correo@x.cl   no cambiar esa cuenta (se puede repetir)
    --solo-activos          no tocar las cuentas desactivadas
Sin --confirmar solo muestra cuántas cuentas cambiaría.
"""
import os
from collections import Counter
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from usuarios.claves import generar_clave
from usuarios.models import Usuario


def _cerrar_sesiones(usuarios):
    """Pone en la lista negra los refresh tokens vigentes de esos usuarios."""
    from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

    pendientes = OutstandingToken.objects.filter(user__in=usuarios, blacklistedtoken__isnull=True,
                                                 expires_at__gt=timezone.now())
    BlacklistedToken.objects.bulk_create([BlacklistedToken(token=t) for t in pendientes], ignore_conflicts=True)
    return len(pendientes)


class Command(BaseCommand):
    help = "Cambia la contraseña de todas las cuentas por claves aleatorias (las guarda en --salida)."

    def add_arguments(self, parser):
        parser.add_argument("--salida", required=True, help="Archivo donde quedan las claves nuevas (no debe existir).")
        parser.add_argument("--excepto", action="append", default=[], metavar="CORREO")
        parser.add_argument("--solo-activos", action="store_true")
        parser.add_argument("--confirmar", action="store_true", help="Sin esto solo muestra qué cambiaría.")

    def handle(self, *args, salida, excepto, solo_activos, confirmar, **opts):
        salida = Path(salida).expanduser().resolve()
        repo = Path(settings.BASE_DIR).resolve()
        if salida == repo or repo in salida.parents:
            raise CommandError("El archivo de claves no puede quedar dentro del proyecto (se podría subir a GitHub).")
        if salida.exists():
            raise CommandError(f"Ya existe {salida}: elija otro nombre (no se sobrescriben claves anteriores).")
        if not salida.parent.is_dir():
            raise CommandError(f"No existe la carpeta {salida.parent}.")

        cuentas = Usuario.objects.exclude(email__in=[c.strip().lower() for c in excepto]).order_by("rol", "email")
        if solo_activos:
            cuentas = cuentas.filter(is_active=True)
        cuentas = list(cuentas)
        if not cuentas:
            raise CommandError("No hay cuentas para cambiar.")

        por_rol = Counter(u.get_rol_display() for u in cuentas)
        resumen = ", ".join(f"{n} {rol.lower()}" for rol, n in sorted(por_rol.items()))
        if not confirmar:
            self.stdout.write(f"Se cambiarían {len(cuentas)} contraseñas ({resumen}). "
                              "Agregue --confirmar para hacerlo.")
            return

        nuevas = [(u, generar_clave(u)) for u in cuentas]

        # 1) Primero el archivo (solo lectura para el dueño). Si no se puede escribir, no se cambia nada.
        fd = os.open(salida, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(f"GestAntonia · contraseñas nuevas · {timezone.localtime():%d-%m-%Y %H:%M}\n")
                f.write("Entréguelas en persona y BORRE este archivo después. No las envíe por chat ni correo.\n\n")
                f.write("correo;nombre;rol;activa;contraseña nueva\n")
                for u, clave in nuevas:
                    f.write(f"{u.email};{u.get_full_name()};{u.get_rol_display()};"
                            f"{'sí' if u.is_active else 'no'};{clave}\n")

            # 2) Después la base, todo en una sola transacción.
            with transaction.atomic():
                for u, clave in nuevas:
                    u.set_password(clave)
                    u.save(update_fields=["password"])
                cerradas = _cerrar_sesiones([u for u, _ in nuevas])
        except BaseException:
            salida.unlink(missing_ok=True)
            raise

        self.stdout.write(self.style.SUCCESS(
            f"Listo: {len(nuevas)} contraseñas cambiadas ({resumen}); {cerradas} sesiones cerradas."))
        self.stdout.write(f"Claves nuevas en: {salida}")
