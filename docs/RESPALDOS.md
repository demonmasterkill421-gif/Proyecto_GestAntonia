# Respaldos de la base de datos

Copias de seguridad de **toda** la información del sistema (usuarios, ventas, asistencia, precios,
reservas, etc.). Pensado para que la administradora pueda respaldar y restaurar sin ayuda técnica.

## Qué hace

- **Respaldo manual:** botón **«Crear respaldo ahora»** en el panel → *Respaldos*.
- **Respaldo automático:** una copia cada 24 h (ver más abajo cómo se programa).
- **Restaurar:** botón **«Restaurar último respaldo»**. Vuelve al respaldo más reciente.
  Antes de reemplazar los datos, el sistema guarda **solo** una copia del estado actual
  (tipo `previo`), por si la restauración sale mal.

Solo la **administradora** puede ver y usar esta pantalla (`/api/respaldos/` exige rol ADMIN).

## Dónde se guardan

En la carpeta `RESPALDOS_DIR` del `.env`. Si no se define, se usa una carpeta `respaldos`
**junto** al proyecto (en el servidor: `/opt/gestantonia/respaldos`). Esa carpeta:

- queda **fuera** de lo que publica Nginx (no es descargable desde internet);
- **no** se sube a GitHub (`.gitignore` ignora `*.dump` y `gestantonia_*.sqlite3`).

Nombre de archivo: `gestantonia_AAAAMMDD_HHMMSS_<tipo>.dump` (o `.sqlite3` en desarrollo).
`tipo` = `manual` · `auto` (los de cada 24 h) · `previo` (de seguridad, antes de restaurar).

Se conservan los **últimos 7** respaldos automáticos (ajustable con `RESPALDOS_CONSERVAR`) y las
últimas 3 copias `previo`. Los respaldos **manuales no se borran solos**.

## Respaldo automático cada 24 h

### Servidor (Hostinger / AWS, con systemd) — automático
El script `deploy/deploy_gestantonia.sh` ya instala un **timer de systemd** que corre todos los días
a las **03:30**. Comprobar:

```bash
systemctl status gestantonia-respaldo.timer     # ¿activo?
systemctl list-timers gestantonia-respaldo.timer
sudo systemctl start gestantonia-respaldo.service   # forzar uno ahora, para probar
```

### Servidor sin systemd — con cron
```bash
crontab -u gestantonia -e
# agregar esta línea (03:30 todos los días):
30 3 * * * cd /opt/gestantonia/app && /opt/gestantonia/venv/bin/python manage.py respaldar_bd --tipo auto >> /opt/gestantonia/respaldos/cron.log 2>&1
```
En el panel de Hostinger también existe «Cron Jobs»: use el mismo comando.

### Equipo local (Windows) — Programador de tareas
1. Abrir **Programador de tareas** → *Crear tarea básica* → diaria.
2. Acción → *Iniciar un programa*:
   - Programa: `C:\ruta\al\proyecto\venv\Scripts\python.exe`
   - Argumentos: `manage.py respaldar_bd --tipo auto`
   - Iniciar en: `C:\Users\...\GestAntonia_Django`
3. Para que encuentre `pg_dump`, defina en el `.env`:
   `PG_BIN_DIR=C:\Program Files\PostgreSQL\16\bin`

## Requisitos

- Deben existir `pg_dump` y `pg_restore` (vienen con PostgreSQL). En Linux suelen estar en el PATH;
  en Windows, indique su carpeta con `PG_BIN_DIR` en el `.env`.
- El usuario de la base (`DB_USER`) debe poder leer y restaurar la base `DB_NAME`.

## Notas de seguridad

- Un respaldo es una copia **completa** de los datos del negocio: guárdelos en un lugar seguro y,
  idealmente, copie la carpeta `respaldos/` a otro disco o a la nube cada cierto tiempo.
- La restauración es **destructiva**: reemplaza los datos actuales. Por eso el panel pide escribir
  `RESTAURAR` para confirmar y el sistema hace una copia `previo` justo antes.
