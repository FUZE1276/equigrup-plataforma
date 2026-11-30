from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, Date, ForeignKey, Numeric, CheckConstraint
from sqlalchemy.orm import relationship
from app.database.db import Base

class Proyecto(Base):
    __tablename__ = "proyectos"

    id = Column(Integer, primary_key=True, index=True)
    titulo = Column(String(200), nullable=False, index=True)
    cliente = Column(String(150), nullable=True)
    ubicacion = Column(String(150), nullable=True)
    categoria = Column(String(100), nullable=True) # Ej: Instalación, Mantenimiento, Montaje
    estado = Column(String(50), default="En ejecución") # En ejecución, Completado, Planificado
    maquinaria = Column(String(200), nullable=True) # Ej: Compresores reciprocantes, Bombas API
    descripcion = Column(Text, nullable=True)
    imagen_url = Column(String(500), nullable=True)
    creado_por = Column(String(100), default="Freddy")
    creado_en = Column(DateTime, default=datetime.utcnow)
    contrato_id = Column(Integer, ForeignKey("contratos.id", ondelete="SET NULL"), nullable=True, index=True)

    # Relación con archivos multimedia
    multimedia = relationship("Multimedia", back_populates="proyecto", cascade="all, delete-orphan")
    # Contrato u orden (OC/ODS) que respalda el proyecto
    contrato = relationship("Contrato", back_populates="proyectos")
    # Herramientas asignadas y materiales consumidos en el proyecto
    asignaciones = relationship("AsignacionHerramienta", back_populates="proyecto",
                                cascade="all, delete-orphan", passive_deletes=True)
    movimientos = relationship("MovimientoInventario", back_populates="proyecto", passive_deletes=True)

    def to_dict(self):
        return {
            "id": self.id,
            "titulo": self.titulo,
            "cliente": self.cliente or "",
            "ubicacion": self.ubicacion or "",
            "categoria": self.categoria or "General",
            "estado": self.estado or "En ejecución",
            "maquinaria": self.maquinaria or "",
            "descripcion": self.descripcion or "",
            "imagen_url": self.imagen_url or "",
            "creado_por": self.creado_por or "Admin",
            "creado_en": self.creado_en.strftime("%Y-%m-%d %H:%M") if self.creado_en else "",
            "contrato_id": self.contrato_id,
            "contrato_numero": self.contrato.numero if self.contrato else None,
            "multimedia": [m.to_dict() for m in self.multimedia] if self.multimedia else []
        }

class Multimedia(Base):
    __tablename__ = "multimedia"

    id = Column(Integer, primary_key=True, index=True)
    proyecto_id = Column(Integer, ForeignKey("proyectos.id"), nullable=True)
    titulo = Column(String(150), nullable=True)
    tipo = Column(String(50), default="imagen") # imagen, plano, pdf, video
    archivo_url = Column(String(500), nullable=False)
    seccion = Column(String(100), default="galeria") # galeria, portada, documentos
    subido_en = Column(DateTime, default=datetime.utcnow)

    proyecto = relationship("Proyecto", back_populates="multimedia")

    def to_dict(self):
        return {
            "id": self.id,
            "proyecto_id": self.proyecto_id,
            "titulo": self.titulo or "",
            "tipo": self.tipo,
            "archivo_url": self.archivo_url,
            "seccion": self.seccion,
            "subido_en": self.subido_en.strftime("%Y-%m-%d %H:%M") if self.subido_en else ""
        }

