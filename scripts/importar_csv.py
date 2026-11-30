"""
Importa herramientas, materiales de inventario o contratos desde un archivo CSV
(plantillas en data/plantillas/). Aplica las mismas validaciones que la API.

Uso:
    python scripts/importar_csv.py herramientas data/plantillas/herramientas.csv
    python scripts/importar_csv.py inventario   mi_inventario.csv
    python scripts/importar_csv.py contratos    contratos.csv

- Las filas cuyo código o número ya existe se actualizan (no se duplican).
- En inventario, la columna "cantidad" de un material nuevo se registra como
  saldo inicial; para uno existente se registra como "Ajuste" (conteo físico).
- Las filas de ejemplo de las plantillas ("Fila de ejemplo") se omiten.
"""
import csv
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(RAIZ / ".env")

from app.database import gestion as g  # noqa: E402
from app.database.db import SessionLocal, init_db  # noqa: E402
from app.database.models import Contrato, Herramienta, ItemInventario  # noqa: E402


def _fila_limpia(fila: dict) -> dict:
    datos = {}
    for k, v in fila.items():
        if k is None:
            continue
        v = (v or "").strip()
        if v and v != "AAAA-MM-DD":
            datos[k.strip()] = v
    return datos


def importar(tipo: str, ruta: Path) -> None:
    init_db()
    db = SessionLocal()
    creados = actualizados = errores = 0
    try:
        with open(ruta, newline="", encoding="utf-8-sig") as f:
            for n, fila in enumerate(csv.DictReader(f), start=2):
                datos = _fila_limpia(fila)
                if not datos or "fila de ejemplo" in datos.get("observaciones", "").lower():
                    continue
                try:
                    if tipo == "herramientas":
                        existente = db.query(Herramienta).filter(Herramienta.codigo == datos.get("codigo")).first()
                        if existente:
                            g.actualizar_herramienta(db, existente.id, datos); actualizados += 1
                        else:
                            g.crear_herramienta(db, datos); creados += 1
                    elif tipo == "inventario":
                        existente = db.query(ItemInventario).filter(ItemInventario.codigo == datos.get("codigo")).first()
                        cantidad = datos.pop("cantidad", None)
                        if existente:
                            g.actualizar_item(db, existente.id, datos)
                            if cantidad is not None:
                                g.registrar_movimiento(db, existente.id, "Ajuste", cantidad, responsable="Importación CSV",
                                                       observaciones=f"Conteo físico importado de {ruta.name}")
                            actualizados += 1
                        else:
                            g.crear_item(db, {**datos, "cantidad": cantidad}, responsable="Importación CSV"); creados += 1
                    else:
                        existente = db.query(Contrato).filter(Contrato.numero == datos.get("numero")).first()
                        if existente:
                            g.actualizar_contrato(db, existente.id, datos); actualizados += 1
                        else:
                            g.crear_contrato(db, datos); creados += 1
                except (ValueError, LookupError) as e:
                    db.rollback()
                    errores += 1
                    print(f"  Fila {n}: {e}")
    finally:
        db.close()
    print(f"{tipo}: {creados} creados, {actualizados} actualizados, {errores} con error.")


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("herramientas", "inventario", "contratos"):
        sys.exit(__doc__)
    importar(sys.argv[1], Path(sys.argv[2]))
