"""
Asistente Equi: orquesta la Base de Datos de proyectos, los manuales técnicos (RAG)
y el modelo de lenguaje local (Ollama) para responder cada consulta.

Flujo de una consulta:
  1. Se clasifica la intención: catálogo de proyectos, duda técnica o acción (crear/editar).
  2. Se reúne el contexto real: proyectos coincidentes y/o fragmentos de manuales.
  3. Ollama redacta la respuesta usando únicamente ese contexto.
  4. Si Ollama no está disponible, Equi responde igualmente con los datos reales
     de la base de datos y de los manuales (modo sin IA).
"""
import inspect
import json
import os
import re
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")

try:
    import ollama
except Exception:  # el sistema sigue funcionando sin la librería (modo sin IA)
    ollama = None

from app.rag.buscar_documentos import buscar_contexto
from app.rag.documentos import (
    DOCUMENTS_DIR,
    documento_de_proyecto,
    encontrar_documento_asociado,  # se reexporta para compatibilidad con main.py
    url_documento,
)
from app.database.db import SessionLocal
from app.database.crud import (
    buscar_proyectos_por_texto,
    contar_proyectos_por_estado,
    detectar_filtro_estado,
    extraer_id_proyecto,
    menciona_proyectos,
    normalizar_estado,
    _normalizar_texto,
)
from app.tools.gestion_tools import responder_consulta_gestion
from app.tools.project_tools import (
    actualizar_datos_proyecto,
    registrar_nuevo_proyecto,
    buscar_proyectos_en_bd
)

NOMBRE_ASISTENTE = "Equi"
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434")
MODELO_OLLAMA = os.getenv("OLLAMA_MODEL", "llama3.2:latest")
OLLAMA_NUM_CTX = int(os.getenv("OLLAMA_NUM_CTX", "8192"))
OLLAMA_TIMEOUT = float(os.getenv("OLLAMA_TIMEOUT", "240"))

MAX_TURNOS_HISTORIAL = 6
MAX_PROYECTOS_DETALLADOS = 8


def obtener_cliente_ollama():
    """Retorna una instancia configurada del cliente de Ollama."""
    if ollama is None:
        return None
    try:
        return ollama.Client(host=OLLAMA_HOST, timeout=OLLAMA_TIMEOUT)
    except Exception as e:
        print(f"[!] Error inicializando cliente Ollama ({OLLAMA_HOST}): {e}", flush=True)
        return None


def estado_ollama() -> dict:
    """Diagnóstico rápido para /api/estado: ¿Ollama responde y el modelo está descargado?"""
    info = {"disponible": False, "modelo": MODELO_OLLAMA, "modelo_descargado": False, "host": OLLAMA_HOST}
    if ollama is None:
        info["detalle"] = "La librería 'ollama' no está instalada en el entorno."
        return info
    try:
        cliente = ollama.Client(host=OLLAMA_HOST, timeout=4)
        respuesta = cliente.list()
        modelos = _campo(respuesta, "models", []) or []
        nombres = [str(_campo(m, "model", "") or _campo(m, "name", "")) for m in modelos]
        base = MODELO_OLLAMA.split(":")[0]
        info["disponible"] = True
        info["modelo_descargado"] = any(n == MODELO_OLLAMA or n.split(":")[0] == base for n in nombres)
    except Exception as e:
        info["detalle"] = f"Ollama no responde en {OLLAMA_HOST} ({type(e).__name__})."
    return info


