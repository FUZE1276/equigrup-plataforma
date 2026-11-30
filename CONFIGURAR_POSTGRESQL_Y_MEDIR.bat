@echo off
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0configurar_postgresql_y_medir.ps1"
echo.
echo Proceso terminado. Puede cerrar esta ventana.
pause
