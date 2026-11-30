# Instala PostgreSQL 16, crea la base, migra los datos, carga los catálogos, corre las pruebas
# y ejecuta las mediciones reales del sistema (eficiencia del sistema nuevo y precisión de recuperación).
# Todo queda registrado en salida_configuracion_y_mediciones.txt
$ErrorActionPreference = "Continue"
$Raiz = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Raiz
$Log = Join-Path $Raiz "salida_configuracion_y_mediciones.txt"
Start-Transcript -Path $Log -Force | Out-Null
$Py = Join-Path $Raiz ".venv\Scripts\python.exe"
$PgBin = "C:\Program Files\PostgreSQL\16\bin"
$Cred = Join-Path $Raiz "credenciales_postgresql_LOCAL.txt"
function Paso($t) { Write-Host ""; Write-Host "==== $t ====" -ForegroundColor Cyan }
function Clave() { -join ((48..57)+(65..90)+(97..122) | Get-Random -Count 20 | ForEach-Object {[char]$_}) }

Paso "1. PostgreSQL 16"
if (-not (Test-Path "$PgBin\psql.exe")) {
    $SuperClave = Clave
    "POSTGRES_SUPERUSER=postgres`r`nPOSTGRES_SUPERUSER_PASSWORD=$SuperClave" | Set-Content -Path $Cred -Encoding utf8
    Write-Host "Instalando PostgreSQL 16 con winget (acepte el aviso de Windows si aparece)..."
    winget install -e --id PostgreSQL.PostgreSQL.16 --accept-source-agreements --accept-package-agreements --silent `
        --override "--mode unattended --unattendedmodeui minimal --superpassword $SuperClave --serverport 5432 --disable-components stackbuilder"
    if (-not (Test-Path "$PgBin\psql.exe")) { Write-Host "ERROR: PostgreSQL no quedó instalado." -ForegroundColor Red; Stop-Transcript; exit 1 }
} else {
    Write-Host "PostgreSQL ya está instalado."
    if (-not (Test-Path $Cred)) { Write-Host "ERROR: PostgreSQL ya existía y no tengo la clave de 'postgres'. Cree credenciales_postgresql_LOCAL.txt con POSTGRES_SUPERUSER_PASSWORD=<clave> y vuelva a ejecutar." -ForegroundColor Red; Stop-Transcript; exit 1 }
}
$SuperClave = ((Get-Content $Cred) | Where-Object { $_ -like "POSTGRES_SUPERUSER_PASSWORD=*" }) -replace "POSTGRES_SUPERUSER_PASSWORD=",""

Paso "2. Usuario y bases de datos"
$env:PGPASSWORD = $SuperClave
$AppClave = ((Get-Content $Cred) | Where-Object { $_ -like "EQUIGRUP_DB_PASSWORD=*" }) -replace "EQUIGRUP_DB_PASSWORD=",""
if (-not $AppClave) { $AppClave = Clave; Add-Content -Path $Cred -Value "EQUIGRUP_DB_PASSWORD=$AppClave" -Encoding utf8 }
$existe = & "$PgBin\psql.exe" -U postgres -h 127.0.0.1 -tAc "SELECT 1 FROM pg_roles WHERE rolname='equigrup'"
if ($existe -ne "1") { & "$PgBin\psql.exe" -U postgres -h 127.0.0.1 -c "CREATE USER equigrup WITH PASSWORD '$AppClave';" }
else { & "$PgBin\psql.exe" -U postgres -h 127.0.0.1 -c "ALTER USER equigrup WITH PASSWORD '$AppClave';" }
foreach ($db in @("equigrup","equigrup_test")) {
    $hay = & "$PgBin\psql.exe" -U postgres -h 127.0.0.1 -tAc "SELECT 1 FROM pg_database WHERE datname='$db'"
    if ($hay -ne "1") { & "$PgBin\psql.exe" -U postgres -h 127.0.0.1 -c "CREATE DATABASE $db OWNER equigrup;" } else { Write-Host "La base $db ya existe." }
}
Remove-Item Env:PGPASSWORD

Paso "3. Archivo .env"
$Url = "DATABASE_URL=postgresql://equigrup:$AppClave@127.0.0.1:5432/equigrup"
$lineas = @(); if (Test-Path ".env") { $lineas = Get-Content ".env" | Where-Object { $_ -notlike "DATABASE_URL=*" } }
$lineas += $Url
[System.IO.File]::WriteAllLines((Join-Path $Raiz ".env"), [string[]]$lineas, (New-Object System.Text.UTF8Encoding($false)))
Write-Host "DATABASE_URL configurada en .env (la clave no se muestra)."

Paso "4. Dependencias de Python"
& $Py -m pip install --disable-pip-version-check -q "psycopg[binary]==3.3.9"
& $Py -c "import psycopg; print('psycopg', psycopg.__version__)"

Paso "5. Migración de SQLite a PostgreSQL"
& $Py scripts\migrar_sqlite_a_postgres.py --sqlite data\equigrup.db

Paso "6. Carga de catálogos iniciales"
& $Py scripts\cargar_datos_iniciales.py

Paso "7. Pruebas automatizadas"
& $Py tests\test_api.py

Paso "8. Ollama"
$ollama = Get-Command ollama -ErrorAction SilentlyContinue
if ($ollama) { ollama list } else { Write-Host "Ollama no está en el PATH: Equi responderá en modo de respaldo." }

Paso "9. Medición real del sistema nuevo (eficiencia)"
& $Py evaluacion\eficiencia\medir_sistema_local.py --repeticiones 5

Paso "10. Precisión de recuperación (30 preguntas, k = 4)"
& $Py evaluacion\recuperacion\evaluar_recuperacion.py --k 4

Paso "FIN"
Write-Host "Terminado. Revise salida_configuracion_y_mediciones.txt"
Stop-Transcript | Out-Null
