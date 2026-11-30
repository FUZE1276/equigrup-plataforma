"""
Operaciones de Base de Datos (CRUD) de Equigrup:
proyectos, multimedia, blog/banner, usuarios y recuperación de contraseña.
"""
import os
import re
import secrets
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth import security
from app.database.models import Proyecto, Multimedia, PublicacionBlog, Usuario, CodigoRecuperacion

# Campos que se pueden modificar desde la API o el asistente (nunca id ni fechas)
CAMPOS_EDITABLES_PROYECTO = {
    "titulo", "cliente", "ubicacion", "categoria", "estado",
    "maquinaria", "descripcion", "imagen_url", "contrato_id",
}
CAMPOS_EDITABLES_PUBLICACION = {
    "titulo", "resumen", "contenido", "categoria", "autor",
    "es_banner", "publicado", "proyecto_id", "multimedia_url", "tipo_multimedia",
}

ESTADOS_VALIDOS = ["En ejecución", "Completado", "Planificado"]


# ==============================================================================
# UTILIDADES DE TEXTO
# ==============================================================================
def _normalizar_texto(texto: str) -> str:
    """Minúsculas y sin acentos, para comparar textos en español."""
    if not texto:
        return ""
    texto = unicodedata.normalize('NFD', str(texto))
    texto = ''.join(c for c in texto if unicodedata.category(c) != 'Mn')
    return texto.lower()


def normalizar_estado(estado: str | None) -> str | None:
    """Convierte variantes ('completado', 'EN EJECUCION', 'terminado') al estado oficial."""
    if estado is None:
        return None
    e = _normalizar_texto(estado).strip()
    if not e:
        return None
    if any(k in e for k in ("complet", "termin", "finaliz", "conclu", "cerrad", "entregad")):
        return "Completado"
    if any(k in e for k in ("planific", "planead", "pendiente", "por iniciar", "futur")):
        return "Planificado"
    if any(k in e for k in ("ejecu", "curso", "progreso", "proceso", "activo", "desarrollo")):
        return "En ejecución"
    return estado.strip()


_STOPWORDS = {
    'el', 'la', 'los', 'las', 'un', 'una', 'unos', 'unas', 'de', 'del', 'a', 'al', 'en',
    'por', 'para', 'con', 'sin', 'sobre', 'entre', 'hacia', 'hasta', 'y', 'e', 'ni', 'o',
    'u', 'pero', 'mas', 'que', 'como', 'cuando', 'donde', 'quien', 'cual', 'cuales',
    'cuyo', 'cuya', 'cuyos', 'cuyas', 'cuantos', 'cuantas', 'total', 'son', 'esta', 'estan',
    'informacion', 'tecnica', 'trabajo', 'trabajos', 'tenemos', 'registrado', 'registrados',
    'registrada', 'registradas', 'proyecto', 'proyectos', 'obra', 'obras', 'historial',
    'dime', 'cuentame', 'muestrame', 'ver', 'consultar', 'buscar', 'hay', 'existe', 'tienen',
    'saber', 'detalles', 'detalle', 'ficha', 'acerca', 'equigrup', 'hemos', 'hecho',
    'realizado', 'realizados', 'quiero', 'favor', 'tiene',
}

_RE_MENCION_PROYECTOS = re.compile(
    r"\b(proyectos?|obras?|catalogo|portafolio|historial)\b"
    r"|\btrabajos\s+(tenemos|hemos|hay|realizad|registrad|ejecutad|hicimos|hizo)"
)
_RE_ID_PROYECTO = re.compile(r'(?:#\s*|\bproyecto\s+(?:numero\s+|n[o°.]*\s*)?|\bid\s+)(\d+)')


def menciona_proyectos(texto: str) -> bool:
    """True si el texto habla del catálogo de proyectos/obras (y no de un tema teórico)."""
    return bool(_RE_MENCION_PROYECTOS.search(_normalizar_texto(texto)))


def extraer_id_proyecto(texto: str) -> int | None:
    """Detecta referencias directas: '#12', 'proyecto 12', 'id 12'."""
    m = _RE_ID_PROYECTO.search(_normalizar_texto(texto))
    return int(m.group(1)) if m else None


