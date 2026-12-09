@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Usuarios en la base local:
echo.
python listar_usuarios.py
echo.
pause
