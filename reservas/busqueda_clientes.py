"""Búsqueda de clientas por nombre o teléfono para la pantalla Clientes (recepción y administración · Edson).

Protección de datos (ley 19.628 / 21.719): NO se lista la base completa. Se exige un mínimo de letras o
dígitos y se devuelven como máximo LIMITE coincidencias, sin las clientas que pidieron borrar sus datos.

- Nombre: sin importar mayúsculas ni tildes ("rocio" encuentra «Rocío») y tolera errores de tipeo
  ("valentna" encuentra «Valentina»). Primero el nombre exacto, luego los que empiezan igual, luego
  los que lo contienen y al final los parecidos.
- Teléfono: si se escriben solo dígitos (con +, espacios o guiones), busca los teléfonos que los contienen.
"""
import re
import unicodedata
from difflib import SequenceMatcher

from .models import Cliente

LIMITE = 15          # coincidencias como máximo por búsqueda
MIN_LETRAS = 3       # "ana" sí; "a" no (evita recorrer la base letra por letra)
MIN_DIGITOS = 4      # al menos 4 dígitos del teléfono
MAX_LARGO = 60       # nadie escribe más que esto; evita búsquedas gigantes que solo gastan CPU
PARECIDO = 0.8       # 0..1: qué tan parecida debe ser una palabra para contar como error de tipeo


def normalizar(texto):
    """Minúsculas, sin tildes y con un solo espacio entre palabras."""
    sin_tildes = unicodedata.normalize("NFD", str(texto or "")).encode("ascii", "ignore").decode()
    return " ".join(sin_tildes.lower().split())


def es_busqueda_de_telefono(q):
    return bool(re.fullmatch(r"[\d+\s\-().]+", q)) and any(c.isdigit() for c in q)


def _puntaje(nombre, buscado):
    """Más alto = mejor coincidencia. 0 = no coincide."""
    if nombre == buscado:
        return 100
    if nombre.startswith(buscado):
        return 80
    palabras = nombre.split()
    buscadas = buscado.split()
    # Todas las palabras buscadas aparecen al inicio de alguna palabra del nombre ("val mu" → «Valentina Muñoz»)
    if all(any(p.startswith(b) for p in palabras) for b in buscadas):
        return 70
    if buscado in nombre:
        return 60
    # Parecidas (errores de tipeo): cada palabra buscada se parece a alguna palabra del nombre
    parecidos = [max((SequenceMatcher(None, b, p[:max(len(b), 1) + 1]).ratio() for p in palabras), default=0)
                 for b in buscadas]
    if parecidos and min(parecidos) >= PARECIDO:
        return int(40 * min(parecidos))
    return 0


def buscar_clientes(q):
    """Devuelve (lista de Cliente, total de coincidencias) o lanza ValueError con el mensaje para la recepcionista."""
    q = (q or "").strip()
    if len(q) > MAX_LARGO:
        raise ValueError(f"La búsqueda puede tener hasta {MAX_LARGO} caracteres.")
    if es_busqueda_de_telefono(q):
        digitos = re.sub(r"\D", "", q)
        if len(digitos) < MIN_DIGITOS:
            raise ValueError(f"Escriba al menos {MIN_DIGITOS} dígitos del teléfono.")
        # Los teléfonos se guardan limpios (+56987654321 o 987654321): con el número completo se comparan
        # los últimos 9 dígitos, así «+56 9 8765 4321» encuentra a la guardada como 987654321 y al revés.
        clave = digitos[-9:]
        coincidencias = list(Cliente.objects.filter(datos_eliminados__isnull=True, telefono__contains=clave))
        coincidencias.sort(key=lambda c: normalizar(c.nombre))
        return coincidencias[:LIMITE], len(coincidencias)

    buscado = normalizar(q)
    if len(buscado.replace(" ", "")) < MIN_LETRAS:
        raise ValueError(f"Escriba al menos {MIN_LETRAS} letras del nombre o {MIN_DIGITOS} dígitos del teléfono.")
    # El orden de la base no sirve para las tildes (SQLite y PostgreSQL las comparan distinto): se ordena aquí.
    # Solo se leen id, nombre y teléfono; para el tamaño de un centro de estética son pocos miles de filas.
    puntuadas = []
    for c in Cliente.objects.filter(datos_eliminados__isnull=True).only("id", "nombre", "telefono", "observacion"):
        puntos = _puntaje(normalizar(c.nombre), buscado)
        if puntos:
            puntuadas.append((puntos, normalizar(c.nombre), c))
    puntuadas.sort(key=lambda t: (-t[0], t[1]))
    return [c for _, _, c in puntuadas[:LIMITE]], len(puntuadas)