def detectar_filtro_estado(texto: str) -> str:
    """
    Detecta si la consulta filtra proyectos por estado.
    Retorna 'ejecucion', 'completados', 'planificados' o '' (sin filtro).

    Palabras ambiguas como 'proceso', 'desarrollo' o 'activo' solo cuentan cuando
    la consulta habla de proyectos, para no confundir preguntas técnicas
    ('¿cuál es el proceso de curado del grout?') con consultas del catálogo.
    """
    t = _normalizar_texto(texto)
    habla_de_proyectos = bool(_RE_MENCION_PROYECTOS.search(t))

    def _coincide(fuertes: list[str], debiles: list[str]) -> bool:
        if any(k in t for k in fuertes):
            return True
        return habla_de_proyectos and any(k in t for k in debiles)

    encontrados = []
    if _coincide(["en ejecucion", "ejecutando", "en curso", "en progreso"],
                 ["activo", "en proceso", "en desarrollo", "vigente", "actualmente"]):
        encontrados.append("ejecucion")
    if _coincide(["completados", "finalizados", "terminados", "concluidos"],
                 ["completad", "finalizad", "terminad", "concluid", "cerrad", "entregad"]):
        encontrados.append("completados")
    if _coincide(["planificad"],
                 ["planead", "proyectad", "futur", "por iniciar", "pendiente"]):
        encontrados.append("planificados")

    return encontrados[0] if len(encontrados) == 1 else ""


def _estado_es(p: Proyecto, clave: str) -> bool:
    return bool(p.estado) and clave in _normalizar_texto(p.estado)


# ==============================================================================
# PROYECTOS
# ==============================================================================
def crear_proyecto(db: Session, datos: dict) -> Proyecto:
    proyecto = Proyecto(
        titulo=(datos.get("titulo") or "").strip(),
        cliente=datos.get("cliente"),
        ubicacion=datos.get("ubicacion"),
        categoria=datos.get("categoria") or "General",
        estado=normalizar_estado(datos.get("estado")) or "En ejecución",
        maquinaria=datos.get("maquinaria"),
        descripcion=datos.get("descripcion"),
        imagen_url=datos.get("imagen_url"),
        creado_por=datos.get("creado_por") or "Freddy",
        contrato_id=datos.get("contrato_id") or None,
    )
    db.add(proyecto)
    db.commit()
    db.refresh(proyecto)
    return proyecto


def obtener_proyectos(db: Session, skip: int = 0, limit: int = 500):
    return (
        db.query(Proyecto)
        .order_by(Proyecto.creado_en.desc(), Proyecto.id.desc())
        .offset(skip).limit(limit).all()
    )


def obtener_proyecto_por_id(db: Session, proyecto_id: int):
    return db.query(Proyecto).filter(Proyecto.id == proyecto_id).first()


def contar_proyectos_por_estado(db: Session) -> dict:
    """Resumen real del catálogo: {'total': n, 'estados': {'Completado': x, ...}}."""
    filas = db.query(Proyecto.estado, func.count(Proyecto.id)).group_by(Proyecto.estado).all()
    estados: dict[str, int] = {}
    for estado, cantidad in filas:
        clave = estado or "En ejecución"
        estados[clave] = estados.get(clave, 0) + cantidad
    return {"total": sum(estados.values()), "estados": estados}


