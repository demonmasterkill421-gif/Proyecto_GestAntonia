"""Generador de contraseñas aleatorias para el cambio masivo de claves y las cuentas de prueba.

Formato: 4 grupos de 4 caracteres separados por guiones (p. ej. «Tq7m-Xc4p-Rw9k-Hb3n»), unos 92 bits de
azar. Sin letras que se confunden al dictarlas o copiarlas a mano (0/O, 1/l/I). Cada clave pasa por los
mismos validadores que usa el sistema (largo, comunes, solo números y palabras de la estética).
"""
import secrets
import string

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

_MAYUSCULAS = "".join(c for c in string.ascii_uppercase if c not in "IO")
_MINUSCULAS = "".join(c for c in string.ascii_lowercase if c not in "lo")
_DIGITOS = "23456789"
_ALFABETO = _MAYUSCULAS + _MINUSCULAS + _DIGITOS


def generar_clave(usuario=None, grupos=4, largo_grupo=4):
    """Devuelve una clave que cumple todas las reglas de contraseña del sistema para ese usuario."""
    for _ in range(100):
        partes = ["".join(secrets.choice(_ALFABETO) for _ in range(largo_grupo)) for _ in range(grupos)]
        clave = "-".join(partes)
        if not (any(c in _MAYUSCULAS for c in clave) and any(c in _MINUSCULAS for c in clave)
                and any(c in _DIGITOS for c in clave)):
            continue
        try:
            validate_password(clave, user=usuario)
        except ValidationError:
            continue  # rarísimo: por azar formó una palabra prohibida o se parece al correo
        return clave
    raise RuntimeError("No se pudo generar una contraseña válida.")
