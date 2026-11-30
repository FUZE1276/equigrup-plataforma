@echo off
chcp 65001 > nul
title Servidor Equigrup (PostgreSQL + Ollama)
color 0B
cd /d "%~dp0"

echo ======================================================================
echo            INICIANDO PLATAFORMA EQUIGRUP Y ASISTENTE EQUI
echo ======================================================================
echo.

REM 1. Entorno virtual de Python
if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] No existe el entorno virtual .venv. Siga el Manual de instalacion, paso 4.4.
    pause
    exit /b 1
)

REM 2. Base de datos PostgreSQL (datos del archivo .env)
echo [*] Verificando la conexion con PostgreSQL...
".venv\Scripts\python.exe" -c "from dotenv import load_dotenv; load_dotenv('.env'); from app.database.db import engine, descripcion_conexion; engine.connect().close(); print('[OK] Conectado a', descripcion_conexion())"
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] No fue posible conectarse a PostgreSQL.
    echo         Verifique que el servicio de PostgreSQL este iniciado y revise DATABASE_URL
    echo         o las variables POSTGRES_* del archivo .env.
    pause
    exit /b 1
)

REM 3. Ollama (opcional: sin Ollama, Equi funciona en modo sin IA)
where ollama >nul 2>nul
if %ERRORLEVEL% NEQ 0 (
    echo [AVISO] Ollama no esta en el PATH. Equi funcionara en modo sin IA.
) else (
    curl -s http://127.0.0.1:11434/api/version >nul 2>nul
    if errorlevel 1 (
        echo [*] Iniciando el servicio de Ollama en segundo plano...
        start "" /min ollama serve
        timeout /t 3 /nobreak > nul
    ) else (
        echo [OK] Ollama activo.
    )
)

REM 4. Servidor web
echo.
echo [*] Sitio web:     http://127.0.0.1:8080
echo [*] Portal admin:  http://127.0.0.1:8080/admin
echo [*] API (Swagger): http://127.0.0.1:8080/docs
echo Presione Ctrl+C para detener el servidor.
echo ======================================================================
start http://127.0.0.1:8080
".venv\Scripts\python.exe" -m uvicorn main:app --host 127.0.0.1 --port 8080
pause