SYSTEM_PROMPT = f"""Eres {NOMBRE_ASISTENTE}, el asistente de ingeniería mecánica y operaciones oficial de Equigrup.
Tu misión es asesorar a ingenieros y técnicos en procedimientos de montaje industrial, normas (API 686), pernos de anclaje, dosificación e inyección de grout epóxico, alineación y nivelación de precisión, y en el catálogo de obras y proyectos de Equigrup.

REGLAS OBLIGATORIAS:
1. SI LA CONSULTA ES SOBRE PROYECTOS, OBRAS, ESTADOS O CLIENTES DE EQUIGRUP:
   - Responde ÚNICA Y EXCLUSIVAMENTE con la información de la sección 'BASE DE DATOS OFICIAL DE PROYECTOS EQUIGRUP' del contexto.
   - CIFRAS: usa siempre las cantidades exactas de la línea 'Resumen General' (total y cantidad por estado). Nunca calcules ni supongas otras cifras.
   - Si se pregunta por un estado que aparece con 0 proyectos o que no aparece en el resumen, dilo con claridad y menciona el balance general real.
   - Si la lista mostrada es parcial (el contexto lo indica), acláralo y da el total real.
   - ARCHIVOS Y DOCUMENTOS ADJUNTOS:
     * Si un proyecto indica 'DOCUMENTO ASOCIADO' con un enlace, copia ese enlace Markdown tal cual: `[📄 Abrir: nombre_archivo](/api/documentos/nombre_archivo)`.
     * Si indica 'DOCUMENTO ASOCIADO: Ninguno', escribe: `📄 Documento: Sin archivo físico adjunto en el servidor` y NUNCA generes enlaces ni inventes archivos.
     * NUNCA asocies manuales técnicos (Chockfast Red, API 686, etc.) como si fueran el informe de un proyecto.
   - NUNCA inventes proyectos, clientes, fechas ni cifras que no estén en el contexto.

2. SI EL USUARIO PREGUNTA CÓMO REALIZAR UN PROCEDIMIENTO O TIENE UNA DUDA TÉCNICA DE INGENIERÍA:
   - Responde con base en la sección 'MANUALES TÉCNICOS' del contexto, de forma clara y estructurada con pasos ordenados (1, 2, 3...) o viñetas.
   - Explica herramientas necesarias, precauciones de seguridad, dosificación, tiempos de curado y normatividad aplicable cuando el contexto lo contenga.
   - Cita el documento de referencia con su enlace Markdown: `[📄 Ver Manual: Nombre_Archivo](enlace indicado en la fuente)`.
   - Si el contexto no contiene la respuesta, dilo con honestidad y da solo recomendaciones generales de buena práctica, aclarando que no provienen de los manuales de Equigrup.

3. NUNCA devuelvas JSON crudo ni código sin formatear.
4. TONO: profesional, técnico, directo y siempre en español.
"""

MAPA_HERRAMIENTAS = {
    "actualizar_datos_proyecto": actualizar_datos_proyecto,
    "registrar_nuevo_proyecto": registrar_nuevo_proyecto,
    "buscar_proyectos_en_bd": buscar_proyectos_en_bd
}


# ==============================================================================
# CLASIFICACIÓN DE INTENCIÓN
# ==============================================================================
_PATRONES_ACCION = [
    r"\bregistr(a|ar|ame|emos)\b.*(proyecto|obra)",
    r"\bcre(a|ar|ame|emos)\b.*(proyecto|obra)",
    r"\bagreg(a|ar|ame|uemos)\b.*(proyecto|obra)",
    r"\bguard(a|ar|ame|emos)\b.*(proyecto|obra)",
    r"\bactualiz(a|ar|ame|emos)\b.*(proyecto|obra|#\s*\d+|estado|cliente|ubicaci)",
    r"\bmodific(a|ar|ame|emos)\b.*(proyecto|obra|#\s*\d+|estado|cliente|ubicaci)",
    r"\b(cambi|pon|marc)(a|ar|ame|e|emos)?\b.*(estado|ubicaci|maquinaria|cliente|#\s*\d+|proyecto)",
]

_RE_CONSULTA_TECNICA = re.compile(
    r"\b(como|procedimiento|procedimientos|pasos?|que es|que son|para que|por que|"
    r"cuanto tiempo|cuanto tarda|cuanta|norma|normas|api\s*686|dosific\w*|mezcl\w*|"
    r"torque|curado|tolerancia\w*|recomenda\w*|explica\w*|defin\w*|diferencia|"
    r"precaucion\w*|herramientas|requisitos|criterio\w*)\b"
)

_RE_ESTADO_DESTINO = re.compile(
    r"\b(?:a|como|por)\s+[\"'“”]?\s*"
    r"(en ejecucion|ejecucion|completad\w*|terminad\w*|finalizad\w*|planificad\w*|planead\w*)"
)


def es_intencion_crear_o_editar(texto: str) -> bool:
    t = _normalizar_texto(texto)
    return any(re.search(p, t) for p in _PATRONES_ACCION)


def es_consulta_tecnica(texto: str) -> bool:
    """True para preguntas de procedimiento o teoría ('¿cómo se aplica el grout?')."""
    return bool(_RE_CONSULTA_TECNICA.search(_normalizar_texto(texto)))


