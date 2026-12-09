"""Respaldos de la base de datos PostgreSQL (copias de seguridad).

- crear(): copia completa con pg_dump (formato comprimido «custom»), más un archivo .json con sus datos
  (fecha, origen, quién la pidió, tamaño, huella SHA-256 y la versión de las migraciones).
- restaurar(): vuelve la base al estado de una copia con pg_restore, en UNA sola transacción: si algo falla,
  la base queda tal como estaba. Antes guarda una copia «antes de restaurar» del estado actual.
- Los archivos quedan FUERA del proyecto y de la base (si estuvieran dentro, se perderían al restaurar),
  en la carpeta RESPALDOS_DIR (variable DJANGO_RESPALDOS_DIR del .env).

La copia automática cada 24 horas la hace el sistema operativo (timer de systemd en el servidor o tarea
programada en Windows) con:  python manage.py respaldar
"""
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
from datetime import datetime, timedelta
from pathlib import Path

from django.conf import settings
from django.db import connection, connections
from django.utils import timezone

PATRON = re.compile(r"^gestantonia_(\d{8}_\d{6})_(manual|automatico|seguridad)\.dump$")
ORIGENES = {"manual": "Manual", "automatico": "Automático", "seguridad": "Antes de restaurar"}
CONSERVAR = {"automatico": 14, "manual": 20, "seguridad": 5}  # cuántas copias guarda de cada tipo
HORAS_AL_DIA = 26  # margen de 2 horas sobre las 24 para avisar que la copia automática no se está haciendo
SEGUNDOS_LIMITE = 300


class ErrorRespaldo(Exception):
    """Error con un mensaje que se puede mostrar tal cual a la administradora."""


# ----------------------------------------------------------------------------------------------- utilidades
def carpeta():
    ruta = Path(settings.RESPALDOS_DIR)
    ruta.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(ruta, 0o700)  # solo el usuario del sistema (las copias tienen los hashes de las claves)
    except OSError:
        pass
    return ruta


def _registrar(texto):
    """Bitácora en un archivo (no en la base: así sobrevive a una restauración)."""
    try:
        with open(carpeta() / "registro.txt", "a", encoding="utf-8") as f:
            f.write(f"{timezone.localtime():%Y-%m-%d %H:%M:%S} · {texto}\n")
    except OSError:
        pass


def binario(nombre):
    """Ruta de pg_dump / pg_restore: DJANGO_PG_BIN, el PATH o (en Windows) la instalación de PostgreSQL."""
    extra = getattr(settings, "RESPALDOS_PG_BIN", "")
    if extra:
        for candidato in (Path(extra) / nombre, Path(extra) / f"{nombre}.exe"):
            if candidato.is_file():
                return str(candidato)
    encontrado = shutil.which(nombre)
    if encontrado:
        return encontrado
    if os.name == "nt":
        def version(ruta):
            m = re.search(r"PostgreSQL[\\/](\d+)", ruta)
            return int(m.group(1)) if m else 0
        rutas = glob.glob(rf"C:\Program Files\PostgreSQL\*\bin\{nombre}.exe")
        if rutas:
            return max(rutas, key=version)  # la versión más nueva sirve para bases de versiones anteriores
    return None


def _conexion():
    """Argumentos y variables de entorno para conectarse a la misma base que usa Django."""
    datos = connection.settings_dict
    entorno = os.environ.copy()
    if datos.get("PASSWORD"):
        entorno["PGPASSWORD"] = datos["PASSWORD"]  # por variable de entorno: no aparece en la lista de procesos
    args = ["--no-password"]
    if datos.get("HOST"):
        args += ["-h", datos["HOST"]]
    if datos.get("PORT"):
        args += ["-p", str(datos["PORT"])]
    if datos.get("USER"):
        args += ["-U", datos["USER"]]
    return args, entorno, datos["NAME"]


def disponible():
    """(True, "") si se pueden hacer respaldos; si no, (False, motivo)."""
    if connection.vendor != "postgresql":
        return False, "Los respaldos funcionan solo con PostgreSQL."
    faltan = [n for n in ("pg_dump", "pg_restore") if not binario(n)]
    if faltan:
        return False, (f"No se encontró {' ni '.join(faltan)} en este equipo. Instale las herramientas de "
                       "PostgreSQL o indique su carpeta en DJANGO_PG_BIN.")
    return True, ""


