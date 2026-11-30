"""
EQUIGRUP - API del Asistente Inteligente, Catálogo de Proyectos, Blog y Portal Web.

Rutas públicas (sitio institucional):  GET /, /api/blog, /api/proyectos, /uploads
Rutas protegidas (requieren sesión):   chat, crear/editar/eliminar, subir archivos, documentos
"""
import os
os.environ["DISABLE_SQLALCHEMY_CEXT"] = "1"

import html
import mimetypes
import re
import time
import unicodedata
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

from fastapi import FastAPI, HTTPException, Depends, UploadFile, File, Form, Request
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.agent.agent import procesar_mensaje_equi, estado_ollama
from app.auth import security
from app.auth.email_service import enviar_codigo_verificacion_email
from app.database.db import get_db, init_db, SessionLocal, descripcion_conexion
from app.api.gestion import crear_router as crear_router_gestion
from app.database import crud
from app.rag import documentos as docs

FRONTEND_DIR = BASE_DIR / "frontend"
DOCUMENTS_DIR = docs.DOCUMENTS_DIR
UPLOADS_DIR = docs.UPLOADS_DIR
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
DOCUMENTS_DIR.mkdir(parents=True, exist_ok=True)

MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "300"))
EXT_IMAGEN = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"}
EXT_VIDEO = {".mp4", ".webm", ".mov", ".avi", ".mkv"}
EXT_DOCUMENTO = {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".csv", ".dwg", ".dxf"}
EXT_PERMITIDAS = EXT_IMAGEN | EXT_VIDEO | EXT_DOCUMENTO

# Inicializar Base de Datos y Usuario de Seguridad
init_db()
try:
    _db_init = SessionLocal()
    crud.crear_usuario_inicial_si_no_existe(_db_init)
    _db_init.close()
except Exception as _e:
    print(f"Nota init: {_e}")

app = FastAPI(
    title="Asistente Equi - Equigrup API",
    description="API para el Asistente Inteligente de Gestión Técnica, Proyectos y Documentación de Equigrup",
    version="2.0.0"
)