def buscar_proyectos_por_texto(db: Session, query: str, limit: int = 10):
    """
    Búsqueda inteligente multi-estrategia en la base de datos de proyectos.
    Soporta:
    1. Búsqueda directa por ID (#1, proyecto 1, id 1).
    2. Filtrado por Estado ('en ejecución', 'completados', 'planificados').
    3. Filtrado por Cliente / Categoría / Maquinaria / Ubicación.
    4. Extracción de frases entre comillas ("Montaje de Compresores en Planta Reficar").
    5. Normalización sin acentos y ponderación integral por relevancia.
    """
    if not query or not query.strip():
        return []

    query_norm = _normalizar_texto(query)

    # 1. Detección de ID explícito
    p_id = extraer_id_proyecto(query)
    if p_id is not None:
        p = obtener_proyecto_por_id(db, p_id)
        if p:
            return [p]

    todos = db.query(Proyecto).order_by(Proyecto.id.desc()).all()
    if not todos:
        return []

    # 2. Detección explícita de Estado (Ejecución / Completado / Planificado)
    filtro = detectar_filtro_estado(query)
    if filtro == "ejecucion":
        return [p for p in todos if _estado_es(p, "ejecu")]
    if filtro == "completados":
        return [p for p in todos if _estado_es(p, "completa")][:max(limit, 25)]
    if filtro == "planificados":
        return [p for p in todos if _estado_es(p, "planifica")]

    en_ejec = [p for p in todos if _estado_es(p, "ejecu")]
    otros = [p for p in todos if not _estado_es(p, "ejecu")]

    # 3. Consulta general de estado de proyectos ("estado de los proyectos", "resumen de obras")
    if any(k in query_norm for k in ["estado de", "estados de", "en que estado", "resumen de proyectos", "resumen de obras"]) \
            and menciona_proyectos(query):
        return (en_ejec + otros)[:max(limit, 25)]

    # 4. Extracción de texto entre comillas si existe
    comillas = re.findall(r'["“”\'](.*?)["“”\']', query)
    frases_clave = [c.strip() for c in comillas if len(c.strip()) > 2]

    # 5. Normalizar y extraer palabras clave
    query_clean = re.sub(r'[^a-z0-9\s]', ' ', query_norm)
    palabras = [p for p in query_clean.split() if len(p) > 2 and p not in _STOPWORDS]

    if not palabras and not frases_clave:
        if any(w in query_norm for w in ["todos", "todas", "lista", "listado", "catalogo", "cuales son", "que proyectos", "que obras"]):
            return (en_ejec + otros)[:limit]
        return []

    puntuaciones = []

    for p in todos:
        score = 0
        t_norm = _normalizar_texto(p.titulo or "")
        c_norm = _normalizar_texto(p.cliente or "")
        u_norm = _normalizar_texto(p.ubicacion or "")
        m_norm = _normalizar_texto(p.maquinaria or "")
        d_norm = _normalizar_texto(p.descripcion or "")
        cat_norm = _normalizar_texto(p.categoria or "")
        e_norm = _normalizar_texto(p.estado or "")

        # A. Ponderación por coincidencia de frases entre comillas
        for f in frases_clave:
            f_norm = _normalizar_texto(f)
            if f_norm == t_norm:
                score += 200
            elif f_norm in t_norm:
                score += 150
            elif f_norm in c_norm or f_norm in d_norm or f_norm in m_norm:
                score += 80

        # B. Ponderación por palabras clave individuales
        palabras_encontradas = 0
        for palabra in palabras:
            hit = False
            if palabra in t_norm:
                score += 45
                hit = True
            if palabra in c_norm:
                score += 40
                hit = True
            if palabra in e_norm:
                score += 50
                hit = True
            if palabra in m_norm:
                score += 30
                hit = True
            if palabra in u_norm:
                score += 25
                hit = True
            if palabra in cat_norm:
                score += 20
                hit = True
            if palabra in d_norm:
                score += 15
                hit = True
            if hit:
                palabras_encontradas += 1

        # C. Bonus por ratio de coincidencia de palabras
        if palabras:
            ratio = palabras_encontradas / len(palabras)
            if ratio >= 0.75:
                score += 50
            elif ratio >= 0.5:
                score += 25

        if score >= 20:
            puntuaciones.append((score, p))

    puntuaciones.sort(key=lambda x: x[0], reverse=True)
    if not puntuaciones:
        return []

    top_score = puntuaciones[0][0]
    umbral = max(20, top_score * 0.35)
    filtrados = [item[1] for item in puntuaciones if item[0] >= umbral]
    return filtrados[:limit]


def eliminar_archivo_fisico_si_huerfano(db: Session, url: str | None):
    """Elimina el archivo del disco si ningún otro proyecto, publicación o evidencia lo utiliza."""
    if not url or not isinstance(url, str) or not url.startswith("/uploads/"):
        return
    nombre = url.replace("/uploads/", "").strip()
    if not nombre:
        return
    # Proteger plantillas iniciales o assets institucionales base
    plantillas_base = {
        "fondo-baseplate-grouting.png", "fondo-planta-compresor.jpg", "fondo-sistema-monolitico-efrc.png",
        "fondo-transporte-reactor.png", "anchor-bolt-sierracol.jpg", "grout-inemec-pc.jpg",
        "grout-monolitismo-galan.jpg", "grout-sebastopol-u7410.jpg", "hero-industrial-grout.jpg",
        "logo-equigrup.png", "macizado-skids-p105ab.jpg", "motor-waukesha-magnex.jpg",
        "nivelacion-casabe-sn2627.jpg", "nivelacion-casabe-sn2629.jpg"
    }
    if nombre in plantillas_base or nombre.startswith("fondo-sistema-monolitico-"):
        return

    en_proys = db.query(Proyecto).filter(Proyecto.imagen_url == url).count()
    en_pubs = db.query(PublicacionBlog).filter(PublicacionBlog.multimedia_url == url).count()
    en_mult = db.query(Multimedia).filter(Multimedia.archivo_url == url).count()
    if en_proys == 0 and en_pubs == 0 and en_mult == 0:
        ruta = Path(__file__).resolve().parent.parent.parent / "data" / "uploads" / nombre
        if ruta.is_file():
            try:
                ruta.unlink(missing_ok=True)
            except Exception:
                pass


