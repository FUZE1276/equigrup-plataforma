"""
Carga inicial de los módulos de gestión a partir de la información documental
real de Equigrup (no inventa datos):

1. CONTRATOS: extrae los números de orden de compra (OC/PO/ODC), orden de servicio
   (ODS) y contrato (C No.) que aparecen en los títulos de los informes técnicos
   registrados como proyectos, crea un contrato por número y lo vincula con sus
   proyectos. Valor y fechas quedan vacíos para completarlos desde el portal.

2. HERRAMIENTAS: registra los instrumentos y equipos que los informes técnicos
   citan como utilizados en campo. Quedan en estado "Por verificar" hasta que
   el personal confirme serial, ubicación y calibración.

3. INVENTARIO: registra los materiales que los informes citan como suministrados
   (grout epóxico ChockFast Red y Orange, brocas de carburo). La cantidad queda
   en 0 hasta el primer conteo físico, que se registra como "Ajuste".

Es idempotente: si un número de contrato o un código ya existe, no lo duplica.

Uso:  python scripts/cargar_datos_iniciales.py
"""
import re
import sys
from collections import defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(RAIZ / ".env")

from app.database.db import SessionLocal, init_db  # noqa: E402
from app.database.models import Contrato, Herramienta, ItemInventario, Proyecto  # noqa: E402

# Número de orden/contrato tal como aparece en el título del informe
_PATRONES = [
    (re.compile(r"\bODS[\s\-]*(?:No\.?\s*)?([A-Z]{0,5}-?\d{2,4}(?:-\d{2,4})?)", re.I), "Orden de servicio", "ODS {}"),
    (re.compile(r"\bODC\s+([A-Z]{2,5}\d{3,6})", re.I), "Orden de compra", "ODC {}"),
    (re.compile(r"\bOC\s*(\d{4}-\d{2,3}(?:&\d{2,3})?|\d{5,12})", re.I), "Orden de compra", "OC {}"),
    (re.compile(r"\bPO\s*(\d{4,10})", re.I), "Orden de compra", "PO {}"),
    (re.compile(r"\bC\s*No\.?\s*(\d{6,12})", re.I), "Contrato", "Contrato No. {}"),
]

# Cliente o sitio que nombra el título cuando el proyecto quedó como "Cliente General"
_SITIOS = [
    ("CENIT", "Cenit"), ("ARCELORMITTAL", "ArcelorMittal"), ("SIERRACOL", "SierraCol"),
    ("MAGNEX", "Magnex"), ("SPPB", "SPPB"), ("GRB", "GRB"), ("SIEMENS", "Siemens"),
    ("GALAN", "Planta Galán"), ("GALÁN", "Planta Galán"), ("SEBASTOPOL", "Estación Sebastopol"),
    ("LA FORTUNA", "Estación La Fortuna"), ("TGI", "TGI"), ("INEMEC", "Inemec"), ("VEOLIA", "Veolia"),
]

_ESTADO_CONTRATO = {"Completado": "Ejecutado", "En ejecución": "En ejecución", "Planificado": "Vigente"}

HERRAMIENTAS = [
    dict(codigo="HER-001", nombre="Alineador láser de ejes", categoria="Alineación láser", marca="SKF",
         modelo="TKSA 41",
         fuente="EG24-184S Informe alineación sistemas BBC-2410&2420 (anexo: certificado de calibración)"),
    dict(codigo="HER-002", nombre="Nivel láser combinado (líneas H/V autoniveladas ±4°)", categoria="Medición",
         fuente="EG24-173C, EG24-185C, EG24-188C, EG24-194C y EG25-201C"),
    dict(codigo="HER-003", nombre="Nivel de burbuja de precisión (0,05 mm/m)", categoria="Medición",
         fuente="EG24-185C, EG24-188C, EG24-199C y EG25-201C"),
    dict(codigo="HER-004", nombre="Nivel de precisión para maquinista", categoria="Medición", marca="Mitutoyo",
         modelo="960-602", fuente="EG25-202C Informe instalación placas y nivelación skids, planta Galán"),
    dict(codigo="HER-005", nombre="Calibrador Vernier (pie de rey)", categoria="Medición",
         fuente="EG25-217C Informe grout motor Waukesha 5352"),
    dict(codigo="HER-006", nombre="Herramienta eléctrica de demolición de impacto (20-50 J)", categoria="Eléctrica",
         fuente="EG24-173C, EG24-194C, EG24-198S, EG25-201C y EG25-217C"),
]