# ==============================================================================
# MIDDLEWARE Y MANEJO DE ERRORES
# ==============================================================================
@app.middleware("http")
async def cabeceras_seguridad_y_cache(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    ruta = request.url.path
    # El navegador siempre revalida JS/CSS/HTML: los cambios se ven sin limpiar la caché
    if ruta.startswith("/static/") and ruta.rsplit(".", 1)[-1].lower() in ("js", "css", "html"):
        response.headers["Cache-Control"] = "no-cache"
    return response


@app.exception_handler(RequestValidationError)
async def error_de_validacion(request: Request, exc: RequestValidationError):
    """Convierte los errores de validación en un mensaje legible para la interfaz."""
    mensajes = []
    for err in exc.errors():
        campo = ".".join(str(x) for x in err.get("loc", []) if x not in ("body", "query", "path"))
        texto = str(err.get("msg", "valor inválido")).replace("Value error, ", "")
        mensajes.append(f"{campo}: {texto}" if campo else texto)
    return JSONResponse(status_code=422, content={"detail": "Datos inválidos. " + " | ".join(mensajes)})


# ==============================================================================
# AUTENTICACIÓN (dependencias)
# ==============================================================================
def _token_de_request(request: Request) -> Optional[str]:
    cabecera = request.headers.get("Authorization", "")
    if cabecera.lower().startswith("bearer "):
        return cabecera[7:].strip()
    return request.cookies.get(security.SESSION_COOKIE)


def usuario_opcional(request: Request, db: Session = Depends(get_db)):
    """Devuelve el usuario de la sesión, o None si no hay sesión válida."""
    datos = security.validar_token_sesion(_token_de_request(request))
    if not datos:
        return None
    usuario = crud.obtener_usuario_por_id(db, int(datos.get("uid", 0)))
    return usuario if usuario and usuario.activo else None


def usuario_actual(usuario=Depends(usuario_opcional)):
    """Exige una sesión válida. Protege todas las operaciones administrativas."""
    if not usuario:
        raise HTTPException(status_code=401, detail="Tu sesión no es válida o ha expirado. Inicia sesión nuevamente.")
    return usuario


# Módulos de gestión empresarial (contratos, herramientas e inventario)
app.include_router(crear_router_gestion(usuario_actual, get_db))


def _validar_contrato(db: Session, contrato_id) -> None:
    if contrato_id:
        from app.database.models import Contrato
        if not db.get(Contrato, int(contrato_id)):
            raise HTTPException(status_code=400, detail=f"No existe el contrato #{contrato_id}.")


def _ip_cliente(request: Request) -> str:
    return request.client.host if request.client else "desconocida"


def _es_local(request: Request) -> bool:
    return _ip_cliente(request) in ("127.0.0.1", "::1", "localhost")


# ==============================================================================
# MODELOS PYDANTIC
# ==============================================================================
class LoginRequest(BaseModel):
    username: str = Field(..., max_length=150)
    password: str = Field(..., max_length=200)
    recordar: bool = True


class SolicitarCodigoRequest(BaseModel):
    email_o_username: str = Field(..., max_length=150)


class CambiarPasswordRequest(BaseModel):
    email: str = Field(..., max_length=150)  # correo o nombre de usuario
    codigo: str = Field(..., max_length=10)
    nueva_password: str = Field(..., max_length=200)


class TurnoChat(BaseModel):
    rol: str
    texto: str = Field("", max_length=8000)


class ChatRequest(BaseModel):
    mensaje: str = Field(..., max_length=4000)
    historial: list[TurnoChat] = Field(default_factory=list)


class ChatResponse(BaseModel):
    asistente: str
    respuesta: str
    fuentes_consultadas: list[str]


def _limpiar(valor):
    return valor.strip() if isinstance(valor, str) else valor


class ProyectoCreate(BaseModel):
    titulo: str = Field(..., max_length=200)
    cliente: Optional[str] = Field(None, max_length=150)
    ubicacion: Optional[str] = Field(None, max_length=150)
    categoria: Optional[str] = Field("Instalación", max_length=100)
    estado: Optional[str] = Field("En ejecución", max_length=50)
    maquinaria: Optional[str] = Field(None, max_length=200)
    descripcion: Optional[str] = None
    imagen_url: Optional[str] = Field(None, max_length=500)
    creado_por: Optional[str] = Field("Freddy", max_length=100)
    contrato_id: Optional[int] = Field(None, ge=0)

    _trim = field_validator("*", mode="before")(_limpiar)

    @field_validator("titulo")
    @classmethod
    def titulo_obligatorio(cls, v):
        if not v or len(v) < 3:
            raise ValueError("el título del proyecto es obligatorio (mínimo 3 caracteres)")
        return v


class ProyectoUpdate(BaseModel):
    titulo: Optional[str] = Field(None, max_length=200)
    cliente: Optional[str] = Field(None, max_length=150)
    ubicacion: Optional[str] = Field(None, max_length=150)
    categoria: Optional[str] = Field(None, max_length=100)
    estado: Optional[str] = Field(None, max_length=50)
    maquinaria: Optional[str] = Field(None, max_length=200)
    descripcion: Optional[str] = None
    imagen_url: Optional[str] = Field(None, max_length=500)
    eliminar_imagen: Optional[bool] = None
    contrato_id: Optional[int] = Field(None, ge=0)

    _trim = field_validator("*", mode="before")(_limpiar)


class PublicacionUpdate(BaseModel):
    titulo: Optional[str] = Field(None, max_length=250)
    resumen: Optional[str] = Field(None, max_length=500)
    contenido: Optional[str] = None
    categoria: Optional[str] = Field(None, max_length=100)
    autor: Optional[str] = Field(None, max_length=100)
    es_banner: Optional[bool] = None
    publicado: Optional[bool] = None
    multimedia_url: Optional[str] = None
    tipo_multimedia: Optional[str] = None
    eliminar_multimedia: Optional[bool] = None

    _trim = field_validator("*", mode="before")(_limpiar)


# ==============================================================================
# UTILIDADES DE ARCHIVOS
# ==============================================================================
def _nombre_seguro(nombre_original: str, prefijo: str = "") -> str:
    """
    Genera un nombre de archivo seguro y legible: sin rutas, sin caracteres
    peligrosos y sin sobrescribir archivos existentes.
    """
    nombre = Path((nombre_original or "archivo").replace("\\", "/")).name
    nombre = unicodedata.normalize("NFC", nombre).replace(" ", "_")
    nombre = re.sub(r"[^\w.\-()]", "_", nombre, flags=re.UNICODE).lstrip(".") or "archivo"
    base, ext = os.path.splitext(nombre)
    ext = ext.lower()
    if ext not in EXT_PERMITIDAS:
        raise HTTPException(
            status_code=400,
            detail=f"Tipo de archivo no permitido ({ext or 'sin extensión'}). "
                   f"Formatos aceptados: imágenes, videos, PDF, Word, Excel y PowerPoint."
        )
    base = (prefijo + base)[:110] or "archivo"
    candidato, n = f"{base}{ext}", 1
    while (UPLOADS_DIR / candidato).exists():
        candidato = f"{base}_{n}{ext}"
        n += 1
    return candidato


def _guardar_subida(archivo: UploadFile, prefijo: str = "") -> tuple[str, str]:
    """Guarda el archivo en data/uploads validando tipo y tamaño. Retorna (url, tipo)."""
    nombre = _nombre_seguro(archivo.filename, prefijo)
    destino = UPLOADS_DIR / nombre
    limite = MAX_UPLOAD_MB * 1024 * 1024
    escrito = 0
    try:
        with open(destino, "wb") as buffer:
            while True:
                bloque = archivo.file.read(1024 * 1024)
                if not bloque:
                    break
                escrito += len(bloque)
                if escrito > limite:
                    raise HTTPException(status_code=413, detail=f"El archivo supera el tamaño máximo permitido ({MAX_UPLOAD_MB} MB).")
                buffer.write(bloque)
    except HTTPException:
        destino.unlink(missing_ok=True)
        raise
    if escrito == 0:
        destino.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="El archivo está vacío.")

    ext = destino.suffix.lower()
    tipo = "imagen" if ext in EXT_IMAGEN else "video" if ext in EXT_VIDEO else "documento"
    docs.invalidar_indice()
    return f"/uploads/{nombre}", tipo