def actualizar_proyecto(db: Session, proyecto_id: int, datos: dict):
    proyecto = obtener_proyecto_por_id(db, proyecto_id)
    if not proyecto:
        return None
    # Soporte para quitar imagen principal explícitamente
    if datos.get("eliminar_imagen"):
        url_ant = proyecto.imagen_url
        proyecto.imagen_url = None
        if url_ant:
            eliminar_archivo_fisico_si_huerfano(db, url_ant)

    for clave, valor in datos.items():
        if clave not in CAMPOS_EDITABLES_PROYECTO or valor is None:
            continue
        if clave == "estado":
            valor = normalizar_estado(valor) or proyecto.estado
        if clave == "titulo" and not str(valor).strip():
            continue  # el título es obligatorio: no se permite dejarlo vacío
        if clave == "contrato_id":
            valor = int(valor) or None  # 0 desvincula el proyecto de su contrato
        setattr(proyecto, clave, valor)
    db.commit()
    db.refresh(proyecto)
    return proyecto


def eliminar_proyecto(db: Session, proyecto_id: int) -> bool:
    proyecto = obtener_proyecto_por_id(db, proyecto_id)
    if not proyecto:
        return False

    # 1. Eliminar publicaciones del blog vinculadas para que se caigan de la página web
    pubs_asociadas = db.query(PublicacionBlog).filter(PublicacionBlog.proyecto_id == proyecto_id).all()
    urls_a_revisar = []
    for pub in pubs_asociadas:
        if pub.multimedia_url:
            urls_a_revisar.append(pub.multimedia_url)
        db.delete(pub)

    # 2. Guardar urls de multimedia del proyecto
    for m in proyecto.multimedia:
        if m.archivo_url:
            urls_a_revisar.append(m.archivo_url)

    if proyecto.imagen_url:
        urls_a_revisar.append(proyecto.imagen_url)

    # 3. Las herramientas que seguían prestadas a este proyecto vuelven a quedar disponibles
    for asignacion in list(proyecto.asignaciones or []):
        if asignacion.fecha_retorno is None and asignacion.herramienta is not None:
            asignacion.herramienta.estado = "Disponible"

    # 4. Eliminar proyecto (multimedia y asignaciones se eliminan en cascada;
    #    los movimientos de inventario se conservan sin proyecto asociado)
    db.delete(proyecto)
    db.commit()

    # 5. Limpiar archivos huérfanos del disco
    for u in urls_a_revisar:
        eliminar_archivo_fisico_si_huerfano(db, u)

    return True


# ==============================================================================
# MULTIMEDIA
# ==============================================================================
def agregar_multimedia(db: Session, datos: dict) -> Multimedia:
    media = Multimedia(
        proyecto_id=datos.get("proyecto_id"),
        titulo=datos.get("titulo"),
        tipo=datos.get("tipo", "imagen"),
        archivo_url=datos.get("archivo_url"),
        seccion=datos.get("seccion") or "galeria"
    )
    db.add(media)
    db.commit()
    db.refresh(media)
    return media


def obtener_multimedia_por_proyecto(db: Session, proyecto_id: int):
    return db.query(Multimedia).filter(Multimedia.proyecto_id == proyecto_id).all()


def obtener_toda_multimedia(db: Session, limit: int = 300):
    return db.query(Multimedia).order_by(Multimedia.id.desc()).limit(limit).all()


def eliminar_multimedia(db: Session, media_id: int) -> bool:
    media = db.query(Multimedia).filter(Multimedia.id == media_id).first()
    if not media:
        return False
    url_m = media.archivo_url
    # Si esta imagen era la foto de portada del proyecto, limpiarla
    if media.proyecto and media.proyecto.imagen_url == media.archivo_url:
        media.proyecto.imagen_url = None

    db.delete(media)
    db.commit()

    if url_m:
        eliminar_archivo_fisico_si_huerfano(db, url_m)
    return True


