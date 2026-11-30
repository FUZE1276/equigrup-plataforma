"""
Consultas de Equi sobre los módulos de gestión empresarial (contratos,
herramientas e inventario).

Estas respuestas se construyen directamente con los datos de PostgreSQL, sin
pasar por el modelo de lenguaje: así las cifras (stock, estados, números de
orden) son siempre exactas y la respuesta es inmediata.
"""
import re
import unicodedata

from app.database import gestion as g
from app.database.db import SessionLocal


def _norm(texto: str) -> str:
    texto = unicodedata.normalize("NFD", str(texto or ""))
    return "".join(c for c in texto if unicodedata.category(c) != "Mn").lower()


_RE_CONTRATOS = re.compile(r"\b(contratos?|ordenes? de (compra|servicio)|ods|odc)\b|\boc\s*\d")
_RE_INVENTARIO = re.compile(
    r"\b(inventario|stock|existencias?|bodega|bajo stock|materiales?( disponibles?| en bodega)?|"
    r"cuant[oa]s? (kits?|unidades|bultos))\b"
)
_RE_HERRAMIENTAS = re.compile(
    r"\b(herramientas?|equipos? de medicion|instrumentos?( de medicion)?|alineador(es)?|niveles? (laser|de precision)|"
    r"calibracion(es)?|torquimetros?)\b"
)
_RE_GESTION_VERBO = re.compile(
    r"\b(tenemos|hay|tiene|disponibles?|asignad\w*|prestad\w*|registrad\w*|inventario|estado|vencid\w*|"
    r"donde esta|quien tiene|lista\w*|cuales|cuantos?|cuantas?|muestra\w*|ver|consulta\w*)\b"
)
_RE_TECNICA = re.compile(r"\b(como se|como hago|procedimiento|para que sirve|que herramientas se (usan|necesitan)|"
                         r"necesit\w*|recomienda\w*|norma)\b")
_RE_RECURSOS = re.compile(r"\b(recursos|herramientas|materiales)\b.*\b(proyecto)\s*(?:#|n[o°.]*\s*)?(\d+)|#\s*(\d+)")
_VACIAS = {"que", "cuales", "cuantos", "cuantas", "hay", "tenemos", "tiene", "los", "las", "el", "la", "de", "del",
           "en", "con", "para", "por", "y", "a", "un", "una", "muestra", "muestrame", "lista", "listado", "ver",
           "contrato", "contratos", "orden", "ordenes", "compra", "servicio", "inventario", "stock", "herramienta",
           "herramientas", "material", "materiales", "equipos", "equipo", "estado", "disponibles", "disponible",
           "registrados", "registradas", "consultar", "dime", "cual", "es", "son", "esta", "estan", "nuestros",
           "nuestras", "equigrup", "empresa", "bodega", "actuales", "vigentes", "todos", "todas", "sobre", "me",
           "verificar", "medicion", "instrumentos", "instrumento", "cuanto", "cuanta", "queda", "quedan", "asignadas",
           "asignada", "calibracion", "vencida", "vencidas", "proyecto"}


def detectar_consulta_gestion(texto: str) -> str | None:
    """Devuelve 'contratos', 'inventario', 'herramientas' o 'recursos' si la pregunta es de gestión."""
    t = _norm(texto)
    if _RE_TECNICA.search(t):
        return None
    if re.search(r"\b(recursos|herramientas|materiales)\b", t) and re.search(r"(proyecto\s*(#|n[o°.]*)?\s*\d+|#\s*\d+)", t):
        return "recursos"
    if _RE_CONTRATOS.search(t):
        return "contratos"
    if _RE_INVENTARIO.search(t):
        return "inventario"
    if _RE_HERRAMIENTAS.search(t) and _RE_GESTION_VERBO.search(t):
        return "herramientas"
    return None


def _terminos(texto: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9\-]{3,}", _norm(texto)) if w not in _VACIAS]


def _filtrar(registros, texto, campos):
    terminos = _terminos(texto)
    if not terminos:
        return registros, False
    puntajes = []
    for r in registros:
        texto_r = _norm(" ".join(str(getattr(r, c) or "") for c in campos))
        puntajes.append((sum(1 for t in terminos if t in texto_r), r))
    mejor = max((p for p, _ in puntajes), default=0)
    if mejor == 0:
        return registros, False
    return [r for p, r in puntajes if p == mejor], True


def _num(v: float) -> str:
    return f"{v:,.0f}".replace(",", ".") if float(v).is_integer() else f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _md_contratos(db, texto):
    todos = g.listar_contratos(db)
    if not todos:
        return "No hay contratos registrados todavía en la base de datos.", []
    lista, filtrado = _filtrar(todos, texto, ("numero", "cliente", "objeto", "estado", "tipo"))
    titulo = f"### 📑 Contratos encontrados ({len(lista)})" if filtrado else f"### 📑 Contratos registrados ({len(lista)})"
    filas = []
    for c in lista[:25]:
        proyectos = ", ".join(f"#{p.id}" for p in c.proyectos) or "sin proyectos"
        valor = f" | Valor: {_num(float(c.valor))} {c.moneda}" if c.valor is not None else ""
        filas.append(f"• **{c.numero}** ({c.tipo}) — {c.cliente} | Estado: {c.estado}{valor} | Proyectos: {proyectos}")
    extra = "\n\n_Se muestran los primeros 25._" if len(lista) > 25 else ""
    return titulo + "\n\n" + "\n".join(filas) + extra, [f"Base de Datos: Contrato {c.numero}" for c in lista[:10]]