def _proyecto_con_documento(p) -> dict:
    d = p.to_dict()
    doc_nombre = docs.documento_de_proyecto(p)
    d["documento_nombre"] = doc_nombre
    d["documento_url"] = docs.url_documento(doc_nombre)
    d["tiene_documento"] = bool(doc_nombre)
    return d


def _pagina_mensaje(titulo: str, icono: str, cuerpo_html: str, status_code: int) -> HTMLResponse:
    """Página informativa con el estilo visual de Equigrup (documento no encontrado, sesión requerida)."""
    contenido = f"""<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{html.escape(titulo)} | Equigrup</title>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&display=swap" rel="stylesheet">
    <style>
        body {{ background-color: #0b1120; color: #f1f5f9; font-family: 'Inter', sans-serif; display: flex;
               align-items: center; justify-content: center; min-height: 100vh; margin: 0; padding: 20px; box-sizing: border-box; }}
        .card {{ background: #1e293b; border: 1px solid #334155; border-radius: 16px; padding: 36px 32px;
                max-width: 520px; text-align: center; box-shadow: 0 10px 30px rgba(0,0,0,0.5); }}
        .icon {{ font-size: 48px; margin-bottom: 16px; }}
        h1 {{ font-size: 20px; margin: 0 0 12px 0; color: #f8fafc; font-weight: 700; }}
        p {{ font-size: 14px; color: #94a3b8; line-height: 1.6; margin-bottom: 24px; }}
        .tag {{ background: rgba(56, 189, 248, 0.15); color: #38bdf8; padding: 4px 10px; border-radius: 6px;
               font-weight: 600; word-break: break-all; display: inline-block; margin: 4px 0; }}
        .actions {{ display: flex; gap: 12px; justify-content: center; flex-wrap: wrap; }}
        a, button {{ padding: 10px 20px; border-radius: 8px; font-size: 13.5px; font-weight: 600;
                    text-decoration: none; cursor: pointer; transition: all 0.2s; font-family: inherit; }}
        .btn-primary {{ background: #2563eb; color: white; border: 1px solid #3b82f6; }}
        .btn-primary:hover {{ background: #1d4ed8; }}
        .btn-secondary {{ background: #0f172a; color: #cbd5e1; border: 1px solid #334155; }}
        .btn-secondary:hover {{ background: #334155; }}
    </style>
</head>
<body>
    <div class="card">
        <div class="icon">{icono}</div>
        <h1>{html.escape(titulo)}</h1>
        <p>{cuerpo_html}</p>
        <div class="actions">
            <a href="/admin" class="btn-primary">← Volver al Panel</a>
            <button onclick="window.close()" class="btn-secondary">Cerrar pestaña</button>
        </div>
    </div>
</body>
</html>"""
    return HTMLResponse(content=contenido, status_code=status_code)


