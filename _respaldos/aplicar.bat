@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul

REM ============================================================
REM  Aplica el paquete "Respaldos de la base de datos".
REM  Ejecutar desde Cmder haciendo doble clic o: aplicar.bat
REM  Crea una rama, copia los archivos, hace commit y push.
REM  Luego usted crea el Pull Request en GitHub.
REM ============================================================

set "RAMA=mejoras/respaldos-base-datos"
set "BASE=origin/main"

REM Carpeta del repo = carpeta que contiene a este _respaldos
set "REPO=%~dp0.."
pushd "%REPO%" || (echo No se pudo entrar a la carpeta del repo & pause & exit /b 1)

git rev-parse --is-inside-work-tree >nul 2>&1 || (echo Esto no es un repositorio git: %CD% & popd & pause & exit /b 1)

echo.
echo === 1/5  Actualizando referencias (git fetch) ===
git fetch origin || (echo Fallo el fetch & popd & pause & exit /b 1)

echo.
echo === 2/5  Creando la rama %RAMA% desde %BASE% ===
git switch -c "%RAMA%" "%BASE%" 2>nul || git switch "%RAMA%" || (echo No se pudo crear/cambiar a la rama & popd & pause & exit /b 1)

echo.
echo === 3/5  Copiando archivos ===
xcopy "%~dp0archivos\*" "%REPO%\" /E /Y /I /H >nul || (echo Fallo la copia de archivos & popd & pause & exit /b 1)

echo.
echo === 4/5  Registrando los cambios (commit) ===
git add -A
git commit -F "%~dp0mensaje.txt" || (echo Nada que confirmar o fallo el commit & popd & pause & exit /b 1)

echo.
echo === 5/5  Subiendo la rama a GitHub (push) ===
git push -u origin "%RAMA%" || (echo Fallo el push & popd & pause & exit /b 1)

echo.
echo ============================================================
echo  Listo. Ahora cree el Pull Request en GitHub:
echo    - Rama: %RAMA%
echo    - Use el texto de: %~dp0descripcion_pr.txt
echo ============================================================
popd
pause
