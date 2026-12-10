"""Validador de contraseñas con palabras del negocio (hallazgo H-11 de las pruebas de la ES3).

Las reglas de Django aceptaban claves como «Calama2026!» o «antonia2026»: no son comunes en el mundo, pero sí
son lo primero que probaría alguien que conoce la estética. En la prueba, un diccionario de 928 claves armado
con estas palabras encontró «Calama2026!» en 55 segundos a partir de su hash.
"""
import unicodedata

from django.core.exceptions import ValidationError

PALABRAS_DEL_NEGOCIO = (
    "antonia", "estetica", "gestantonia", "calama", "manicura", "manicure", "pedicura", "pedicure",
    "depilacion", "lifting", "pestanas", "belleza", "masaje", "recepcion", "mallplaza",
)


def _normalizar(texto):
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return "".join(c for c in sin_tildes.lower() if c.isalpha())


class PalabrasDelNegocioValidator:
    def validate(self, password, user=None):
        limpia = _normalizar(password)
        for palabra in PALABRAS_DEL_NEGOCIO:
            if palabra in limpia:
                raise ValidationError(
                    "La contraseña no puede contener palabras de la estética (como «%(palabra)s»): "
                    "son las primeras que se prueban en un ataque.",
                    code="password_palabra_del_negocio", params={"palabra": palabra},
                )

    def get_help_text(self):
        return "La contraseña no puede contener el nombre de la estética, de la ciudad ni de los servicios."