# ==============================================================================
# BLOG Y BANNER WEB
# ==============================================================================
def crear_publicacion(db: Session, datos: dict) -> PublicacionBlog:
    pub = PublicacionBlog(
        proyecto_id=datos.get("proyecto_id"),
        titulo=(datos.get("titulo") or "").strip(),
        resumen=datos.get("resumen"),
        contenido=datos.get("contenido"),
        multimedia_url=datos.get("multimedia_url"),
        tipo_multimedia=datos.get("tipo_multimedia", "imagen"),
        es_banner=1 if datos.get("es_banner", True) else 0,
        categoria=datos.get("categoria") or "Noticias y Obras",
        publicado=1 if datos.get("publicado", True) else 0,
        autor=datos.get("autor") or "Equigrup"
    )
    db.add(pub)
    db.commit()
    db.refresh(pub)
    return pub


def obtener_publicaciones(db: Session, solo_banner: bool = False, limit: int = 100):
    query = db.query(PublicacionBlog)
    if solo_banner:
        query = query.filter(PublicacionBlog.es_banner == 1)
    return query.order_by(PublicacionBlog.creado_en.desc(), PublicacionBlog.id.desc()).limit(limit).all()


def obtener_publicacion_por_id(db: Session, pub_id: int) -> PublicacionBlog | None:
    return db.query(PublicacionBlog).filter(PublicacionBlog.id == pub_id).first()


def actualizar_publicacion(db: Session, pub_id: int, datos: dict) -> PublicacionBlog | None:
    pub = obtener_publicacion_por_id(db, pub_id)
    if not pub:
        return None
    # Soporte para eliminar multimedia explícitamente
    if datos.get("eliminar_multimedia"):
        url_ant = pub.multimedia_url
        pub.multimedia_url = None
        pub.tipo_multimedia = None
        if url_ant:
            eliminar_archivo_fisico_si_huerfano(db, url_ant)

    for clave, valor in datos.items():
        if clave not in CAMPOS_EDITABLES_PUBLICACION or valor is None:
            continue
        if clave in ("es_banner", "publicado"):
            valor = 1 if valor else 0
        if clave in ("titulo", "contenido") and not str(valor).strip():
            continue  # campos obligatorios: no se permite dejarlos vacíos
        setattr(pub, clave, valor)
    db.commit()
    db.refresh(pub)
    return pub


def eliminar_publicacion(db: Session, pub_id: int) -> bool:
    pub = obtener_publicacion_por_id(db, pub_id)
    if not pub:
        return False
    url_pub = pub.multimedia_url
    db.delete(pub)
    db.commit()
    if url_pub:
        eliminar_archivo_fisico_si_huerfano(db, url_pub)
    return True


def alternar_banner_publicacion(db: Session, pub_id: int) -> PublicacionBlog | None:
    pub = obtener_publicacion_por_id(db, pub_id)
    if not pub:
        return None
    pub.es_banner = 0 if pub.es_banner == 1 else 1
    db.commit()
    db.refresh(pub)
    return pub


# ==============================================================================
# SEGURIDAD, AUTENTICACIÓN Y RECUPERACIÓN DE CONTRASEÑA
# ==============================================================================
def hash_password(password: str) -> str:
    """Hash PBKDF2-SHA256 con sal aleatoria (ver app/auth/security.py)."""
    return security.hash_password(password)


def verificar_password(password: str, password_hash: str) -> bool:
    """Verifica si la contraseña ingresada coincide con el hash guardado."""
    return security.verificar_password(password, password_hash)


def crear_usuario_inicial_si_no_existe(db: Session) -> Usuario:
    """
    Garantiza que exista un usuario administrador.
    Solo se crea cuando la tabla de usuarios está vacía. Las credenciales iniciales
    se pueden definir en .env (ADMIN_USER, ADMIN_PASSWORD, ADMIN_EMAIL).
    """
    usuario = db.query(Usuario).order_by(Usuario.id.asc()).first()
    if usuario:
        return usuario

    username = os.getenv("ADMIN_USER", "administrador").strip().lower() or "administrador"
    password = os.getenv("ADMIN_PASSWORD", "").strip()
    generada = not password
    if generada:
        # Sin contraseña en el .env no se usa una clave fija: se genera una aleatoria y se muestra una vez
        password = secrets.token_urlsafe(9)
    usuario = Usuario(
        username=username,
        email=os.getenv("ADMIN_EMAIL", "admin@equigrup.local").strip().lower(),
        password_hash=hash_password(password),
        nombre_completo="Freddy - Equigrup",
        rol="admin",
        activo=1
    )
    db.add(usuario)
    db.commit()
    db.refresh(usuario)
    print(f"[SEGURIDAD] Usuario administrador inicial '{username}' creado. "
          f"Cambia la contraseña desde 'Olvidaste tu contraseña' después del primer ingreso.")
    if generada:
        print(f"[SEGURIDAD] Contraseña temporal generada (defina ADMIN_PASSWORD en .env para elegirla): {password}")
    return usuario


