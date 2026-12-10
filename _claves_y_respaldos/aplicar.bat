@echo off
chcp 65001 >nul
setlocal EnableExtensions
rem Sube a GitHub: cambio masivo de contraseñas y respaldos de la base (manual, cada 24 h y restaurar).
rem Ejecutar desde Cmder, estando en la carpeta GestAntonia_Django:  _claves_y_respaldos\aplicar.bat

set "RAMA=mejoras/claves-y-respaldos"
set "BASE=8bc6915"
set "ORIGEN=origin/main"
set "PAQUETE=%~dp0"
set "ARCHIVOS=README.md deploy/deploy_gestantonia.sh frontend/src/App.jsx frontend/src/api/respaldos.api.js frontend/src/components/Sidebar.jsx frontend/src/pages/administrador/main/MainAdmin.jsx frontend/src/pages/administrador/respaldos/Respaldos.jsx gestantonia/settings.py gestantonia/urls.py pruebas_es3/test_finales.py reservas/tests/test_demo.py respaldos/__init__.py respaldos/api.py respaldos/apps.py respaldos/management/__init__.py respaldos/management/commands/__init__.py respaldos/management/commands/respaldar.py respaldos/management/commands/restaurar_respaldo.py respaldos/servicio.py respaldos/tests.py respaldos/urls.py usuarios/claves.py usuarios/management/commands/cargar_datos_demo.py usuarios/management/commands/rotar_claves.py usuarios/tests_rotar_claves.py"

cd /d "%~dp0.."
git rev-parse --show-toplevel >nul 2>&1 || (
  echo [ERROR] No encuentro git o esta carpeta no es el repositorio. Ejecuta el archivo desde Cmder,
  echo         dentro de la carpeta GestAntonia_Django.
  goto :fin_error
)

for /f %%s in ('git status --porcelain --untracked-files=no') do (
  echo [ERROR] Tienes cambios sin guardar en el repositorio. Haz commit o "git stash" y vuelve a ejecutar.
  goto :fin_error
)

echo Descargando las ramas de GitHub...
git fetch origin || goto :fin_error

git cat-file -e %BASE%^^{commit} 2>nul || (
  echo [ERROR] No encuentro el commit base %BASE%. Avisa a Claude.
  goto :fin_error
)
git diff --quiet %BASE% %ORIGEN% -- %ARCHIVOS% || (
  echo [ERROR] Alguien cambio en main alguno de estos archivos despues de preparar el paquete.
  echo         No se aplico nada. Pidele a Claude que lo actualice.
  git diff --stat %BASE% %ORIGEN% -- %ARCHIVOS%
  goto :fin_error
)

git rev-parse --verify --quiet %RAMA% >nul && (
  echo [ERROR] Ya existe una rama local llamada %RAMA%. Borrala con: git branch -D %RAMA%
  goto :fin_error
)

git checkout -b %RAMA% %ORIGEN% || goto :fin_error
robocopy "%PAQUETE%archivos" "." /E /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 (
  echo [ERROR] No se pudieron copiar los archivos.
  goto :fin_error
)
git add -- %ARCHIVOS% || goto :fin_error
git commit -q -F "%PAQUETE%mensaje.txt" || goto :fin_error
git push -u origin %RAMA% || goto :fin_error

set "ENLACE=https://github.com/demonmasterkill421-gif/Proyecto_GestAntonia/compare/main...%RAMA%?expand=1"
echo.
echo ============================================================
echo  Listo: rama %RAMA% subida.
echo  Abre este enlace para crear el Pull Request:
echo  %ENLACE%
echo  (la descripcion del PR se abre en el Bloc de notas: copiala y pegala)
echo ============================================================
start "" "%ENLACE%"
copy /y "%PAQUETE%descripcion_pr.txt" "%TEMP%\descripcion_pr_gestantonia.txt" >nul
start "" notepad "%TEMP%\descripcion_pr_gestantonia.txt"
(goto) 2>nul & rmdir /s /q "%PAQUETE%"
exit /b 0

:fin_error
echo.
echo No se subio nada a GitHub.
exit /b 1