class PublicacionBlog(Base):
    __tablename__ = "publicaciones_blog"

    id = Column(Integer, primary_key=True, index=True)
    proyecto_id = Column(Integer, ForeignKey("proyectos.id"), nullable=True)
    titulo = Column(String(250), nullable=False)
    resumen = Column(String(500), nullable=True) # Resumen corto para banner
    contenido = Column(Text, nullable=False) # Descripción o artículo completo
    multimedia_url = Column(String(500), nullable=True) # URL de imagen o video
    tipo_multimedia = Column(String(50), default="imagen") # imagen, video
    es_banner = Column(Integer, default=1) # 1 si se destaca en el banner principal, 0 si no
    categoria = Column(String(100), default="Noticias y Obras")
    publicado = Column(Integer, default=1) # 1 publicado, 0 borrador
    autor = Column(String(100), default="Equigrup")
    creado_en = Column(DateTime, default=datetime.utcnow)

    proyecto = relationship("Proyecto")

    def to_dict(self):
        return {
            "id": self.id,
            "proyecto_id": self.proyecto_id,
            "titulo": self.titulo,
            "resumen": self.resumen or "",
            "contenido": self.contenido or "",
            "multimedia_url": self.multimedia_url or "",
            "tipo_multimedia": self.tipo_multimedia or "imagen",
            "es_banner": bool(self.es_banner),
            "categoria": self.categoria or "Noticias y Obras",
            "publicado": bool(self.publicado),
            "autor": self.autor or "Equigrup",
            "creado_en": self.creado_en.strftime("%Y-%m-%d %H:%M") if self.creado_en else "",
            "proyecto_titulo": self.proyecto.titulo if self.proyecto else None
        }

class Usuario(Base):
    __tablename__ = "usuarios"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(100), unique=True, nullable=False, index=True)
    email = Column(String(150), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    nombre_completo = Column(String(150), default="Freddy")
    rol = Column(String(50), default="admin")
    activo = Column(Integer, default=1)
    creado_en = Column(DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "username": self.username,
            "email": self.email,
            "nombre_completo": self.nombre_completo,
            "rol": self.rol,
            "activo": bool(self.activo),
            "creado_en": self.creado_en.strftime("%Y-%m-%d %H:%M") if self.creado_en else ""
        }

class CodigoRecuperacion(Base):
    __tablename__ = "codigos_recuperacion"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(150), nullable=False, index=True)
    codigo = Column(String(10), nullable=False)
    expira_en = Column(DateTime, nullable=False)
    usado = Column(Integer, default=0)
    creado_en = Column(DateTime, default=datetime.utcnow)


# ==============================================================================
# MÓDULOS DE GESTIÓN EMPRESARIAL: CONTRATOS, HERRAMIENTAS E INVENTARIO
# ==============================================================================
def _fecha(d):
    return d.isoformat() if d else None


def _num(v):
    return float(v) if v is not None else None


class Contrato(Base):
    """Contrato, orden de compra (OC) u orden de servicio (ODS) con un cliente."""
    __tablename__ = "contratos"

    id = Column(Integer, primary_key=True, index=True)
    numero = Column(String(80), unique=True, nullable=False, index=True)   # Ej: OC420559, ODS EQUI-003
    tipo = Column(String(40), nullable=False, default="Orden de compra")  # Contrato, Orden de compra, Orden de servicio
    cliente = Column(String(150), nullable=False, index=True)
    objeto = Column(Text, nullable=True)                                 # Alcance del contrato
    fecha_inicio = Column(Date, nullable=True)
    fecha_fin = Column(Date, nullable=True)
    valor = Column(Numeric(16, 2), nullable=True)
    moneda = Column(String(3), nullable=False, default="COP")
    estado = Column(String(30), nullable=False, default="Vigente")        # Vigente, En ejecución, Ejecutado, Liquidado, Suspendido
    documento_url = Column(String(500), nullable=True)
    observaciones = Column(Text, nullable=True)
    creado_en = Column(DateTime, default=datetime.utcnow)

    proyectos = relationship("Proyecto", back_populates="contrato")

    __table_args__ = (
        CheckConstraint("valor IS NULL OR valor >= 0", name="ck_contratos_valor_no_negativo"),
        CheckConstraint("fecha_fin IS NULL OR fecha_inicio IS NULL OR fecha_fin >= fecha_inicio",
                        name="ck_contratos_fechas"),
    )

    def to_dict(self, con_proyectos: bool = True):
        d = {
            "id": self.id, "numero": self.numero, "tipo": self.tipo, "cliente": self.cliente,
            "objeto": self.objeto or "", "fecha_inicio": _fecha(self.fecha_inicio),
            "fecha_fin": _fecha(self.fecha_fin), "valor": _num(self.valor), "moneda": self.moneda,
            "estado": self.estado, "documento_url": self.documento_url or "",
            "observaciones": self.observaciones or "",
            "creado_en": self.creado_en.strftime("%Y-%m-%d %H:%M") if self.creado_en else "",
            "total_proyectos": len(self.proyectos or []),
        }
        if con_proyectos:
            d["proyectos"] = [{"id": p.id, "titulo": p.titulo, "estado": p.estado} for p in (self.proyectos or [])]
        return d


