"""
Migra los datos de la antigua base SQLite (data/equigrup.db) a PostgreSQL.

Uso (desde la carpeta del proyecto, con el .env configurado para PostgreSQL):
    python scripts/migrar_sqlite_a_postgres.py
    python scripts/migrar_sqlite_a_postgres.py --sqlite ruta/a/equigrup.db --reemplazar

- Crea el esquema completo en PostgreSQL (incluidas las tablas de contratos,
  herramientas e inventario).
- Copia usuarios, proyectos, multimedia, publicaciones del blog y códigos de
  recuperación conservando los mismos id, y ajusta las secuencias. Con
  --reemplazar, todas las tablas de PostgreSQL se vacían antes de copiar.
- Después ejecute scripts/cargar_datos_iniciales.py para los módulos de gestión.
- Verifica al final que el número de registros coincide en ambas bases.
- Solo lee el archivo SQLite (con el módulo estándar sqlite3); la aplicación ya
  no depende de SQLite.
"""
import argparse
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(RAIZ / ".env")

from sqlalchemy import DateTime, Date, text  # noqa: E402

from app.database.db import Base, engine, init_db, descripcion_conexion  # noqa: E402

TABLAS = ["usuarios", "contratos", "proyectos", "multimedia", "publicaciones_blog", "codigos_recuperacion"]


def _convertir(valor, tipo):
    if valor is None:
        return None
    if isinstance(tipo, DateTime) and isinstance(valor, str):
        for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S"):
            try:
                return datetime.strptime(valor, fmt)
            except ValueError:
                pass
    if isinstance(tipo, Date) and isinstance(valor, str):
        return datetime.strptime(valor[:10], "%Y-%m-%d").date()
    return valor


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sqlite", default=str(RAIZ / "data" / "equigrup.db"), help="Archivo SQLite de origen")
    ap.add_argument("--reemplazar", action="store_true",
                    help="Vacía las tablas de PostgreSQL antes de copiar (si ya tienen datos)")
    args = ap.parse_args()

    origen = Path(args.sqlite)
    if not origen.is_file():
        sys.exit(f"No se encontró la base SQLite de origen: {origen}")

    print(f"Origen : SQLite {origen}")
    print(f"Destino: {descripcion_conexion()}")
    init_db()

    src = sqlite3.connect(str(origen))
    src.row_factory = sqlite3.Row
    tablas_origen = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}

    with engine.begin() as conn:
        ocupadas = [t.name for t in Base.metadata.sorted_tables
                    if conn.execute(text(f"SELECT COUNT(*) FROM {t.name}")).scalar()]
        if ocupadas and not args.reemplazar:
            # El servidor crea el usuario administrador al arrancar: si es lo único que hay, se reemplaza.
            solo_admin = ocupadas == ["usuarios"] and conn.execute(text("SELECT COUNT(*) FROM usuarios")).scalar() == 1
            if not solo_admin:
                sys.exit(f"PostgreSQL ya tiene datos en: {', '.join(ocupadas)}. Use --reemplazar para sobrescribirlos.")
        # Se vacían todas las tablas del sistema (incluidas las de gestión) para partir de un estado limpio
        todas = [t.name for t in reversed(Base.metadata.sorted_tables)]
        conn.execute(text("TRUNCATE " + ", ".join(todas) + " RESTART IDENTITY CASCADE"))

        resumen = []
        for nombre in TABLAS:
            tabla = Base.metadata.tables[nombre]
            if nombre not in tablas_origen:
                resumen.append((nombre, 0, 0))
                continue
            columnas_origen = {r[1] for r in src.execute(f"PRAGMA table_info({nombre})")}
            columnas = [c for c in tabla.columns if c.name in columnas_origen]
            filas = []
            for fila in src.execute(f"SELECT * FROM {nombre} ORDER BY id"):
                filas.append({c.name: _convertir(fila[c.name], c.type) for c in columnas})
            if filas:
                conn.execute(tabla.insert(), filas)
            conn.execute(text(
                f"SELECT setval(pg_get_serial_sequence('{nombre}', 'id'), "
                f"COALESCE((SELECT MAX(id) FROM {nombre}), 0) + 1, false)"
            ))
            destino = conn.execute(text(f"SELECT COUNT(*) FROM {nombre}")).scalar()
            resumen.append((nombre, len(filas), destino))

    print("\nTabla                  SQLite  PostgreSQL")
    correcto = True
    for nombre, n_origen, n_destino in resumen:
        marca = "OK" if n_origen == n_destino else "DIFERENCIA"
        correcto &= n_origen == n_destino
        print(f"{nombre:<22} {n_origen:>6}  {n_destino:>10}  {marca}")
    print("\nMigración completada correctamente." if correcto else "\nATENCIÓN: hay diferencias en el conteo.")
    sys.exit(0 if correcto else 1)


if __name__ == "__main__":
    main()