# ==============================================================================
# DOCUMENTOS TÉCNICOS (solo con sesión iniciada)
# ==============================================================================
def _servir_documento(nombre_archivo: str, usuario):
    if not usuario:
        return _pagina_mensaje(
            "Acceso Restringido", "🔒",
            "Los informes y manuales técnicos de Equigrup solo están disponibles para el personal autorizado. "
            "Inicia sesión en el panel administrativo y vuelve a abrir el documento.",
            401
        )

    archivo = docs.buscar_archivo_documento(nombre_archivo)
    if not archivo:
        return _pagina_mensaje(
            "Documento Físico no Adjunto", "📂",
            f"El registro <span class=\"tag\">{html.escape(nombre_archivo)}</span> está guardado en la Base de Datos "
            f"de Equigrup, pero aún no se le ha adjuntado un archivo PDF o Word digital en el servidor.",
            404
        )

    media_type = mimetypes.guess_type(archivo.name)[0] or "application/octet-stream"
    # 'inline' abre PDFs e imágenes en el visor del navegador; FileResponse codifica
    # correctamente los nombres con tildes, ñ o símbolos (RFC 5987).
    return FileResponse(path=str(archivo), media_type=media_type,
                        filename=archivo.name, content_disposition_type="inline")


@app.get("/api/documentos/{nombre_archivo:path}")
def obtener_o_ver_documento(nombre_archivo: str, usuario=Depends(usuario_opcional)):
    """
    Sirve cualquier documento de referencia (PDF, Word, imagen) para visualización o descarga.
    Si no existe archivo físico, retorna una página informativa amigable.
    """
    return _servir_documento(nombre_archivo, usuario)


@app.get("/documents/{nombre_archivo:path}", include_in_schema=False)
def obtener_documento_por_ruta(nombre_archivo: str, usuario=Depends(usuario_opcional)):
    return _servir_documento(nombre_archivo, usuario)


# Imágenes y videos publicados en el blog/banner (contenido público del sitio)
app.mount("/uploads", StaticFiles(directory=str(UPLOADS_DIR)), name="uploads")