MATERIALES = [
    dict(codigo="MAT-001", nombre="Grout epóxico ChockFast Red (tricomponente)", categoria="Grout epóxico",
         unidad="kit", fuente="Informes de grout y monolitismo EG24-173C, EG24-185C, EG24-188C, EG25-201C"),
    dict(codigo="MAT-002", nombre="Grout epóxico ChockFast Orange", categoria="Grout epóxico", unidad="kit",
         fuente="Informes técnicos de anclaje con resina epóxica (ChockFast Orange)"),
    dict(codigo="MAT-003", nombre="Brocas con cabeza de carburo", categoria="Consumible", unidad="und",
         fuente="EG25-217C (perforación del grout existente)"),
]


def _contratos_en_titulo(titulo: str):
    encontrados = []
    for patron, tipo, formato in _PATRONES:
        for m in patron.finditer(titulo or ""):
            numero = formato.format(m.group(1).upper())
            if numero not in [n for n, _ in encontrados]:
                encontrados.append((numero, tipo))
    return encontrados


def _cliente(p: Proyecto) -> str:
    if p.cliente and p.cliente.strip().lower() not in ("cliente general", ""):
        return p.cliente.strip()
    t = (p.titulo or "").upper()
    for clave, nombre in _SITIOS:
        if clave in t:
            return nombre
    return "Por identificar"


def cargar_contratos(db) -> tuple[int, int]:
    por_numero = defaultdict(list)
    tipos = {}
    for p in db.query(Proyecto).order_by(Proyecto.id).all():
        for numero, tipo in _contratos_en_titulo(p.titulo):
            por_numero[numero].append(p)
            tipos[numero] = tipo
    creados = vinculados = 0
    for numero, proyectos in por_numero.items():
        contrato = db.query(Contrato).filter(Contrato.numero == numero).first()
        if not contrato:
            codigos = sorted({(p.titulo or "").split()[0] for p in proyectos})
            contrato = Contrato(
                numero=numero, tipo=tipos[numero], cliente=_cliente(proyectos[0]),
                objeto=proyectos[0].descripcion.split(". Documento")[0] if proyectos[0].descripcion else None,
                estado=_ESTADO_CONTRATO.get(proyectos[0].estado, "Vigente"),
                observaciones=("Registro inicial extraído del título del informe " + ", ".join(codigos)
                               + ". Valor y fechas por completar con la orden original."),
            )
            db.add(contrato)
            db.flush()
            creados += 1
        for p in proyectos:
            if p.contrato_id is None:
                p.contrato_id = contrato.id
                vinculados += 1
    db.commit()
    return creados, vinculados


def cargar_catalogo(db, modelo, registros, extra) -> int:
    creados = 0
    for r in registros:
        if db.query(modelo).filter(modelo.codigo == r["codigo"]).first():
            continue
        db.add(modelo(**r, **extra))
        creados += 1
    db.commit()
    return creados


def main():
    init_db()
    db = SessionLocal()
    try:
        c, v = cargar_contratos(db)
        h = cargar_catalogo(db, Herramienta, HERRAMIENTAS, {
            "estado": "Por verificar",
            "observaciones": "Equipo citado en los informes técnicos. Confirmar serial, ubicación y calibración.",
        })
        m = cargar_catalogo(db, ItemInventario, MATERIALES, {
            "cantidad": 0, "stock_minimo": 0,
            "observaciones": "Material citado en los informes técnicos. Registrar el conteo físico como 'Ajuste'.",
        })
        print(f"Contratos creados: {c} (proyectos vinculados: {v})")
        print(f"Herramientas registradas: {h}")
        print(f"Materiales registrados en inventario: {m}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
