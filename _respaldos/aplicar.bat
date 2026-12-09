@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul

REM ============================================================
REM  Aplica el paquete "Respaldos de la base de datos".
REM  Ejecutar desde Cmder haciendo doble clic o: aplicar.bat
REM  Crea/usa la rama, copia los archivos, hace commit y push.
REM  Luego usted crea (o actualiza) el Pull Request en GitHub.
REM ============================================================

set "RAMA=mejoras/respaldos-base-datos"
set "BASE=origin/main"

REM Carpeta del repo = carpeta que contiene a este _respaldos
set "REPO=%~dp0.."
pushd "%REPO%" || (echo No se pudo entrar a la carpeta del repo & pause & exit /b 1)

git rev-parse --is-inside-work-tree >nul 2>&1 || (echo Esto no es un repositorio git: %CD% & popd & pause & exit /b 1)

echo.
echo === 1/6  Actualizando referencias (git fetch) ===
git fetch origin || (echo Fallo el fetch & popd & pause & exit /b 1)

echo.
echo === 2/6  Creando/usando la rama %RAMA% (desde %BASE% si es nueva) ===
git switch -c "%RAMA%" "%BASE%" 2>nul || git switch "%RAMA%" || (echo No se pudo crear/cambiar a la rama & popd & pause & exit /b 1)

echo.
echo === 3/6  Copiando archivos ===
xcopy "%~dp0archivos\*" "%REPO%\" /E /Y /I /H >nul || (echo Fallo la copia de archivos & popd & pause & exit /b 1)

echo.
echo === 4/6  Instalando el workflow de CI (PostgreSQL) ===
if not exist ".github\workflows" mkdir ".github\workflows"
copy /Y "%~dp0ci_tests_yml.txt" ".github\workflows\tests.yml" >nul || (echo Fallo al copiar el workflow de CI & popd & pause & exit /b 1)

echo.
echo === 5/6  Registrando los cambios (commit) ===
git add -A
git commit -F "%~dp0mensaje.txt" || (echo Nada que confirmar o fallo el commit & popd & pause & exit /b 1)

echo.
echo === 6/6  Subiendo la rama a GitHub (push) ===
git push -u origin "%RAMA%" || (echo Fallo el push & popd & pause & exit /b 1)

echo.
echo ============================================================
echo  Listo. En GitHub, el Pull Request de la rama:
echo    %RAMA%
echo  volvera a correr el CI (ahora sobre PostgreSQL) y deberia quedar verde.
echo  Si el PR es nuevo, use el texto de: %~dp0descripcion_pr.txt
echo ============================================================
popd
pause