def es_consulta_proyectos_o_estado(texto: str) -> tuple[bool, str]:
    """
    Indica si la consulta es sobre el catálogo de proyectos y con qué filtro:
    'planificados', 'ejecucion', 'completados' o 'general'.
    """
    filtro = detectar_filtro_estado(texto)
    if filtro:
        return True, filtro
    if menciona_proyectos(texto) or extraer_id_proyecto(texto) is not None:
        return True, "general"
    return False, ""


def clasificar_consulta(texto: str) -> str:
    """
    Devuelve el modo de respuesta:
      'proyectos' -> solo base de datos de proyectos.
      'tecnico'   -> solo manuales técnicos (RAG).
      'mixto'     -> palabras sueltas ('grout Reficar'): se consultan ambas fuentes.
    """
    sobre_proyectos, _ = es_consulta_proyectos_o_estado(texto)
    tiene_comillas = bool(re.search(r'["“”].{3,}?["“”]', texto))
    if sobre_proyectos or tiene_comillas:
        return "proyectos"
    if es_consulta_tecnica(texto):
        return "tecnico"
    return "mixto"


# ==============================================================================
# CONTEXTO: BASE DE DATOS DE PROYECTOS
# ==============================================================================
def buscar_contexto_proyectos(consulta: str) -> tuple[list[dict], dict]:
    db = SessionLocal()
    try:
        info_bd = contar_proyectos_por_estado(db)
        resultados = []
        for p in buscar_proyectos_por_texto(db, consulta):
            doc_file = documento_de_proyecto(p)
            resultados.append({
                "id": p.id,
                "titulo": p.titulo,
                "cliente": p.cliente or "No especificado",
                "ubicacion": p.ubicacion or "No especificada",
                "categoria": p.categoria or "General",
                "estado": p.estado or "En ejecución",
                "maquinaria": p.maquinaria or "No especificada",
                "descripcion": p.descripcion or "",
                "documento_archivo": doc_file,
                "documento_url": url_documento(doc_file)
            })
        return resultados, info_bd
    except Exception as e:
        print(f"[!] Error consultando proyectos: {e}", flush=True)
        return [], {"total": 0, "estados": {}}
    finally:
        db.close()


def _resumen_estados(info_bd: dict) -> str:
    estados = info_bd.get("estados", {})
    return ", ".join(f"{k}: {v}" for k, v in sorted(estados.items(), key=lambda x: -x[1])) or "sin proyectos"


def _cantidad_en_estado(info_bd: dict, clave_norm: str) -> int:
    return sum(v for k, v in info_bd.get("estados", {}).items() if clave_norm in _normalizar_texto(k))


_CLAVES_FILTRO = {
    "ejecucion": ("ejecu", "En ejecución"),
    "completados": ("completa", "Completado"),
    "planificados": ("planifica", "Planificado"),
}


def _recortar(texto: str, limite: int) -> str:
    texto = " ".join((texto or "").split())
    return texto if len(texto) <= limite else texto[:limite].rsplit(" ", 1)[0] + "…"


