"""
Índice de archivos técnicos de Equigrup (documents/ y data/uploads/).

Centraliza la localización de documentos para la API y para el asistente:
  - Recorre las carpetas una sola vez y guarda el resultado en caché (antes se
    recorría todo el árbol por cada proyecto del catálogo).
  - Ignora temporales de Word (~$archivo.docx, *.tmp) y archivos ocultos.
  - Garantiza que nunca se sirva un archivo fuera de las carpetas permitidas.
"""
import threading
import time
import urllib.parse
from pathlib import Path

from app.database.crud import _normalizar_texto

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DOCUMENTS_DIR = BASE_DIR / "documents"
UPLOADS_DIR = BASE_DIR / "data" / "uploads"

_TTL_SEGUNDOS = 30
_lock = threading.Lock()
_cache: dict = {"momento": 0.0, "documentos": [], "uploads": []}


def _es_archivo_valido(ruta: Path) -> bool:
    nombre = ruta.name
    if nombre.startswith("~") or nombre.startswith("."):
        return False
    if ruta.suffix.lower() in ("", ".tmp", ".lnk", ".ini", ".db"):
        return False
    return ruta.is_file()


def _escanear(carpeta: Path) -> list[dict]:
    if not carpeta.exists():
        return []
    entradas = []
    for ruta in sorted(carpeta.rglob("*")):
        try:
            if not _es_archivo_valido(ruta):
                continue
        except OSError:
            continue
        entradas.append({
            "ruta": ruta,
            "nombre": ruta.name,
            "nombre_lower": ruta.name.lower(),
            "stem_lower": ruta.stem.lower(),
            "nombre_norm": _normalizar_texto(ruta.name.replace("_", " ")),
            "stem_norm": _normalizar_texto(ruta.stem.replace("_", " ")),
        })
    return entradas


def _indice() -> dict:
    with _lock:
        if time.time() - _cache["momento"] > _TTL_SEGUNDOS:
            _cache["documentos"] = _escanear(DOCUMENTS_DIR)
            _cache["uploads"] = _escanear(UPLOADS_DIR)
            _cache["momento"] = time.time()
        return _cache


def invalidar_indice() -> None:
    """Fuerza a releer las carpetas (se llama después de subir un archivo)."""
    with _lock:
        _cache["momento"] = 0.0


def _dentro_de(ruta: Path, carpeta: Path) -> bool:
    try:
        ruta.resolve().relative_to(carpeta.resolve())
        return True
    except (ValueError, OSError):
        return False


def _preferir_pdf(entradas: list[dict]) -> dict | None:
    if not entradas:
        return None
    for e in entradas:
        if e["nombre_lower"].endswith(".pdf"):
            return e
    return entradas[0]


def buscar_archivo_documento(nombre_o_ruta: str) -> Path | None:
    """
    Localiza un archivo técnico en 'documents/' o 'data/uploads/'.
    1. Ruta relativa directa (siempre dentro de las carpetas permitidas).
    2. Nombre de archivo exacto, sin distinguir mayúsculas.
    3. Mismo nombre con otra extensión (pidieron .docx y existe el .pdf, o viceversa).
    """
    if not nombre_o_ruta:
        return None
    nombre_limpio = urllib.parse.unquote(nombre_o_ruta).strip().replace("\\", "/")
    if not nombre_limpio or "\x00" in nombre_limpio:
        return None

    # 1. Ruta directa, verificando que no se salga de la carpeta (evita ../../.env)
    for carpeta in (DOCUMENTS_DIR, UPLOADS_DIR):
        candidata = carpeta / nombre_limpio
        try:
            if _dentro_de(candidata, carpeta) and _es_archivo_valido(candidata):
                return candidata
        except OSError:
            pass

    indice = _indice()
    todas = indice["documentos"] + indice["uploads"]
    nombre_base = Path(nombre_limpio).name.lower()
    if not nombre_base:
        return None

    # 2. Nombre exacto
    for e in todas:
        if e["nombre_lower"] == nombre_base:
            return e["ruta"]

    # 3. Mismo nombre sin extensión
    stem = Path(nombre_limpio).stem.lower()
    elegido = _preferir_pdf([e for e in todas if e["stem_lower"] == stem])
    return elegido["ruta"] if elegido else None


def encontrar_documento_asociado(nombre_o_titulo: str) -> str | None:
    """
    Busca en documents/ el informe (PDF o Word) que corresponde al título de un proyecto.
    Devuelve el nombre del archivo o None si el proyecto no tiene documento físico.
    """
    if not nombre_o_titulo:
        return None
    t_clean = _normalizar_texto(nombre_o_titulo.strip().replace("_", " "))
    if not t_clean:
        return None

    exactos, parciales = [], []
    for e in _indice()["documentos"]:
        if e["nombre_norm"] == t_clean or e["stem_norm"] == t_clean:
            exactos.append(e)
        elif len(t_clean) > 5 and (
            t_clean in e["nombre_norm"] or (len(e["stem_norm"]) > 5 and e["stem_norm"] in t_clean)
        ):
            parciales.append(e)

    elegido = _preferir_pdf(exactos or parciales)
    return elegido["nombre"] if elegido else None


def url_documento(nombre_archivo: str | None) -> str | None:
    """URL pública (protegida por sesión) para abrir un documento por su nombre."""
    if not nombre_archivo:
        return None
    return f"/api/documentos/{urllib.parse.quote(nombre_archivo)}"


def documento_de_proyecto(proyecto) -> str | None:
    """
    Documento asociado a un proyecto: primero el informe en documents/ que coincide
    con el título; si no existe, el primer archivo adjunto desde 'Subir Multimedia'
    (se prefieren documentos sobre fotografías).
    """
    nombre = encontrar_documento_asociado(proyecto.titulo)
    if nombre:
        return nombre
    adjuntos = [m for m in (proyecto.multimedia or []) if m.archivo_url]
    adjuntos.sort(key=lambda m: 0 if (m.tipo or "") == "documento" else 1)
    return Path(adjuntos[0].archivo_url).name if adjuntos else None