class Herramienta(Base):
    """Herramienta o equipo de medición de Equigrup (alineadores, niveles, torquímetros...)."""
    __tablename__ = "herramientas"

    id = Column(Integer, primary_key=True, index=True)
    codigo = Column(String(40), unique=True, nullable=False, index=True)   # Ej: HER-001
    nombre = Column(String(150), nullable=False, index=True)
    categoria = Column(String(60), nullable=False, default="Medición")    # Medición, Alineación láser, Torque, Eléctrica, Izaje, Manual
    marca = Column(String(80), nullable=True)
    modelo = Column(String(80), nullable=True)
    numero_serie = Column(String(80), nullable=True)
    estado = Column(String(30), nullable=False, default="Disponible")     # Disponible, Asignada, En mantenimiento, Fuera de servicio, Por verificar
    ubicacion = Column(String(120), nullable=True)
    fecha_calibracion = Column(Date, nullable=True)
    proxima_calibracion = Column(Date, nullable=True)
    fuente = Column(String(250), nullable=True)                           # Documento de donde proviene el registro
    observaciones = Column(Text, nullable=True)
    creado_en = Column(DateTime, default=datetime.utcnow)

    asignaciones = relationship("AsignacionHerramienta", back_populates="herramienta",
                                cascade="all, delete-orphan", order_by="AsignacionHerramienta.fecha_salida.desc()")

    def asignacion_activa(self):
        return next((a for a in (self.asignaciones or []) if a.fecha_retorno is None), None)

    def to_dict(self):
        activa = self.asignacion_activa()
        return {
            "id": self.id, "codigo": self.codigo, "nombre": self.nombre, "categoria": self.categoria,
            "marca": self.marca or "", "modelo": self.modelo or "", "numero_serie": self.numero_serie or "",
            "estado": self.estado, "ubicacion": self.ubicacion or "",
            "fecha_calibracion": _fecha(self.fecha_calibracion),
            "proxima_calibracion": _fecha(self.proxima_calibracion),
            "calibracion_vencida": bool(self.proxima_calibracion and self.proxima_calibracion < datetime.utcnow().date()),
            "fuente": self.fuente or "", "observaciones": self.observaciones or "",
            "asignacion_activa": activa.to_dict() if activa else None,
        }


class AsignacionHerramienta(Base):
    """Préstamo de una herramienta a un proyecto (salida y retorno)."""
    __tablename__ = "asignaciones_herramienta"

    id = Column(Integer, primary_key=True, index=True)
    herramienta_id = Column(Integer, ForeignKey("herramientas.id", ondelete="CASCADE"), nullable=False, index=True)
    proyecto_id = Column(Integer, ForeignKey("proyectos.id", ondelete="CASCADE"), nullable=False, index=True)
    responsable = Column(String(120), nullable=True)
    fecha_salida = Column(Date, nullable=False, default=lambda: datetime.utcnow().date())
    fecha_retorno = Column(Date, nullable=True)
    observaciones = Column(Text, nullable=True)

    herramienta = relationship("Herramienta", back_populates="asignaciones")
    proyecto = relationship("Proyecto", back_populates="asignaciones")

    __table_args__ = (
        CheckConstraint("fecha_retorno IS NULL OR fecha_retorno >= fecha_salida", name="ck_asignacion_fechas"),
    )

    def to_dict(self):
        return {
            "id": self.id, "herramienta_id": self.herramienta_id,
            "herramienta": self.herramienta.nombre if self.herramienta else None,
            "proyecto_id": self.proyecto_id,
            "proyecto": self.proyecto.titulo if self.proyecto else None,
            "responsable": self.responsable or "", "fecha_salida": _fecha(self.fecha_salida),
            "fecha_retorno": _fecha(self.fecha_retorno), "observaciones": self.observaciones or "",
            "activa": self.fecha_retorno is None,
        }