# ==============================================================================
# ENDPOINTS DE AUTENTICACIÓN Y SEGURIDAD
# ==============================================================================
@app.post("/api/auth/login")
def login_endpoint(req: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    clave_limite = f"{_ip_cliente(request)}|{req.username.strip().lower()}"
    espera = security.limitador_login.segundos_bloqueo(clave_limite)
    if espera:
        raise HTTPException(
            status_code=429,
            detail=f"Demasiados intentos fallidos. Espera {max(1, espera // 60)} minuto(s) e inténtalo de nuevo."
        )

    usuario = crud.verificar_login(db, req.username, req.password)
    if not usuario:
        security.limitador_login.registrar_fallo(clave_limite)
        raise HTTPException(
            status_code=401,
            detail="Credenciales incorrectas. Verifica tu usuario y contraseña."
        )
    security.limitador_login.limpiar(clave_limite)

    horas = 24 * 7 if req.recordar else security.SESSION_HORAS
    token = security.crear_token_sesion(usuario.id, usuario.username, horas=horas)
    response.set_cookie(
        key=security.SESSION_COOKIE,
        value=token,
        max_age=horas * 3600 if req.recordar else None,  # sin 'recordar': se borra al cerrar el navegador
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
        path="/",
    )
    return {
        "autenticado": True,
        "token": token,
        "usuario": usuario.to_dict(),
        "mensaje": f"Bienvenido, {usuario.nombre_completo}"
    }


@app.post("/api/auth/logout")
def logout_endpoint(response: Response):
    response.delete_cookie(security.SESSION_COOKIE, path="/")
    return {"exito": True, "mensaje": "Sesión cerrada correctamente."}


@app.post("/api/auth/solicitar-codigo")
def solicitar_codigo_endpoint(req: SolicitarCodigoRequest, request: Request, db: Session = Depends(get_db)):
    identificador = req.email_o_username.strip()
    if not identificador:
        raise HTTPException(status_code=400, detail="Debes proporcionar un usuario o correo válido.")

    resultado = crud.generar_codigo_recuperacion(db, identificador)
    if not resultado:
        raise HTTPException(
            status_code=404,
            detail="No existe una cuenta activa con ese usuario o correo. Verifica el dato e inténtalo de nuevo."
        )

    email_destino, codigo = resultado
    res_envio = enviar_codigo_verificacion_email(email_destino, codigo)
    email_visible = security.enmascarar_email(email_destino)
    modo = res_envio.get("modo")

    if modo == "smtp_real":
        mensaje = f"Código enviado exitosamente a tu correo ({email_visible})."
    else:
        mensaje = (f"Código de verificación generado para {email_visible}. "
                   f"No fue posible enviarlo por correo en este momento: consúltalo en la consola del servidor.")

    return {
        "exito": True,
        "email": email_visible,          # solo para mostrar en pantalla
        "identificador": identificador,  # se reenvía al confirmar el cambio
        "mensaje": mensaje,
        "modo": modo,
        # El código solo se muestra en pantalla en modo local (sin SMTP) y desde el mismo equipo del servidor
        "codigo_dev": res_envio.get("codigo_dev") if _es_local(request) else None
    }


@app.post("/api/auth/verificar-y-cambiar-password")
def cambiar_password_endpoint(req: CambiarPasswordRequest, request: Request, db: Session = Depends(get_db)):
    if len(req.nueva_password) < security.PASSWORD_MIN_LEN:
        raise HTTPException(
            status_code=400,
            detail=f"La nueva contraseña debe tener al menos {security.PASSWORD_MIN_LEN} caracteres."
        )

    clave_limite = f"{_ip_cliente(request)}|{req.email.strip().lower()}"
    if security.limitador_codigo.segundos_bloqueo(clave_limite):
        raise HTTPException(
            status_code=429,
            detail="Demasiados códigos incorrectos. Solicita un código nuevo dentro de unos minutos."
        )

    exito = crud.cambiar_password_con_codigo(db, req.email, req.codigo, req.nueva_password)
    if not exito:
        security.limitador_codigo.registrar_fallo(clave_limite)
        raise HTTPException(
            status_code=400,
            detail="El código de verificación es inválido o ha expirado (15 minutos de validez)."
        )
    security.limitador_codigo.limpiar(clave_limite)

    return {
        "exito": True,
        "mensaje": "¡Contraseña actualizada exitosamente! Ya puedes iniciar sesión con tu nueva clave."
    }


@app.get("/api/auth/verificar-sesion")
def verificar_sesion_endpoint(usuario=Depends(usuario_actual)):
    return {"estado": "activo", "sistema": "Equigrup Security Portal v2.0", "usuario": usuario.to_dict()}


@app.get("/api/estado")
def estado_sistema(detalle: bool = False, usuario=Depends(usuario_actual), db: Session = Depends(get_db)):
    """
    Diagnóstico del sistema: base de datos y motor de IA.
    Con ?detalle=true también cuenta los fragmentos indexados en la base documental
    (más lento la primera vez, porque carga el modelo de embeddings).
    """
    from app.database import gestion
    estado = {
        "base_datos": descripcion_conexion(),
        "proyectos": crud.contar_proyectos_por_estado(db),
        "gestion": gestion.resumen_gestion(db),
        "publicaciones_blog": len(crud.obtener_publicaciones(db, limit=10000)),
        "ollama": estado_ollama(),
    }
    if detalle:
        from app.rag.buscar_documentos import contar_fragmentos
        estado["rag_fragmentos_indexados"] = contar_fragmentos()
    return estado


# ==============================================================================
# CHAT CON EQUI
# ==============================================================================
@app.post("/chat", response_model=ChatResponse)
def chat_endpoint(request: ChatRequest, usuario=Depends(usuario_actual)):
    if not request.mensaje.strip():
        raise HTTPException(status_code=400, detail="El mensaje no puede estar vacío.")

    historial = [t.model_dump() for t in request.historial]
    return procesar_mensaje_equi(request.mensaje, historial=historial)


# ==============================================================================
# PROYECTOS (BASE DE DATOS)
# ==============================================================================
@app.post("/api/proyectos")
def crear_proyecto_endpoint(datos: ProyectoCreate, usuario=Depends(usuario_actual), db: Session = Depends(get_db)):
    _validar_contrato(db, datos.contrato_id)
    nuevo = crud.crear_proyecto(db, datos.model_dump())
    return {
        "mensaje": "Proyecto registrado exitosamente",
        "proyecto": nuevo.to_dict()
    }


@app.get("/api/proyectos")
def listar_proyectos(response: Response, db: Session = Depends(get_db)):
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return [_proyecto_con_documento(p) for p in crud.obtener_proyectos(db)]


@app.get("/api/proyectos/{proyecto_id}")
def ver_proyecto(proyecto_id: int, db: Session = Depends(get_db)):
    p = crud.obtener_proyecto_por_id(db, proyecto_id)
    if not p:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    return _proyecto_con_documento(p)


@app.put("/api/proyectos/{proyecto_id}")
def actualizar_proyecto_endpoint(proyecto_id: int, datos: ProyectoUpdate,
                                 usuario=Depends(usuario_actual), db: Session = Depends(get_db)):
    cambios = datos.model_dump(exclude_unset=True)
    if "titulo" in cambios and not (cambios["titulo"] or "").strip():
        raise HTTPException(status_code=400, detail="El título del proyecto no puede quedar vacío.")
    _validar_contrato(db, cambios.get("contrato_id"))
    p_act = crud.actualizar_proyecto(db, proyecto_id, cambios)
    if not p_act:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    return {"mensaje": "Proyecto actualizado exitosamente", "proyecto": _proyecto_con_documento(p_act)}


@app.post("/api/proyectos/{proyecto_id}/imagen")
def actualizar_imagen_proyecto(proyecto_id: int, archivo: UploadFile = File(...),
                               usuario=Depends(usuario_actual), db: Session = Depends(get_db)):
    p = crud.obtener_proyecto_por_id(db, proyecto_id)
    if not p:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    url_archivo, tipo = _guardar_subida(archivo, prefijo=f"proj_{proyecto_id}_")
    if tipo != "imagen":
        raise HTTPException(status_code=400, detail="El archivo debe ser una imagen válida (JPG, PNG, WEBP).")
    url_ant = p.imagen_url
    p.imagen_url = url_archivo
    db.commit()
    db.refresh(p)
    if url_ant:
        crud.eliminar_archivo_fisico_si_huerfano(db, url_ant)
    return {"mensaje": "Imagen principal del proyecto actualizada exitosamente", "proyecto": _proyecto_con_documento(p)}


@app.delete("/api/proyectos/{proyecto_id}/imagen")
def eliminar_imagen_proyecto(proyecto_id: int, usuario=Depends(usuario_actual), db: Session = Depends(get_db)):
    p = crud.obtener_proyecto_por_id(db, proyecto_id)
    if not p:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    url_ant = p.imagen_url
    p.imagen_url = None
    db.commit()
    db.refresh(p)
    if url_ant:
        crud.eliminar_archivo_fisico_si_huerfano(db, url_ant)
    return {"mensaje": "Imagen principal eliminada", "proyecto": _proyecto_con_documento(p)}


@app.delete("/api/proyectos/{proyecto_id}")
def eliminar_proyecto_endpoint(proyecto_id: int, usuario=Depends(usuario_actual), db: Session = Depends(get_db)):
    exito = crud.eliminar_proyecto(db, proyecto_id)
    if not exito:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    return {"mensaje": "Proyecto y sus publicaciones asociadas eliminados exitosamente"}


# ==============================================================================
# MULTIMEDIA / SUBIDA DE ARCHIVOS
# ==============================================================================
@app.get("/api/multimedia")
def listar_multimedia(proyecto_id: Optional[int] = None, db: Session = Depends(get_db)):
    if proyecto_id:
        items = crud.obtener_multimedia_por_proyecto(db, proyecto_id)
    else:
        items = crud.obtener_toda_multimedia(db)
    res = []
    for m in items:
        d = m.to_dict()
        d["proyecto_titulo"] = m.proyecto.titulo if m.proyecto else "Galería General"
        res.append(d)
    return res


@app.delete("/api/multimedia/{media_id}")
def eliminar_multimedia_endpoint(media_id: int, usuario=Depends(usuario_actual), db: Session = Depends(get_db)):
    exito = crud.eliminar_multimedia(db, media_id)
    if not exito:
        raise HTTPException(status_code=404, detail="Archivo multimedia no encontrado")
    return {"mensaje": "Archivo multimedia eliminado exitosamente"}


@app.post("/api/upload")
def subir_archivo(
    archivo: UploadFile = File(...),
    proyecto_id: Optional[int] = Form(None),
    titulo: Optional[str] = Form(None),
    seccion: Optional[str] = Form("galeria"),
    usuario=Depends(usuario_actual),
    db: Session = Depends(get_db)
):
    proyecto = None
    if proyecto_id:
        proyecto = crud.obtener_proyecto_por_id(db, proyecto_id)
        if not proyecto:
            raise HTTPException(status_code=404, detail=f"No existe el proyecto #{proyecto_id} para asociar el archivo.")

    try:
        url_archivo, tipo = _guardar_subida(archivo)

        registro_media = crud.agregar_multimedia(db, {
            "proyecto_id": proyecto.id if proyecto else None,
            "titulo": (titulo or "").strip() or archivo.filename,
            "tipo": tipo,
            "archivo_url": url_archivo,
            "seccion": seccion
        })

        # La primera imagen asociada a un proyecto sin foto se convierte en su imagen principal
        if proyecto and tipo == "imagen" and not proyecto.imagen_url:
            proyecto.imagen_url = url_archivo
            db.commit()

        return {
            "mensaje": "Archivo subido exitosamente",
            "url": url_archivo,
            "multimedia": registro_media.to_dict()
        }
    except HTTPException:
        raise
    except Exception as e:
        print(f"[!] Error al subir archivo: {e}", flush=True)
        raise HTTPException(status_code=500, detail="No se pudo guardar el archivo en el servidor.")


# ==============================================================================
# BLOG Y BANNER WEB
# ==============================================================================
@app.get("/api/blog")
def listar_publicaciones_blog(response: Response, solo_banner: bool = False, db: Session = Depends(get_db)):
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    pubs = crud.obtener_publicaciones(db, solo_banner=solo_banner)
    return [p.to_dict() for p in pubs]


@app.get("/api/blog/{pub_id}")
def ver_publicacion_blog(pub_id: int, db: Session = Depends(get_db)):
    pub = crud.obtener_publicacion_por_id(db, pub_id)
    if not pub:
        raise HTTPException(status_code=404, detail="Publicación no encontrada")
    return pub.to_dict()


@app.post("/api/blog/publicar")
def publicar_en_blog_endpoint(
    titulo: str = Form(...),
    resumen: Optional[str] = Form(None),
    contenido: str = Form(...),
    proyecto_id: Optional[int] = Form(None),
    es_banner: bool = Form(True),
    categoria: Optional[str] = Form("Noticias y Obras"),
    autor: Optional[str] = Form("Equigrup"),
    archivo: Optional[UploadFile] = File(None),
    usuario=Depends(usuario_actual),
    db: Session = Depends(get_db)
):
    titulo, contenido = titulo.strip(), contenido.strip()
    if not titulo or not contenido:
        raise HTTPException(status_code=400, detail="El título y el contenido de la publicación son obligatorios.")

    proyecto = crud.obtener_proyecto_por_id(db, proyecto_id) if proyecto_id else None

    try:
        url_multimedia, tipo_media = None, "imagen"

        if archivo and archivo.filename:
            ext = Path(archivo.filename).suffix.lower()
            if ext not in EXT_IMAGEN | EXT_VIDEO:
                raise HTTPException(status_code=400, detail="La publicación solo admite una imagen o un video como archivo principal.")
            url_multimedia, tipo_media = _guardar_subida(archivo, prefijo=f"blog_{int(time.time())}_")

        # Si no se subió archivo pero se vinculó a un proyecto, se usa la imagen del proyecto
        if not url_multimedia and proyecto and proyecto.imagen_url:
            url_multimedia, tipo_media = proyecto.imagen_url, "imagen"

        nueva_pub = crud.crear_publicacion(db, {
            "proyecto_id": proyecto.id if proyecto else None,
            "titulo": titulo[:250],
            "resumen": (resumen or "").strip()[:500] or None,
            "contenido": contenido,
            "multimedia_url": url_multimedia,
            "tipo_multimedia": tipo_media,
            "es_banner": es_banner,
            "categoria": (categoria or "").strip() or "Noticias y Obras",
            "autor": (autor or "").strip() or "Equigrup"
        })
        return {
            "mensaje": "Publicación creada exitosamente para el blog y banner",
            "publicacion": nueva_pub.to_dict()
        }
    except HTTPException:
        raise
    except Exception as e:
        print(f"[!] Error al publicar en el blog: {e}", flush=True)
        raise HTTPException(status_code=500, detail="No se pudo crear la publicación en el blog.")


@app.post("/api/blog/{pub_id}/multimedia")
def actualizar_multimedia_blog(pub_id: int, archivo: UploadFile = File(...),
                               usuario=Depends(usuario_actual), db: Session = Depends(get_db)):
    pub = crud.obtener_publicacion_por_id(db, pub_id)
    if not pub:
        raise HTTPException(status_code=404, detail="Publicación no encontrada")
    url_multimedia, tipo_media = _guardar_subida(archivo, prefijo=f"blog_{int(time.time())}_")
    url_ant = pub.multimedia_url
    pub.multimedia_url = url_multimedia
    pub.tipo_multimedia = tipo_media
    db.commit()
    db.refresh(pub)
    if url_ant:
        crud.eliminar_archivo_fisico_si_huerfano(db, url_ant)
    return {"mensaje": "Multimedia de la publicación actualizada exitosamente", "publicacion": pub.to_dict()}


@app.delete("/api/blog/{pub_id}/multimedia")
def eliminar_multimedia_blog(pub_id: int, usuario=Depends(usuario_actual), db: Session = Depends(get_db)):
    pub = crud.obtener_publicacion_por_id(db, pub_id)
    if not pub:
        raise HTTPException(status_code=404, detail="Publicación no encontrada")
    url_ant = pub.multimedia_url
    pub.multimedia_url = None
    pub.tipo_multimedia = None
    db.commit()
    db.refresh(pub)
    if url_ant:
        crud.eliminar_archivo_fisico_si_huerfano(db, url_ant)
    return {"mensaje": "Multimedia eliminada de la publicación", "publicacion": pub.to_dict()}


@app.put("/api/blog/{pub_id}")
def actualizar_publicacion_blog_endpoint(pub_id: int, datos: PublicacionUpdate,
                                         usuario=Depends(usuario_actual), db: Session = Depends(get_db)):
    cambios = datos.model_dump(exclude_unset=True)
    for obligatorio in ("titulo", "contenido"):
        if obligatorio in cambios and not (cambios[obligatorio] or "").strip():
            raise HTTPException(status_code=400, detail="El título y el contenido no pueden quedar vacíos.")
    # El resumen sí puede quedar vacío: se guarda como texto vacío
    if cambios.get("resumen") is None and "resumen" in cambios:
        cambios["resumen"] = ""
    pub_act = crud.actualizar_publicacion(db, pub_id, cambios)
    if not pub_act:
        raise HTTPException(status_code=404, detail="Publicación no encontrada")
    return {"mensaje": "Publicación actualizada exitosamente", "publicacion": pub_act.to_dict()}


@app.delete("/api/blog/{pub_id}")
def eliminar_publicacion_blog_endpoint(pub_id: int, usuario=Depends(usuario_actual), db: Session = Depends(get_db)):
    exito = crud.eliminar_publicacion(db, pub_id)
    if not exito:
        raise HTTPException(status_code=404, detail="Publicación no encontrada")
    return {"mensaje": "Publicación eliminada exitosamente"}


@app.post("/api/blog/{pub_id}/toggle-banner")
def toggle_banner_endpoint(pub_id: int, usuario=Depends(usuario_actual), db: Session = Depends(get_db)):
    pub = crud.alternar_banner_publicacion(db, pub_id)
    if not pub:
        raise HTTPException(status_code=404, detail="Publicación no encontrada")
    return {
        "mensaje": "Estado de banner actualizado",
        "es_banner": bool(pub.es_banner),
        "publicacion": pub.to_dict()
    }


# ==============================================================================
# SERVIR FRONTEND
# ==============================================================================
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

    _SIN_CACHE = {"Cache-Control": "no-cache, no-store, must-revalidate"}

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon():
        logo = FRONTEND_DIR / "assets" / "logo-equigrup.png"
        if logo.is_file():
            return FileResponse(str(logo), media_type="image/png")
        svg_favicon = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><text y=".9em" font-size="90">🤖</text></svg>"""
        return Response(content=svg_favicon, media_type="image/svg+xml")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(str(FRONTEND_DIR / "index.html"), headers=_SIN_CACHE)

    @app.get("/admin", include_in_schema=False)
    @app.get("/portal", include_in_schema=False)
    def admin_portal():
        return FileResponse(str(FRONTEND_DIR / "admin.html"), headers=_SIN_CACHE)

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8080))
    print("\n" + "=" * 60)
    print("🚀 Servidor Asistente Equigrup Iniciando...")
    print(f"🌐 Interfaz Web: http://127.0.0.1:{port}")
    print(f"🛡️ Portal Admin:  http://127.0.0.1:{port}/admin")
    print("=" * 60 + "\n")
    uvicorn.run("main:app", host="127.0.0.1", port=port, reload=True)