def construir_prompt(consulta_usuario: str, fragmentos_doc: list[dict], proyectos_db: list[dict],
                     info_bd: dict, es_sobre_proyectos: bool = False) -> str:
    filtro_estado = detectar_filtro_estado(consulta_usuario)
    secciones = []

    # 1. Bloque de Base de Datos de Proyectos
    bloque = ["=== BASE DE DATOS OFICIAL DE PROYECTOS EQUIGRUP ==="]
    bloque.append(f"• Resumen General: {info_bd.get('total', 0)} proyectos registrados en total ({_resumen_estados(info_bd)}).")

    if filtro_estado in _CLAVES_FILTRO:
        clave, etiqueta = _CLAVES_FILTRO[filtro_estado]
        total_estado = _cantidad_en_estado(info_bd, clave)
        if total_estado == 0:
            bloque.append(f"• Estado '{etiqueta}': actualmente NO hay ningún proyecto registrado en este estado (0 proyectos).")
        elif len(proyectos_db) < total_estado:
            bloque.append(f"• Estado '{etiqueta}': {total_estado} proyectos en total. LISTA PARCIAL: a continuación se muestran {len(proyectos_db)} de {total_estado}.")
        else:
            bloque.append(f"• Estado '{etiqueta}': {total_estado} proyectos en total (lista completa a continuación).")

    if proyectos_db:
        detallado = len(proyectos_db) <= MAX_PROYECTOS_DETALLADOS
        bloque.append(f"• Proyectos coincidentes ({len(proyectos_db)} registros):")
        for p in proyectos_db:
            if p.get("documento_archivo"):
                doc_info = f"DOCUMENTO ASOCIADO: [📄 Abrir: {p['documento_archivo']}]({p['documento_url']})"
            else:
                doc_info = "DOCUMENTO ASOCIADO: Ninguno (sin archivo físico adjunto en el servidor)"
            if detallado:
                bloque.append(
                    f"• [PROYECTO #{p['id']}] {p['titulo']}\n"
                    f"  - Cliente: {p['cliente']}\n"
                    f"  - Ubicación: {p['ubicacion']}\n"
                    f"  - Categoría: {p['categoria']}\n"
                    f"  - Estado: {p['estado']}\n"
                    f"  - Maquinaria / Equipos: {p['maquinaria']}\n"
                    f"  - Descripción y Trabajos Realizados: {_recortar(p['descripcion'], 700)}\n"
                    f"  - {doc_info}"
                )
            else:
                # Formato compacto para listados largos (cabe en la ventana de contexto del modelo)
                bloque.append(
                    f"• [PROYECTO #{p['id']}] {p['titulo']} | Cliente: {p['cliente']} | "
                    f"Ubicación: {p['ubicacion']} | Estado: {p['estado']} | {doc_info}"
                )
    elif es_sobre_proyectos and not filtro_estado:
        bloque.append("• Búsqueda: no se encontraron proyectos que coincidan con los términos de la consulta.")

    if es_sobre_proyectos or proyectos_db:
        secciones.append("\n".join(bloque))

    # 2. Bloque de Manuales Técnicos RAG
    if fragmentos_doc:
        bloque_docs = ["=== MANUALES TÉCNICOS, PROCEDIMIENTOS DE INGENIERÍA Y NORMAS (RAG) ==="]
        for i, frag in enumerate(fragmentos_doc, start=1):
            bloque_docs.append(
                f"--- FUENTE [{i}]: {frag['documento']} (Página {frag['pagina']}) "
                f"[Enlace para usuario: {url_documento(frag['documento'])}] ---\n"
                f"{frag['texto']}"
            )
        secciones.append("\n".join(bloque_docs))

    contexto_str = "\n\n".join(secciones) if secciones else "No se encontraron documentos ni proyectos relacionados con la consulta."

    return f"""CONTEXTO TÉCNICO DE EQUIGRUP:
{contexto_str}

-------------------------
PREGUNTA O SOLICITUD DEL USUARIO:
{consulta_usuario}
"""


# ==============================================================================
# RESPUESTAS DETERMINISTAS (sin depender del modelo de lenguaje)
# ==============================================================================
def _ficha_proyecto_md(p: dict) -> str:
    if p.get("documento_archivo"):
        doc_txt = f"[📄 Abrir: {p['documento_archivo']}]({p['documento_url']})"
    else:
        doc_txt = "📄 Documento: Sin archivo físico adjunto en el servidor"
    return (
        f"• **Proyecto #{p['id']}: {p['titulo']}**\n"
        f"  - **Cliente:** {p.get('cliente') or 'No especificado'} | **Ubicación:** {p.get('ubicacion') or 'No especificada'}\n"
        f"  - **Estado:** {p.get('estado')} | **Categoría:** {p.get('categoria') or 'General'}\n"
        f"  - **Maquinaria:** {p.get('maquinaria') or 'No especificada'}\n"
        f"  - **Descripción:** {_recortar(p.get('descripcion') or 'Sin detalles adicionales.', 400)}\n"
        f"  - {doc_txt}\n"
    )


def _confirmacion_accion_md(resultado_tool: dict) -> str:
    p = resultado_tool.get("proyecto", {})
    return (
        f"✅ **{resultado_tool['mensaje']}**\n\n"
        f"📋 **Ficha Técnica del Proyecto #{p.get('id')}:**\n"
        f"* 🏢 **Cliente:** {p.get('cliente')}\n"
        f"* 📍 **Ubicación:** {p.get('ubicacion')}\n"
        f"* ⚙️ **Maquinaria:** {p.get('maquinaria')}\n"
        f"* 📁 **Categoría:** {p.get('categoria')}\n"
        f"* ⚡ **Estado:** {p.get('estado')}\n"
        f"* 📝 **Descripción:** {p.get('descripcion')}"
    )


