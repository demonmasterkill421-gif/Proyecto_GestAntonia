"""Lista los usuarios de la base local (correo, rol y estado). No muestra contraseñas:
Django las guarda con hash y no se pueden leer. Ejecutar desde la carpeta del proyecto."""
import os
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "gestantonia.settings")
django.setup()

from usuarios.models import Usuario  # noqa: E402

print(f"{'CORREO':<40} {'ROL':<15} ESTADO")
print("-" * 65)
for u in Usuario.objects.order_by("email"):
    estado = "activo" if u.is_active else "inactivo"
    print(f"{u.email:<40} {u.get_rol_display():<15} {estado}")
