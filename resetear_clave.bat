@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Resetea la contrasena de un usuario. La nueva clave se escribe aqui (no queda guardada en ningun lado).
echo.
set /p CORREO="Correo del usuario: "
python manage.py changepassword "%CORREO%"
echo.
pause