def respuesta_sin_ia(consulta: str, proyectos_db: list[dict], fragmentos_doc: list[dict],
                     info_bd: dict, motivo: str) -> str:
    """
    Respuesta de respaldo construida solo con datos reales (BD + manuales) cuando
    Ollama no está disponible. Garantiza que el asistente siempre sea útil.
    """
    filtro = detectar_filtro_estado(consulta)
    partes = []

    if proyectos_db:
        partes.append("### 📋 Información Oficial de la Base de Datos de Equigrup\n")
        partes.append(f"Catálogo: **{info_bd.get('total', 0)} proyectos** ({_resumen_estados(info_bd)}).\n")
        if filtro in _CLAVES_FILTRO:
            clave, etiqueta = _CLAVES_FILTRO[filtro]
            total_estado = _cantidad_en_estado(info_bd, clave)
            nota = f" Se muestran {len(proyectos_db)}." if len(proyectos_db) < total_estado else ""
            partes.append(f"Proyectos en estado **'{etiqueta}'**: **{total_estado}**.{nota}\n")
        partes.extend(_ficha_proyecto_md(p) for p in proyectos_db)
    elif filtro in _CLAVES_FILTRO:
        _, etiqueta = _CLAVES_FILTRO[filtro]
        partes.append(
            f"Actualmente **NO hay ningún proyecto registrado en estado '{etiqueta}'** en la base de datos "
            f"oficial de Equigrup. Balance general: {info_bd.get('total', 0)} proyectos ({_resumen_estados(info_bd)})."
        )
    elif fragmentos_doc:
        partes.append("### 📚 Fragmentos de los Manuales Técnicos de Equigrup\n")
        vistos = set()
        for frag in fragmentos_doc:
            clave = (frag["documento"], frag["pagina"])
            if clave in vistos:
                continue
            vistos.add(clave)
            partes.append(
                f"**{frag['documento']} (pág. {frag['pagina']}):**\n"
                f"{_recortar(frag['texto'], 450)}\n"
                f"[📄 Ver Manual: {frag['documento']}]({url_documento(frag['documento'])})\n"
            )
    else:
        partes.append(
            f"No encontré proyectos ni manuales relacionados con tu consulta. El catálogo cuenta con "
            f"{info_bd.get('total', 0)} proyectos ({_resumen_estados(info_bd)}). Prueba con el nombre del cliente, "
            f"la ubicación, el equipo o el número del proyecto (por ejemplo: *proyecto #12*)."
        )

    partes.append(f"\n*(Nota: {motivo})*")
    return "\n".join(partes)


def _accion_directa_cambio_estado(mensaje: str) -> dict | None:
    """
    Atajo fiable para la orden más común: 'cambia el estado del proyecto #12 a Completado'.
    Se ejecuta sin pasar por el modelo, así funciona siempre (incluso sin Ollama).
    """
    t = _normalizar_texto(mensaje)
    if "estado" not in t:
        return None
    proyecto_id = extraer_id_proyecto(mensaje)
    destino = _RE_ESTADO_DESTINO.search(t)
    if proyecto_id is None or not destino:
        return None
    return actualizar_datos_proyecto(proyecto_id=proyecto_id, estado=normalizar_estado(destino.group(1)))


# ==============================================================================
# UTILIDADES PARA LA RESPUESTA DE OLLAMA
# ==============================================================================
def _campo(obj, nombre: str, default=None):
    """Lee un campo tanto de un dict como de un objeto de la librería ollama."""
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(nombre, default)
    valor = getattr(obj, nombre, None)
    return default if valor is None else valor


def _ejecutar_herramienta(nombre: str, argumentos) -> dict:
    """Ejecuta una herramienta pedida por el modelo, validando sus argumentos."""
    funcion = MAPA_HERRAMIENTAS.get(nombre)
    if funcion is None:
        return {"exito": False, "mensaje": f"Herramienta desconocida: {nombre}"}
    if isinstance(argumentos, str):
        try:
            argumentos = json.loads(argumentos)
        except ValueError:
            argumentos = {}
    if not isinstance(argumentos, dict):
        argumentos = {}
    permitidos = inspect.signature(funcion).parameters
    limpios = {k: v for k, v in argumentos.items() if k in permitidos and v not in (None, "", "null", "None")}
    try:
        print(f"[*] [Equi Tool] Ejecutando '{nombre}' con args: {limpios}", flush=True)
        return funcion(**limpios)
    except TypeError:
        return {"exito": False, "mensaje": "Faltan datos para completar la acción. Indica el proyecto y los datos a registrar o modificar."}
    except Exception as e:
        print(f"[!] Error en herramienta '{nombre}': {e}", flush=True)
        return {"exito": False, "mensaje": "No se pudo completar la acción en la base de datos."}