def firma_migraciones():
    """Huella de las migraciones aplicadas: dos bases con la misma huella tienen las mismas tablas."""
    with connection.cursor() as c:
        c.execute("SELECT app, name FROM django_migrations ORDER BY app, name")
        filas = c.fetchall()
    return hashlib.sha256("\n".join(f"{a}.{n}" for a, n in filas).encode()).hexdigest()[:16]


def _sha256(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def _ejecutar(comando, entorno, que):
    try:
        r = subprocess.run(comando, env=entorno, capture_output=True, text=True, timeout=SEGUNDOS_LIMITE)
    except subprocess.TimeoutExpired:
        raise ErrorRespaldo(f"{que} tardó más de {SEGUNDOS_LIMITE // 60} minutos y se canceló.")
    except OSError as e:
        raise ErrorRespaldo(f"No se pudo ejecutar {que}: {e.strerror or e}.")
    if r.returncode != 0:
        detalle = [l for l in (r.stderr or "").strip().splitlines() if l.strip()]
        _registrar(f"ERROR en {que}: {' | '.join(detalle[-3:])}")
        raise ErrorRespaldo(f"{que} terminó con un error: {detalle[-1] if detalle else 'sin detalle'}")
    return r


class _Candado:
    """Evita dos respaldos o restauraciones al mismo tiempo (entre todos los procesos de Gunicorn)."""

    VENCE = 15 * 60

    def __enter__(self):
        self.ruta = carpeta() / ".en_curso"
        for _ in range(2):
            try:
                fd = os.open(self.ruta, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                return self
            except FileExistsError:
                if time.time() - self.ruta.stat().st_mtime > self.VENCE:
                    self.ruta.unlink(missing_ok=True)  # quedó de un proceso que se cortó
                    continue
                break
        raise ErrorRespaldo("Ya hay un respaldo o una restauración en curso. Espera un momento y vuelve a intentar.")

    def __exit__(self, *exc):
        self.ruta.unlink(missing_ok=True)


# ------------------------------------------------------------------------------------------------- lectura
def _meta(ruta):
    try:
        return json.loads(Path(f"{ruta}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _info(ruta):
    m = PATRON.match(ruta.name)
    fecha = timezone.make_aware(datetime.strptime(m.group(1), "%Y%m%d_%H%M%S"))
    meta = _meta(ruta)
    return {
        "nombre": ruta.name,
        "fecha": fecha.isoformat(),
        "origen": m.group(2),
        "origen_nombre": ORIGENES[m.group(2)],
        "creado_por": meta.get("creado_por") or ("Sistema" if m.group(2) == "automatico" else ""),
        "bytes": ruta.stat().st_size,
    }


def listar():
    """Respaldos de la carpeta, del más nuevo al más antiguo."""
    archivos = [p for p in carpeta().iterdir() if p.is_file() and PATRON.match(p.name)]
    return [_info(p) for p in sorted(archivos, key=lambda p: p.name[12:27], reverse=True)]


def buscar(nombre):
    """Ruta del respaldo con ese nombre exacto (o None). Evita rutas como «../../etc/passwd»."""
    if not isinstance(nombre, str) or not PATRON.match(nombre):
        return None
    ruta = carpeta() / nombre
    return ruta if ruta.is_file() else None


def estado():
    respaldos = listar()
    automaticos = [r for r in respaldos if r["origen"] == "automatico"]
    ultimo_auto = automaticos[0]["fecha"] if automaticos else None
    al_dia = bool(ultimo_auto) and (
        timezone.now() - datetime.fromisoformat(ultimo_auto) < timedelta(hours=HORAS_AL_DIA))
    ok, motivo = disponible()
    return {"respaldos": respaldos, "ultimo_automatico": ultimo_auto, "automatico_al_dia": al_dia,
            "disponible": ok, "motivo": motivo}


# ------------------------------------------------------------------------------------------- crear / borrar
def _nombre_libre(origen):
    momento = timezone.localtime()
    while True:
        ruta = carpeta() / f"gestantonia_{momento:%Y%m%d_%H%M%S}_{origen}.dump"
        if not ruta.exists():
            return ruta
        momento += timedelta(seconds=1)


def _limpiar(origen):
    """Deja solo las últimas CONSERVAR[origen] copias de ese tipo."""
    de_ese_tipo = [r for r in listar() if r["origen"] == origen]
    for r in de_ese_tipo[CONSERVAR[origen]:]:
        ruta = carpeta() / r["nombre"]
        ruta.unlink(missing_ok=True)
        Path(f"{ruta}.json").unlink(missing_ok=True)
        _registrar(f"Copia antigua borrada: {r['nombre']}")


def _crear(origen, usuario=None):
    ok, motivo = disponible()
    if not ok:
        raise ErrorRespaldo(motivo)
    args, entorno, base = _conexion()
    destino = _nombre_libre(origen)
    parcial = destino.with_suffix(".parcial")
    try:
        _ejecutar([binario("pg_dump"), *args, "--format=custom", "--compress=6", "--file", str(parcial), base],
                  entorno, "La copia (pg_dump)")
        os.replace(parcial, destino)
    finally:
        parcial.unlink(missing_ok=True)
    try:
        os.chmod(destino, 0o600)
    except OSError:
        pass
    quien = (usuario.get_full_name() or usuario.email) if usuario else ""
    meta = {"creado_por": quien, "origen": origen, "bytes": destino.stat().st_size, "sha256": _sha256(destino),
            "migraciones": firma_migraciones(), "creado": timezone.localtime().isoformat()}
    Path(f"{destino}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        os.chmod(f"{destino}.json", 0o600)
    except OSError:
        pass
    _registrar(f"Copia {ORIGENES[origen].lower()} creada: {destino.name} ({meta['bytes']} bytes)"
               + (f" por {quien}" if quien else ""))
    _limpiar(origen)
    return _info(destino)


def crear(origen="manual", usuario=None):
    if origen not in ORIGENES:
        raise ValueError(origen)
    with _Candado():
        return _crear(origen, usuario)


# ---------------------------------------------------------------------------------------------- restaurar
def ultimo_restaurable():
    """La copia más reciente manual o automática (las «antes de restaurar» sirven para deshacer)."""
    return next((r for r in listar() if r["origen"] in ("manual", "automatico")), None)


def restaurar(nombre=None, usuario=None, forzar=False):
    """Vuelve la base al estado de la copia `nombre` (por defecto, la última). Devuelve qué se restauró."""
    with _Candado():
        if nombre is None:
            ultimo = ultimo_restaurable()
            if not ultimo:
                raise ErrorRespaldo("Todavía no hay copias para restaurar.")
            nombre = ultimo["nombre"]
        ruta = buscar(nombre)
        if ruta is None:
            raise ErrorRespaldo("No existe esa copia.")

        meta = _meta(ruta)
        if meta.get("sha256") and meta["sha256"] != _sha256(ruta):
            raise ErrorRespaldo("El archivo de esa copia está dañado o fue modificado: no se restauró.")
        if not forzar and meta.get("migraciones") and meta["migraciones"] != firma_migraciones():
            raise ErrorRespaldo(
                "Esa copia es de otra versión del sistema (cambió la estructura de la base). Para no dejar la "
                "base inconsistente, restáurela desde la terminal: python manage.py restaurar_respaldo --forzar")

        previa = _crear("seguridad", usuario)  # para poder deshacer la restauración

        args, entorno, base = _conexion()
        connections.close_all()  # que este proceso no tenga tablas tomadas mientras se reemplazan
        _ejecutar([binario("pg_restore"), *args, "--dbname", base, "--clean", "--if-exists", "--no-owner",
                   "--no-privileges", "--single-transaction", "--exit-on-error", str(ruta)],
                  entorno, "La restauración (pg_restore)")

        # Los reportes guardados en caché ya no corresponden a los datos: se invalidan.
        from reportes.cache import invalidar
        invalidar()

        quien = (usuario.get_full_name() or usuario.email) if usuario else "terminal"
        _registrar(f"Base RESTAURADA a {nombre} por {quien} (copia previa: {previa['nombre']})")
        return {"restaurado": _info(ruta), "copia_previa": previa}