def _md_inventario(db, texto):
    t = _norm(texto)
    todos = g.listar_inventario(db, bajo_stock="bajo stock" in t or "por agotarse" in t)
    if not todos:
        return "No hay materiales registrados en el inventario (o ninguno está bajo el stock mínimo).", []
    lista, filtrado = _filtrar(todos, texto, ("codigo", "nombre", "categoria", "proveedor"))
    filas = []
    for i in lista[:30]:
        alerta = " ⚠️ bajo stock" if i.to_dict()["bajo_stock"] else ""
        filas.append(f"• **{i.codigo} – {i.nombre}**: {_num(float(i.cantidad))} {i.unidad}"
                     f" (mínimo {_num(float(i.stock_minimo))}){alerta} | {i.ubicacion or 'sin ubicación'}")
    titulo = f"### 📦 Inventario de materiales ({len(lista)} ítems{' coincidentes' if filtrado else ''})"
    return titulo + "\n\n" + "\n".join(filas), [f"Base de Datos: Inventario {i.codigo}" for i in lista[:10]]


def _md_herramientas(db, texto):
    t = _norm(texto)
    estado = None
    for e in g.ESTADOS_HERRAMIENTA:
        if _norm(e) in t or (e == "Asignada" and re.search(r"asignad|prestad|quien tiene", t)):
            estado = e
            break
    todos = g.listar_herramientas(db, estado=estado)
    if "vencid" in t:
        todos = [h for h in todos if h.to_dict()["calibracion_vencida"]]
    if not todos:
        return "No hay herramientas registradas que cumplan ese criterio.", []
    lista, filtrado = _filtrar(todos, texto, ("codigo", "nombre", "marca", "modelo", "categoria"))
    filas = []
    for h in lista[:30]:
        d = h.to_dict()
        detalle = f" — asignada al proyecto #{d['asignacion_activa']['proyecto_id']}" if d["asignacion_activa"] else ""
        marca = " ".join(x for x in (h.marca, h.modelo) if x)
        cal = f" | Próx. calibración: {d['proxima_calibracion']}" if d["proxima_calibracion"] else ""
        filas.append(f"• **{h.codigo} – {h.nombre}**{(' (' + marca + ')') if marca else ''}: {h.estado}{detalle}{cal}")
    titulo = f"### 🧰 Herramientas y equipos de medición ({len(lista)})"
    return titulo + "\n\n" + "\n".join(filas), [f"Base de Datos: Herramienta {h.codigo}" for h in lista[:10]]


def _md_recursos(db, texto):
    m = re.search(r"(?:proyecto\s*(?:#|n[o°.]*)?\s*|#\s*)(\d+)", _norm(texto))
    r = g.recursos_de_proyecto(db, int(m.group(1)))
    p = r["proyecto"]
    partes = [f"### 🔗 Recursos del proyecto #{p['id']}: {p['titulo']}"]
    partes.append(f"**Contrato:** {r['contrato']['numero']} ({r['contrato']['estado']})" if r["contrato"]
                  else "**Contrato:** sin contrato asociado")
    if r["herramientas"]:
        partes.append("**Herramientas asignadas:**\n" + "\n".join(
            f"• {a['herramienta']} — salida {a['fecha_salida']}" + (f", retorno {a['fecha_retorno']}" if a['fecha_retorno'] else " (en uso)")
            for a in r["herramientas"]))
    else:
        partes.append("**Herramientas asignadas:** ninguna registrada")
    if r["materiales_consumidos"]:
        partes.append("**Materiales consumidos:**\n" + "\n".join(
            f"• {c['nombre']}: {_num(c['cantidad'])} {c['unidad']}" for c in r["materiales_consumidos"]))
    else:
        partes.append("**Materiales consumidos:** ninguno registrado")
    return "\n\n".join(partes), [f"Base de Datos: Proyecto #{p['id']} - {p['titulo']}"]


def responder_consulta_gestion(texto: str) -> dict | None:
    """Respuesta en Markdown y fuentes, o None si la pregunta no es de gestión."""
    tipo = detectar_consulta_gestion(texto)
    if not tipo:
        return None
    db = SessionLocal()
    try:
        funcion = {"contratos": _md_contratos, "inventario": _md_inventario,
                   "herramientas": _md_herramientas, "recursos": _md_recursos}[tipo]
        respuesta, fuentes = funcion(db, texto)
        return {"tipo": tipo, "respuesta": respuesta, "fuentes": fuentes or [f"Base de Datos: módulo de {tipo}"]}
    except LookupError as e:
        return {"tipo": tipo, "respuesta": f"⚠️ {e}", "fuentes": []}
    finally:
        db.close()