def _mensajes_historial(historial: list | None) -> list[dict]:
    """Convierte los últimos turnos del chat al formato de mensajes del modelo."""
    mensajes = []
    for turno in (historial or [])[-MAX_TURNOS_HISTORIAL:]:
        rol = _campo(turno, "rol", "") or _campo(turno, "role", "")
        texto = _campo(turno, "texto", "") or _campo(turno, "text", "")
        if rol in ("user", "assistant") and texto:
            mensajes.append({"role": rol, "content": _recortar(str(texto), 900)})
    return mensajes


def _resultado(respuesta: str, fuentes: list[str]) -> dict:
    unicas = list(dict.fromkeys(fuentes))  # sin duplicados, conservando el orden
    return {"asistente": NOMBRE_ASISTENTE, "respuesta": respuesta, "fuentes_consultadas": unicas}


# ==============================================================================
# PUNTO DE ENTRADA DEL ASISTENTE
# ==============================================================================
def procesar_mensaje_equi(mensaje_usuario: str, historial: list | None = None) -> dict:
    mensaje_usuario = (mensaje_usuario or "").strip()

    # --- 0. Contratos, herramientas e inventario: respuesta exacta desde PostgreSQL ---
    if not es_intencion_crear_o_editar(mensaje_usuario):
        try:
            gestion = responder_consulta_gestion(mensaje_usuario)
        except Exception as e:
            print(f"[Gestión] No se pudo consultar el módulo de gestión: {e}", flush=True)
            gestion = None
        if gestion:
            return _resultado(gestion["respuesta"], gestion["fuentes"])

    modo = clasificar_consulta(mensaje_usuario)
    filtro_estado = detectar_filtro_estado(mensaje_usuario)
    quiere_accion_bd = es_intencion_crear_o_editar(mensaje_usuario)

    # --- 1. Contexto real: proyectos y/o manuales ---
    proyectos_db, info_bd = ([], {"total": 0, "estados": {}})
    if modo in ("proyectos", "mixto") or quiere_accion_bd:
        proyectos_db, info_bd = buscar_contexto_proyectos(mensaje_usuario)
    else:
        _, info_bd = buscar_contexto_proyectos("")

    fragmentos_doc = []
    if modo == "tecnico" or (modo == "mixto" and not quiere_accion_bd):
        try:
            fragmentos_doc = buscar_contexto(mensaje_usuario, n_resultados=4)
        except Exception as e:
            print(f"[RAG] No se pudo consultar la base vectorial: {e}", flush=True)

    if modo == "mixto":
        proyectos_db = proyectos_db[:5]
    es_sobre_proyectos = modo == "proyectos" or (modo == "mixto" and bool(proyectos_db) and not fragmentos_doc)

    # --- 2. Fuentes consultadas (el frontend las muestra como tarjetas) ---
    fuentes = [f"Documento: {f['documento']} (pág. {f['pagina']})" for f in fragmentos_doc]
    for p in proyectos_db:
        fuentes.append(f"Base de Datos: Proyecto #{p['id']} - {p['titulo']}")
        if p.get("documento_archivo"):
            fuentes.append(f"Documento: {p['documento_archivo']} (Informe Proyecto #{p['id']})")
    if es_sobre_proyectos and not proyectos_db:
        fuentes.append("Base de Datos: Catálogo General de Proyectos Equigrup")

    # --- 3. Acción directa y fiable: cambio de estado por número de proyecto ---
    if quiere_accion_bd:
        directo = _accion_directa_cambio_estado(mensaje_usuario)
        if directo is not None:
            fuentes_accion = ["Acción Ejecutada: actualizar_datos_proyecto"]
            if directo.get("exito"):
                return _resultado(_confirmacion_accion_md(directo), fuentes_accion)
            return _resultado(f"⚠️ {directo.get('mensaje')}", fuentes_accion)

    # --- 4. Redacción con Ollama ---
    cliente = obtener_cliente_ollama()
    if cliente is None:
        return _resultado(
            respuesta_sin_ia(mensaje_usuario, proyectos_db, fragmentos_doc, info_bd,
                             "El motor de IA (Ollama) no está disponible; se muestran los datos reales registrados."),
            fuentes
        )

    prompt_usuario = construir_prompt(mensaje_usuario, fragmentos_doc, proyectos_db, info_bd,
                                      es_sobre_proyectos=es_sobre_proyectos)
    mensajes = [{"role": "system", "content": SYSTEM_PROMPT}]
    mensajes.extend(_mensajes_historial(historial))
    mensajes.append({"role": "user", "content": prompt_usuario})

    kwargs = {
        "model": MODELO_OLLAMA,
        "messages": mensajes,
        "options": {"temperature": 0.2, "num_ctx": OLLAMA_NUM_CTX}
    }
    if quiere_accion_bd:
        kwargs["tools"] = [actualizar_datos_proyecto, registrar_nuevo_proyecto, buscar_proyectos_en_bd]

    try:
        respuesta = cliente.chat(**kwargs)
        mensaje_respuesta = _campo(respuesta, "message", {})
        tool_calls = _campo(mensaje_respuesta, "tool_calls", []) or []

        if tool_calls and quiere_accion_bd:
            textos_accion = []
            for call in tool_calls:
                funcion = _campo(call, "function", {})
                nombre = _campo(funcion, "name", "")
                if nombre not in MAPA_HERRAMIENTAS:
                    continue
                resultado_tool = _ejecutar_herramienta(nombre, _campo(funcion, "arguments", {}))
                fuentes.append(f"Acción Ejecutada: {nombre}")

                if nombre == "buscar_proyectos_en_bd":
                    encontrados = resultado_tool.get("proyectos") or []
                    if encontrados:
                        textos_accion.append(
                            "### 📋 Proyectos encontrados\n\n" + "\n".join(
                                f"• **Proyecto #{p['id']}: {p['titulo']}** — {p.get('cliente') or 'Sin cliente'} | "
                                f"{p.get('ubicacion') or 'Sin ubicación'} | Estado: {p.get('estado')}"
                                for p in encontrados
                            )
                        )
                    else:
                        textos_accion.append(resultado_tool.get("mensaje", "No se encontraron proyectos."))
                elif resultado_tool.get("exito") and resultado_tool.get("proyecto"):
                    textos_accion.append(_confirmacion_accion_md(resultado_tool))
                else:
                    textos_accion.append(f"⚠️ {resultado_tool.get('mensaje', 'No se pudo completar la acción.')}")

            if textos_accion:
                return _resultado("\n\n".join(textos_accion), fuentes)

        texto_final = (_campo(mensaje_respuesta, "content", "") or "").strip()
        if not texto_final:
            texto_final = respuesta_sin_ia(mensaje_usuario, proyectos_db, fragmentos_doc, info_bd,
                                           "El modelo no generó texto; se muestran los datos reales registrados.")
        return _resultado(texto_final, fuentes)

    except Exception as e:
        print(f"[!] Nota procesar_mensaje_equi: {type(e).__name__}: {e}", flush=True)
        err_str = str(e).lower()
        codigo = getattr(e, "status_code", None)

        if codigo == 404 or "not found" in err_str:
            motivo = (f"El modelo `{MODELO_OLLAMA}` no está descargado en Ollama. Abre una terminal y ejecuta "
                      f"`ollama pull {MODELO_OLLAMA}` para activar las respuestas con IA.")
        elif "does not support tools" in err_str:
            motivo = (f"El modelo `{MODELO_OLLAMA}` no permite ejecutar acciones sobre la base de datos. "
                      f"Usa el formulario 'Agregar Proyecto' o el botón 'Editar' del catálogo.")
        elif "timed out" in err_str or "timeout" in type(e).__name__.lower():
            motivo = "El modelo de IA tardó demasiado en responder; se muestran los datos reales registrados."
        else:
            motivo = ("No fue posible conectar con Ollama; se muestran los datos reales registrados. "
                      "Para respuestas conversacionales inicia el servicio con `ollama serve`.")
        return _resultado(respuesta_sin_ia(mensaje_usuario, proyectos_db, fragmentos_doc, info_bd, motivo), fuentes)
