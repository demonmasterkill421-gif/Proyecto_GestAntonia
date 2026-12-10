"""
Respaldos de la base de datos (copia de seguridad y restauración).

Decisiones de diseño:
- Los respaldos se guardan como ARCHIVOS en una carpeta fuera de la zona pública (Nginx no la sirve)
  y que no se sube a GitHub. A propósito NO hay una tabla en la base de datos: una restauración
  revierte la base y borraría ese propio registro, así que la lista se arma leyendo los archivos.
- PostgreSQL: se usa pg_dump en formato comprimido (--format=custom) y pg_restore --clean al restaurar.
- SQLite (solo desarrollo): se copia el archivo .sqlite3.

Nombre de archivo: gestantonia_AAAAMMDD_HHMMSS_<tipo>.(dump|sqlite3)
  tipo = manual  -> botón «Crear respaldo ahora» del panel
         auto    -> tarea programada de cada 24 h (manage.py respaldar_bd)
         previo  -> respaldo de seguridad que el sistema hace solo, justo antes de restaurar
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from django.conf import settings

TIPOS = ("manual", "auto", "previo")

# Reconoce los archivos de respaldo y separa la fecha y el tipo.
_PATRON = re.compile(r"^gestantonia_(\d{8}_\d{6})_(manual|auto|previo)\.(dump|sqlite3)$")

# Cuántas copias «previo» (de seguridad antes de restaurar) se conservan.
CONSERVAR_PREVIO = 3


class ErrorRespaldo(Exception):
    """Falla controlada al crear o restaurar un respaldo; su texto se muestra al usuario."""


@dataclass
class Respaldo:
    nombre: str
    tipo: str
    creado: datetime
    tamano: int  # en bytes
    ruta: Path

    def como_dict(self):
        return {
            "nombre": self.nombre,
            "tipo": self.tipo,
            "creado": self.creado.isoformat(timespec="seconds"),
            "tamano": self.tamano,
            "tamano_texto": _tamano_legible(self.tamano),
        }


# ---------------------------------------------------------------------------
# Configuración (todo ajustable desde el .env, con valores por defecto sensatos)
# ---------------------------------------------------------------------------
def directorio() -> Path:
    """Carpeta donde viven los respaldos. Por defecto, hermana del proyecto (sobrevive a un redeploy)."""
    ruta = os.getenv("RESPALDOS_DIR", "").strip()
    base = Path(ruta) if ruta else Path(settings.BASE_DIR).parent / "respaldos"
    base.mkdir(parents=True, exist_ok=True)
    return base


def _conservar_auto() -> int:
    try:
        return max(1, int(os.getenv("RESPALDOS_CONSERVAR", "7")))
    except ValueError:
        return 7


def _timeout() -> int:
    try:
        return max(30, int(os.getenv("RESPALDOS_TIMEOUT", "900")))
    except ValueError:
        return 900


def _config_bd():
    return settings.DATABASES["default"]


def _es_sqlite() -> bool:
    return "sqlite" in _config_bd()["ENGINE"]


def _binario(nombre: str) -> str:
    """Ruta a pg_dump/pg_restore. Si PG_BIN_DIR está en el .env la usa (útil en Windows);
    si no, confía en el PATH del sistema."""
    carpeta = os.getenv("PG_BIN_DIR", "").strip()
    if not carpeta:
        return nombre
    ruta = Path(carpeta) / nombre
    if ruta.exists():
        return str(ruta)
    con_exe = ruta.with_suffix(".exe")  # en Windows el ejecutable termina en .exe
    return str(con_exe if con_exe.exists() else ruta)


def _entorno_pg():
    """Copia del entorno con PGPASSWORD, para no escribir la clave en la línea de comandos."""
    env = os.environ.copy()
    clave = _config_bd().get("PASSWORD")
    if clave:
        env["PGPASSWORD"] = str(clave)
    return env


def _opciones_conexion():
    cfg = _config_bd()
    return [
        "--dbname", cfg["NAME"],
        "--host", str(cfg.get("HOST") or "localhost"),
        "--port", str(cfg.get("PORT") or "5432"),
        "--username", cfg["USER"],
        "--no-password",
    ]


# ---------------------------------------------------------------------------
# Crear
# ---------------------------------------------------------------------------
def crear(tipo: str = "manual") -> Respaldo:
    if tipo not in TIPOS:
        raise ErrorRespaldo("Tipo de respaldo no válido.")
    marca = datetime.now().strftime("%Y%m%d_%H%M%S")
    carpeta = directorio()

    if _es_sqlite():
        origen = Path(_config_bd()["NAME"])
        if not origen.exists() or str(origen) == ":memory:":
            raise ErrorRespaldo("No se encontró el archivo de base de datos SQLite.")
        destino = carpeta / f"gestantonia_{marca}_{tipo}.sqlite3"
        shutil.copy2(origen, destino)
    else:
        destino = carpeta / f"gestantonia_{marca}_{tipo}.dump"
        comando = [
            _binario("pg_dump"),
            "--format=custom", "--no-owner", "--no-privileges",
            "--file", str(destino),
            *_opciones_conexion(),
        ]
        _ejecutar(comando, "No se pudo crear el respaldo")
        if not destino.exists() or destino.stat().st_size == 0:
            raise ErrorRespaldo("El respaldo quedó vacío; revise la conexión a PostgreSQL.")

    _aplicar_retencion(tipo)
    return _desde_ruta(destino)


# ---------------------------------------------------------------------------
# Restaurar  (DESTRUCTIVO: sobrescribe los datos actuales)
# ---------------------------------------------------------------------------
def restaurar(nombre: str | None = None) -> dict:
    """Restaura un respaldo. Sin nombre usa el último (manual o auto).
    Antes crea una copia «previo» del estado actual, por si la restauración sale mal."""
    objetivo = _buscar(nombre) if nombre else ultimo_restaurable()
    if objetivo is None:
        raise ErrorRespaldo("No hay ningún respaldo para restaurar.")

    # Copia de seguridad del estado actual. Si falla, se avisa pero no se detiene la restauración.
    try:
        previo = crear("previo")
    except ErrorRespaldo:
        previo = None

    # Importante cerrar las conexiones de Django antes de tocar la base por fuera.
    from django.db import connections
    connections.close_all()

    if _es_sqlite():
        shutil.copy2(objetivo.ruta, Path(_config_bd()["NAME"]))
    else:
        comando = [
            _binario("pg_restore"),
            "--clean", "--if-exists", "--no-owner", "--no-privileges",
            *_opciones_conexion(),
            str(objetivo.ruta),
        ]
        _ejecutar(comando, "No se pudo restaurar el respaldo")

    return {"restaurado": objetivo.nombre, "previo": previo.nombre if previo else None}


# ---------------------------------------------------------------------------
# Listar
# ---------------------------------------------------------------------------
def listar() -> list[Respaldo]:
    datos = _listar()
    datos.sort(key=lambda r: r.creado, reverse=True)
    return datos


def ultimo_restaurable() -> Respaldo | None:
    candidatos = [r for r in _listar() if r.tipo in ("manual", "auto")]
    if not candidatos:
        return None
    candidatos.sort(key=lambda r: r.creado, reverse=True)
    return candidatos[0]


# ---------------------------------------------------------------------------
# Internos
# ---------------------------------------------------------------------------
def _ejecutar(comando, mensaje_error):
    try:
        proc = subprocess.run(
            comando, env=_entorno_pg(),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=_timeout(),
        )
    except FileNotFoundError:
        raise ErrorRespaldo(
            "No se encontró pg_dump/pg_restore. Instale las herramientas de PostgreSQL "
            "o indique su carpeta en PG_BIN_DIR (archivo .env)."
        )
    except subprocess.TimeoutExpired:
        raise ErrorRespaldo("La operación tardó demasiado y se canceló.")
    if proc.returncode != 0:
        detalle = (proc.stderr or b"").decode("utf-8", "replace").strip()
        raise ErrorRespaldo(f"{mensaje_error}: {detalle[-500:] or 'error desconocido'}")
    return proc


def _aplicar_retencion(tipo):
    limite = {"auto": _conservar_auto(), "previo": CONSERVAR_PREVIO}.get(tipo)
    if limite is None:  # los respaldos manuales no se borran solos
        return
    mismos = sorted((r for r in _listar() if r.tipo == tipo), key=lambda r: r.creado, reverse=True)
    for sobrante in mismos[limite:]:
        try:
            sobrante.ruta.unlink()
        except OSError:
            pass


def _listar() -> list[Respaldo]:
    salida = []
    for ruta in directorio().glob("gestantonia_*"):
        if ruta.is_file() and _PATRON.match(ruta.name):
            salida.append(_desde_ruta(ruta))
    return salida


def _buscar(nombre) -> Respaldo | None:
    # Evita rutas fuera de la carpeta (no se acepta ningún separador ni nombre que no calce el patrón).
    if not nombre or "/" in nombre or "\\" in nombre or not _PATRON.match(nombre):
        return None
    ruta = directorio() / nombre
    return _desde_ruta(ruta) if ruta.exists() else None


def _desde_ruta(ruta: Path) -> Respaldo:
    m = _PATRON.match(ruta.name)
    tipo = m.group(2) if m else "manual"
    try:
        creado = datetime.strptime(m.group(1), "%Y%m%d_%H%M%S")
    except (ValueError, AttributeError):
        creado = datetime.fromtimestamp(ruta.stat().st_mtime)
    return Respaldo(nombre=ruta.name, tipo=tipo, creado=creado, tamano=ruta.stat().st_size, ruta=ruta)


def _tamano_legible(n: int) -> str:
    tam = float(n)
    for unidad in ("B", "KB", "MB", "GB", "TB"):
        if tam < 1024 or unidad == "TB":
            return f"{int(tam)} {unidad}" if unidad == "B" else f"{tam:.1f} {unidad}"
        tam /= 1024
    return f"{n} B"
