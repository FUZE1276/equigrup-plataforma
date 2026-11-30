# Copia la base PostgreSQL local (equigrup) a PostgreSQL en Clever Cloud y deja el sistema apuntando allá.
# Pide la URI de conexión del add-on (la clave no se muestra ni se guarda en el registro).
$ErrorActionPreference = "Continue"
$Raiz = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Raiz
$Py = Join-Path $Raiz ".venv\Scripts\python.exe"
$PgBin = "C:\Program Files\PostgreSQL\16\bin"
function Paso($t) { Write-Host ""; Write-Host "==== $t ====" -ForegroundColor Cyan }

Paso "1. URI de Clever Cloud"
Write-Host "En la consola de Clever Cloud abra el add-on PostgreSQL, pestaña 'Add-on dashboard',"
Write-Host "copie 'Connection URI' (empieza por postgresql://) y péguela aquí con clic derecho."
$Uri = Read-Host "Connection URI"
$Uri = $Uri.Trim()
if ($Uri -notmatch '^postgres(ql)?://') { Write-Host "La URI no es válida." -ForegroundColor Red; exit 1 }

Paso "2. Respaldo de la base local"
$LocalUrl = ((Get-Content ".env") | Where-Object { $_ -like "DATABASE_URL=*" } | Select-Object -First 1) -replace "^DATABASE_URL=",""
$Dump = Join-Path $Raiz "data\respaldo_equigrup_local.dump"
& "$PgBin\pg_dump.exe" --dbname="$LocalUrl" -F c --no-owner --no-acl -f "$Dump"
if (-not (Test-Path $Dump)) { Write-Host "No se pudo crear el respaldo." -ForegroundColor Red; exit 1 }
Write-Host ("Respaldo creado: " + (Get-Item $Dump).Length + " bytes")

Paso "3. Restauración en Clever Cloud"
& "$PgBin\pg_restore.exe" --dbname="$Uri" --no-owner --no-acl --clean --if-exists "$Dump"

Paso "4. Verificación de conteos (local frente a Clever Cloud)"
$Verif = @'
import sys
from sqlalchemy import create_engine, text
from app.database.config import construir_database_url
tablas = ["usuarios","proyectos","multimedia","publicaciones_blog","codigos_recuperacion",
          "contratos","herramientas","asignaciones_herramienta","inventario","movimientos_inventario"]
a = create_engine(construir_database_url(sys.argv[1])); b = create_engine(construir_database_url(sys.argv[2]), pool_size=1, max_overflow=0)
ok = True
print(f"{'Tabla':26}{'Local':>8}{'Clever':>8}")
with a.connect() as ca, b.connect() as cb:
    for t in tablas:
        x = ca.execute(text(f"SELECT count(*) FROM {t}")).scalar(); y = cb.execute(text(f"SELECT count(*) FROM {t}")).scalar()
        ok &= (x == y); print(f"{t:26}{x:>8}{y:>8}  {'OK' if x == y else 'DIFERENTE'}")
print("VERIFICACION_OK" if ok else "VERIFICACION_FALLO")
'@
$Verif | Set-Content -Path (Join-Path $Raiz "data\_verificar_clever.py") -Encoding utf8
$env:PYTHONPATH = $Raiz
$out = & $Py "data\_verificar_clever.py" "$LocalUrl" "$Uri"
$out | ForEach-Object { Write-Host $_ }
Remove-Item (Join-Path $Raiz "data\_verificar_clever.py") -ErrorAction SilentlyContinue
if (-not ($out -match "VERIFICACION_OK")) { Write-Host "Los conteos no coinciden: el .env NO se modificó." -ForegroundColor Red; exit 1 }

Paso "5. Archivo .env"
$lineas = Get-Content ".env" | Where-Object { $_ -notlike "DATABASE_URL=*" -and $_ -notlike "DATABASE_URL_LOCAL=*" -and $_ -notlike "TEST_DATABASE_URL=*" -and $_ -notlike "DB_POOL_SIZE=*" -and $_ -notlike "DB_MAX_OVERFLOW=*" }
$TestUrl = $LocalUrl -replace '/equigrup$', '/equigrup_test'
$lineas += "DATABASE_URL=$Uri"
$lineas += "DATABASE_URL_LOCAL=$LocalUrl"
$lineas += "TEST_DATABASE_URL=$TestUrl"
$lineas += "DB_POOL_SIZE=2"
$lineas += "DB_MAX_OVERFLOW=1"
[System.IO.File]::WriteAllLines((Join-Path $Raiz ".env"), [string[]]$lineas, (New-Object System.Text.UTF8Encoding($false)))
Write-Host "El sistema ahora usa PostgreSQL en Clever Cloud (la copia local queda como respaldo en DATABASE_URL_LOCAL)."

Paso "6. Prueba de arranque contra Clever Cloud"
& $Py -c "import main; from app.database.db import descripcion_conexion, SessionLocal; from app.database import models; s=SessionLocal(); print(descripcion_conexion()); print('proyectos:', s.query(models.Proyecto).count(), '| contratos:', s.query(models.Contrato).count(), '| herramientas:', s.query(models.Herramienta).count())"

Paso "7. Pruebas automatizadas (base de pruebas local)"
& $Py tests\test_api.py

Paso "FIN"
