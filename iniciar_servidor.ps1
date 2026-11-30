# Script de inicio de la plataforma Equigrup (PostgreSQL + Ollama)
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Set-Location $PSScriptRoot
$py = ".\.venv\Scripts\python.exe"

Write-Host "======================================================================" -ForegroundColor Cyan
Write-Host "            INICIANDO PLATAFORMA EQUIGRUP Y ASISTENTE EQUI" -ForegroundColor Cyan
Write-Host "======================================================================" -ForegroundColor Cyan

if (-not (Test-Path $py)) {
    Write-Host "[ERROR] No existe el entorno virtual .venv (Manual de instalación, paso 4.4)." -ForegroundColor Red
    exit 1
}

# 1. PostgreSQL
Write-Host "[*] Verificando la conexión con PostgreSQL..." -ForegroundColor Yellow
& $py -c "from dotenv import load_dotenv; load_dotenv('.env'); from app.database.db import engine, descripcion_conexion; engine.connect().close(); print('[OK] Conectado a', descripcion_conexion())"
if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] No fue posible conectarse a PostgreSQL. Revise el servicio y DATABASE_URL en .env." -ForegroundColor Red
    exit 1
}

# 2. Ollama (opcional)
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Write-Host "[AVISO] Ollama no está en el PATH: Equi funcionará en modo sin IA." -ForegroundColor Yellow
} else {
    try {
        $res = Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/version" -TimeoutSec 3 -ErrorAction Stop
        Write-Host "[OK] Ollama activo (versión $($res.version))." -ForegroundColor Green
    } catch {
        Write-Host "[*] Iniciando Ollama en segundo plano..." -ForegroundColor Yellow
        Start-Process ollama -ArgumentList "serve" -WindowStyle Hidden
        Start-Sleep -Seconds 3
    }
}

# 3. Servidor web
Write-Host ""
Write-Host "[*] Sitio web:     http://127.0.0.1:8080" -ForegroundColor Green
Write-Host "[*] Portal admin:  http://127.0.0.1:8080/admin" -ForegroundColor Green
Write-Host "[*] API (Swagger): http://127.0.0.1:8080/docs" -ForegroundColor Green
Start-Process "http://127.0.0.1:8080"
& $py -m uvicorn main:app --host 127.0.0.1 --port 8080