def obtener_usuario_por_identificador(db: Session, identificador: str) -> Usuario | None:
    """Busca un usuario por nombre de usuario o correo (sin distinguir mayúsculas)."""
    if not identificador:
        return None
    ident = identificador.strip().lower()
    if not ident:
        return None
    return db.query(Usuario).filter(
        (func.lower(Usuario.username) == ident) | (func.lower(Usuario.email) == ident)
    ).first()


def obtener_usuario_por_id(db: Session, usuario_id: int) -> Usuario | None:
    return db.query(Usuario).filter(Usuario.id == usuario_id).first()


def verificar_login(db: Session, identificador: str, password: str) -> Usuario | None:
    """
    Verifica las credenciales de inicio de sesión por nombre de usuario o correo.
    Si el usuario aún tiene un hash en el formato antiguo, se actualiza al nuevo.
    """
    if not identificador or not password:
        return None
    usuario = obtener_usuario_por_identificador(db, identificador)
    if not usuario or not usuario.activo:
        return None
    if not verificar_password(password, usuario.password_hash):
        return None

    if security.es_hash_legado(usuario.password_hash):
        usuario.password_hash = hash_password(password)
        db.commit()
        db.refresh(usuario)
    return usuario


def generar_codigo_recuperacion(db: Session, email_o_user: str) -> tuple[str, str] | None:
    """
    Genera un código OTP de 6 dígitos para un usuario REGISTRADO y activo.
    Retorna (email_destino, codigo_6_digitos) o None si la cuenta no existe.
    El código siempre se envía al correo registrado, nunca a uno escrito por quien lo pide.
    """
    usuario = obtener_usuario_por_identificador(db, email_o_user)
    if not usuario or not usuario.activo:
        return None

    email_destino = usuario.email
    codigo = f"{secrets.randbelow(900000) + 100000}"
    expiracion = datetime.utcnow() + timedelta(minutes=15)

    # Inactivar códigos anteriores no usados para este correo
    db.query(CodigoRecuperacion).filter(
        func.lower(CodigoRecuperacion.email) == email_destino.lower(),
        CodigoRecuperacion.usado == 0
    ).update({"usado": 1}, synchronize_session=False)

    db.add(CodigoRecuperacion(email=email_destino, codigo=codigo, expira_en=expiracion, usado=0))
    db.commit()

    return email_destino, codigo


def _buscar_codigo_vigente(db: Session, email: str, codigo: str) -> CodigoRecuperacion | None:
    if not email or not codigo:
        return None
    return db.query(CodigoRecuperacion).filter(
        func.lower(CodigoRecuperacion.email) == email.strip().lower(),
        CodigoRecuperacion.codigo == codigo.strip(),
        CodigoRecuperacion.usado == 0,
        CodigoRecuperacion.expira_en > datetime.utcnow()
    ).first()


def validar_codigo_recuperacion(db: Session, email: str, codigo: str) -> bool:
    """Valida si el código de 6 dígitos está activo y no ha expirado."""
    return _buscar_codigo_vigente(db, email, codigo) is not None


def cambiar_password_con_codigo(db: Session, email: str, codigo: str, nueva_password: str) -> bool:
    """
    Valida el código OTP, lo marca como usado y actualiza la contraseña.
    'email' puede ser el correo o el nombre de usuario; la contraseña que cambia es
    siempre la de la cuenta dueña del código.
    """
    usuario = obtener_usuario_por_identificador(db, email)
    if not usuario or not usuario.activo:
        return False

    registro = _buscar_codigo_vigente(db, usuario.email, codigo)
    if not registro:
        return False

    registro.usado = 1
    usuario.password_hash = hash_password(nueva_password)
    db.commit()
    print(f"[SEGURIDAD] Contraseña actualizada para el usuario '{usuario.username}'.")
    return True
