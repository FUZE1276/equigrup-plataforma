"""
Conexión a la base de datos relacional de Equigrup (PostgreSQL).

La cadena de conexión se toma de DATABASE_URL o, si no existe, se arma con las
variables POSTGRES_HOST, POSTGRES_PORT, POSTGRES_DB, POSTGRES_USER y
POSTGRES_PASSWORD. El sistema solo admite PostgreSQL: si se configura otro
motor, se detiene con un mensaje claro.
"""
import os
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker

from app.database.config import construir_database_url  # noqa: F401  (se reexporta)


DATABASE_URL = construir_database_url()

# El tamaño del pool se ajusta por variables de entorno: los planes gratuitos de PostgreSQL
# en la nube (por ejemplo, el plan DEV de Clever Cloud) limitan el número de conexiones.
_POOL = int(os.getenv("DB_POOL_SIZE", "5"))
_OVERFLOW = int(os.getenv("DB_MAX_OVERFLOW", "10"))
engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_size=_POOL, max_overflow=_OVERFLOW,
                       pool_recycle=280, future=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _columnas_faltantes():
    """Columnas agregadas después de la primera versión del esquema (bases ya existentes)."""
    insp = inspect(engine)
    if "proyectos" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("proyectos")}
        if "contrato_id" not in cols:
            with engine.begin() as conn:
                conn.execute(text(
                    "ALTER TABLE proyectos ADD COLUMN contrato_id INTEGER "
                    "REFERENCES contratos(id) ON DELETE SET NULL"
                ))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_proyectos_contrato_id ON proyectos (contrato_id)"))


def init_db():
    from app.database import models  # noqa: F401  (registra los modelos)
    Base.metadata.create_all(bind=engine)
    _columnas_faltantes()


def descripcion_conexion() -> str:
    """Servidor y base de datos, sin credenciales (para mensajes y /api/estado)."""
    u = engine.url
    return f"PostgreSQL {u.host}:{u.port}/{u.database}"
