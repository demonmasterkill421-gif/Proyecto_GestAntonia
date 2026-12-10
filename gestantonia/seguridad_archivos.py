"""Protección contra inyección de fórmulas (CSV/Excel injection) en los archivos que descarga la administradora.

Un texto escrito por una usuaria (por ejemplo, el nombre del servicio «Otro») que empieza con "=" se guardaba como
FÓRMULA en el Excel y se ejecutaba al abrirlo (hallazgo H-01 de las pruebas de la ES3). Aquí se fuerza a que esos
valores queden como TEXTO; las fórmulas propias del sistema (totales, porcentajes) no pasan por estas funciones.
"""

INICIOS_PELIGROSOS = ("=", "+", "-", "@", "\t", "\r")


def celda_como_texto(celda):
    """Si la celda recibió un texto que openpyxl tomó como fórmula, la deja como texto. Devuelve la celda."""
    if isinstance(celda.value, str) and celda.data_type == "f":
        celda.data_type = "s"
    return celda


def neutralizar_formulas(libro):
    """Para libros que NO llevan fórmulas propias: todo valor con forma de fórmula queda como texto."""
    for hoja in libro.worksheets:
        for fila in hoja.iter_rows():
            for celda in fila:
                celda_como_texto(celda)
    return libro


def texto_csv_seguro(valor):
    """En un CSV no hay tipos: se antepone un apóstrofo a los textos que Excel interpretaría como fórmula."""
    if isinstance(valor, str) and valor.startswith(INICIOS_PELIGROSOS):
        return "'" + valor
    return valor
