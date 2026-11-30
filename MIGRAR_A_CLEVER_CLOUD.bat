@echo off
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0migrar_a_clever_cloud.ps1"
echo.
echo Proceso terminado. Puede cerrar esta ventana.
pause