class ItemInventario(Base):
    """Material o consumible en bodega (grout epóxico, resinas, pernos, brocas...)."""
    __tablename__ = "inventario"

    id = Column(Integer, primary_key=True, index=True)
    codigo = Column(String(40), unique=True, nullable=False, index=True)   # Ej: MAT-001
    nombre = Column(String(150), nullable=False, index=True)
    categoria = Column(String(60), nullable=False, default="Material")    # Grout epóxico, Resina, Perno de anclaje, Consumible, Repuesto
    unidad = Column(String(20), nullable=False, default="und")            # und, kit, kg, L, m
    cantidad = Column(Numeric(14, 3), nullable=False, default=0)
    stock_minimo = Column(Numeric(14, 3), nullable=False, default=0)
    ubicacion = Column(String(120), nullable=True)
    proveedor = Column(String(150), nullable=True)
    costo_unitario = Column(Numeric(16, 2), nullable=True)
    fuente = Column(String(250), nullable=True)
    observaciones = Column(Text, nullable=True)
    actualizado_en = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    movimientos = relationship("MovimientoInventario", back_populates="item",
                               cascade="all, delete-orphan", order_by="MovimientoInventario.fecha.desc()")

    __table_args__ = (
        CheckConstraint("cantidad >= 0", name="ck_inventario_cantidad_no_negativa"),
        CheckConstraint("stock_minimo >= 0", name="ck_inventario_minimo_no_negativo"),
    )

    def to_dict(self):
        cantidad = _num(self.cantidad) or 0.0
        minimo = _num(self.stock_minimo) or 0.0
        return {
            "id": self.id, "codigo": self.codigo, "nombre": self.nombre, "categoria": self.categoria,
            "unidad": self.unidad, "cantidad": cantidad, "stock_minimo": minimo,
            "bajo_stock": minimo > 0 and cantidad <= minimo,
            "ubicacion": self.ubicacion or "", "proveedor": self.proveedor or "",
            "costo_unitario": _num(self.costo_unitario), "fuente": self.fuente or "",
            "observaciones": self.observaciones or "",
            "actualizado_en": self.actualizado_en.strftime("%Y-%m-%d %H:%M") if self.actualizado_en else "",
        }


class MovimientoInventario(Base):
    """Entrada, salida (consumo en un proyecto) o ajuste de un ítem del inventario."""
    __tablename__ = "movimientos_inventario"

    id = Column(Integer, primary_key=True, index=True)
    item_id = Column(Integer, ForeignKey("inventario.id", ondelete="CASCADE"), nullable=False, index=True)
    proyecto_id = Column(Integer, ForeignKey("proyectos.id", ondelete="SET NULL"), nullable=True, index=True)
    tipo = Column(String(10), nullable=False)                              # Entrada, Salida, Ajuste
    cantidad = Column(Numeric(14, 3), nullable=False)
    fecha = Column(DateTime, nullable=False, default=datetime.utcnow)
    responsable = Column(String(120), nullable=True)
    observaciones = Column(Text, nullable=True)

    item = relationship("ItemInventario", back_populates="movimientos")
    proyecto = relationship("Proyecto", back_populates="movimientos")

    __table_args__ = (
        CheckConstraint("tipo IN ('Entrada', 'Salida', 'Ajuste')", name="ck_movimiento_tipo"),
        CheckConstraint("cantidad > 0 OR tipo = 'Ajuste'", name="ck_movimiento_cantidad"),
    )

    def to_dict(self):
        return {
            "id": self.id, "item_id": self.item_id, "item": self.item.nombre if self.item else None,
            "proyecto_id": self.proyecto_id, "proyecto": self.proyecto.titulo if self.proyecto else None,
            "tipo": self.tipo, "cantidad": _num(self.cantidad),
            "fecha": self.fecha.strftime("%Y-%m-%d %H:%M") if self.fecha else "",
            "responsable": self.responsable or "", "observaciones": self.observaciones or "",
        }
