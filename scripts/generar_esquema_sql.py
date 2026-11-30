"""
Genera database/schema_postgresql.sql con el DDL de PostgreSQL de todas las
tablas del sistema, a partir de los modelos SQLAlchemy (fuente única del esquema).

Uso:  python scripts/generar_esquema_sql.py
"""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from sqlalchemy.dialects import postgresql  # noqa: E402
from sqlalchemy.schema import CreateIndex, CreateTable  # noqa: E402

from app.database import models  # noqa: E402,F401
from app.database.db import Base  # noqa: E402


def main():
    dialecto = postgresql.dialect()
    partes = [
        "-- Esquema relacional de la plataforma Equigrup (PostgreSQL)",
        "-- Generado automáticamente desde app/database/models.py con scripts/generar_esquema_sql.py",
        "-- Uso: psql -U equigrup -d equigrup -f database/schema_postgresql.sql",
        "",
    ]
    for tabla in Base.metadata.sorted_tables:
        partes.append(str(CreateTable(tabla).compile(dialect=dialecto)).strip() + ";")
        for indice in sorted(tabla.indexes, key=lambda i: i.name):
            partes.append(str(CreateIndex(indice).compile(dialect=dialecto)).strip() + ";")
        partes.append("")
    destino = RAIZ / "database" / "schema_postgresql.sql"
    destino.parent.mkdir(exist_ok=True)
    destino.write_text("\n".join(partes), encoding="utf-8")
    print(f"Esquema escrito en {destino} ({len(Base.metadata.tables)} tablas)")


if __name__ == "__main__":
    main()
