"""
Construcción de la cadena de conexión a PostgreSQL.

Está separada de db.py para poder calcular la URL sin crear todavía el motor de
base de datos (lo necesitan las pruebas, que deben conectarse a una base distinta).
"""
import os
from urllib.parse import quote_plus


def construir_database_url(url: str | None = None) -> str:
    url = (url if url is not None else os.getenv("DATABASE_URL") or "").strip()
    if not url:
        host = os.getenv("POSTGRES_HOST", "127.0.0.1")
        port = os.getenv("POSTGRES_PORT", "5432")
        name = os.getenv("POSTGRES_DB", "equigrup")
        user = os.getenv("POSTGRES_USER", "equigrup")
        password = quote_plus(os.getenv("POSTGRES_PASSWORD", ""))
        url = f"postgresql+psycopg://{user}:{password}@{host}:{port}/{name}"
    # Clever Cloud y otros proveedores entregan "postgres://" o "postgresql://"
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    if not url.startswith("postgresql+psycopg://"):
        raise RuntimeError(
            "DATABASE_URL debe apuntar a PostgreSQL (postgresql://usuario:clave@servidor:5432/base). "
            "Equigrup ya no utiliza SQLite."
        )
    return url
