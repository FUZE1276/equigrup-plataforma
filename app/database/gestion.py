"""
Reglas de negocio y operaciones CRUD de los módulos de gestión empresarial:
contratos, herramientas (con su asignación a proyectos) e inventario de
materiales (con movimientos de entrada, salida a proyectos y ajuste).

Convención de errores:
  - LookupError -> el registro no existe (la API responde 404).
  - ValueError  -> la operación viola una regla de negocio (la API responde 400/409).
"""
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.models import (
    AsignacionHerramienta, Contrato, Herramienta, ItemInventario, MovimientoInventario, Proyecto,
)

ESTADOS_CONTRATO = ["Vigente", "En ejecución", "Ejecutado", "Liquidado", "Suspendido"]
TIPOS_CONTRATO = ["Contrato", "Orden de compra", "Orden de servicio"]
ESTADOS_HERRAMIENTA = ["Disponible", "Asignada", "En mantenimiento", "Fuera de servicio", "Por verificar"]
CATEGORIAS_HERRAMIENTA = ["Alineación láser", "Medición", "Torque", "Eléctrica", "Izaje", "Manual", "Otra"]
CATEGORIAS_INVENTARIO = ["Grout epóxico", "Resina", "Perno de anclaje", "Consumible", "Repuesto", "Material"]
TIPOS_MOVIMIENTO = ["Entrada", "Salida", "Ajuste"]

_CAMPOS_CONTRATO = {"numero", "tipo", "cliente", "objeto", "fecha_inicio", "fecha_fin", "valor",
                    "moneda", "estado", "documento_url", "observaciones"}
_CAMPOS_HERRAMIENTA = {"codigo", "nombre", "categoria", "marca", "modelo", "numero_serie", "estado",
                       "ubicacion", "fecha_calibracion", "proxima_calibracion", "fuente", "observaciones"}
_CAMPOS_INVENTARIO = {"codigo", "nombre", "categoria", "unidad", "stock_minimo", "ubicacion",
                      "proveedor", "costo_unitario", "fuente", "observaciones"}


# ==============================================================================
# UTILIDADES
# ==============================================================================
def _texto(v):
    if v is None:
        return None
    v = str(v).strip()
    return v or None


def _decimal(v, campo: str, minimo: float | None = 0):
    if v is None or v == "":
        return None
    try:
        d = Decimal(str(v).replace(",", "."))
    except InvalidOperation:
        raise ValueError(f"'{campo}' debe ser un número.")
    if minimo is not None and d < minimo:
        raise ValueError(f"'{campo}' no puede ser negativo.")
    return d


def _fecha(v, campo: str):
    if v in (None, ""):
        return None
    if isinstance(v, date):
        return v
    try:
        return datetime.strptime(str(v)[:10], "%Y-%m-%d").date()
    except ValueError:
        raise ValueError(f"'{campo}' debe tener el formato AAAA-MM-DD.")


def _en_lista(valor, permitidos: list[str], campo: str):
    if valor is None:
        return None
    for p in permitidos:
        if p.lower() == str(valor).strip().lower():
            return p
    raise ValueError(f"'{campo}' debe ser uno de: {', '.join(permitidos)}.")


def _siguiente_codigo(db: Session, modelo, prefijo: str) -> str:
    codigos = [c for (c,) in db.query(modelo.codigo).filter(modelo.codigo.like(f"{prefijo}-%")).all()]
    numeros = [int(m.group(1)) for c in codigos if (m := re.match(rf"{prefijo}-(\d+)$", c))]
    return f"{prefijo}-{(max(numeros) + 1 if numeros else 1):03d}"


def _guardar(db: Session, obj, mensaje_duplicado: str):
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        texto = str(e.orig).lower()
        if "unique" in texto or "duplicate" in texto:
            raise ValueError(mensaje_duplicado)
        raise ValueError(f"Los datos no cumplen las reglas de la base de datos: {e.orig}")
    db.refresh(obj)
    return obj


def _proyecto(db: Session, proyecto_id) -> Proyecto:
    p = db.get(Proyecto, int(proyecto_id)) if proyecto_id else None
    if not p:
        raise LookupError(f"No existe el proyecto #{proyecto_id}.")
    return p


def _limpiar_contrato(datos: dict, parcial: bool) -> dict:
    d = {k: v for k, v in datos.items() if k in _CAMPOS_CONTRATO}
    for k in ("numero", "cliente", "objeto", "documento_url", "observaciones"):
        if k in d:
            d[k] = _texto(d[k])
    if "tipo" in d:
        d["tipo"] = _en_lista(d["tipo"], TIPOS_CONTRATO, "tipo") if d["tipo"] else None
    if "estado" in d:
        d["estado"] = _en_lista(d["estado"], ESTADOS_CONTRATO, "estado") if d["estado"] else None
    if "moneda" in d:
        d["moneda"] = (_texto(d["moneda"]) or "COP").upper()[:3]
    if "valor" in d:
        d["valor"] = _decimal(d["valor"], "valor")
    for k in ("fecha_inicio", "fecha_fin"):
        if k in d:
            d[k] = _fecha(d[k], k)
    if not parcial:
        if not d.get("numero"):
            raise ValueError("El número del contrato u orden es obligatorio.")
        if not d.get("cliente"):
            raise ValueError("El cliente del contrato es obligatorio.")
    return d


# ==============================================================================
# CONTRATOS
# ==============================================================================
def listar_contratos(db: Session, q: str | None = None, estado: str | None = None, cliente: str | None = None):
    consulta = db.query(Contrato)
    if q:
        patron = f"%{q.strip()}%"
        consulta = consulta.filter(or_(Contrato.numero.ilike(patron), Contrato.cliente.ilike(patron),
                                       Contrato.objeto.ilike(patron)))
    if estado:
        consulta = consulta.filter(Contrato.estado == estado)
    if cliente:
        consulta = consulta.filter(Contrato.cliente.ilike(f"%{cliente.strip()}%"))
    return consulta.order_by(Contrato.id.desc()).all()


def obtener_contrato(db: Session, contrato_id: int) -> Contrato:
    c = db.get(Contrato, contrato_id)
    if not c:
        raise LookupError(f"No existe el contrato #{contrato_id}.")
    return c


def crear_contrato(db: Session, datos: dict) -> Contrato:
    d = _limpiar_contrato(datos, parcial=False)
    d.setdefault("tipo", "Orden de compra")
    d["tipo"] = d["tipo"] or "Orden de compra"
    d["estado"] = d.get("estado") or "Vigente"
    proyectos_ids = datos.get("proyectos_ids") or []
    contrato = Contrato(**d)
    db.add(contrato)
    _guardar(db, contrato, f"Ya existe un contrato con el número '{d['numero']}'.")
    if proyectos_ids:
        vincular_proyectos(db, contrato.id, proyectos_ids)
    return contrato


def actualizar_contrato(db: Session, contrato_id: int, datos: dict) -> Contrato:
    contrato = obtener_contrato(db, contrato_id)
    d = _limpiar_contrato(datos, parcial=True)
    for k, v in d.items():
        if k in ("numero", "cliente", "tipo", "estado") and not v:
            continue  # campos obligatorios: no se permite vaciarlos
        setattr(contrato, k, v)
    _guardar(db, contrato, f"Ya existe un contrato con el número '{d.get('numero')}'.")
    if "proyectos_ids" in datos and datos["proyectos_ids"] is not None:
        vincular_proyectos(db, contrato.id, datos["proyectos_ids"], reemplazar=True)
    return contrato


def vincular_proyectos(db: Session, contrato_id: int, proyectos_ids: list[int], reemplazar: bool = False) -> Contrato:
    contrato = obtener_contrato(db, contrato_id)
    ids = {int(i) for i in proyectos_ids}
    if reemplazar:
        for p in list(contrato.proyectos):
            if p.id not in ids:
                p.contrato_id = None
    for pid in ids:
        _proyecto(db, pid).contrato_id = contrato.id
    db.commit()
    db.refresh(contrato)
    return contrato


def eliminar_contrato(db: Session, contrato_id: int) -> None:
    contrato = obtener_contrato(db, contrato_id)
    for p in list(contrato.proyectos):
        p.contrato_id = None
    db.delete(contrato)
    db.commit()


# ==============================================================================
# HERRAMIENTAS
# ==============================================================================
def _limpiar_herramienta(datos: dict) -> dict:
    d = {k: v for k, v in datos.items() if k in _CAMPOS_HERRAMIENTA}
    for k in ("codigo", "nombre", "marca", "modelo", "numero_serie", "ubicacion", "fuente", "observaciones"):
        if k in d:
            d[k] = _texto(d[k])
    if d.get("categoria") is not None:
        d["categoria"] = _en_lista(d["categoria"], CATEGORIAS_HERRAMIENTA, "categoria")
    if d.get("estado") is not None:
        d["estado"] = _en_lista(d["estado"], ESTADOS_HERRAMIENTA, "estado")
    for k in ("fecha_calibracion", "proxima_calibracion"):
        if k in d:
            d[k] = _fecha(d[k], k)
    if d.get("fecha_calibracion") and d.get("proxima_calibracion") and d["proxima_calibracion"] < d["fecha_calibracion"]:
        raise ValueError("La próxima calibración no puede ser anterior a la última calibración.")
    return d


def listar_herramientas(db: Session, q: str | None = None, estado: str | None = None, categoria: str | None = None):
    consulta = db.query(Herramienta)
    if q:
        patron = f"%{q.strip()}%"
        consulta = consulta.filter(or_(Herramienta.nombre.ilike(patron), Herramienta.codigo.ilike(patron),
                                       Herramienta.marca.ilike(patron), Herramienta.modelo.ilike(patron),
                                       Herramienta.numero_serie.ilike(patron)))
    if estado:
        consulta = consulta.filter(Herramienta.estado == estado)
    if categoria:
        consulta = consulta.filter(Herramienta.categoria == categoria)
    return consulta.order_by(Herramienta.codigo).all()


def obtener_herramienta(db: Session, herramienta_id: int) -> Herramienta:
    h = db.get(Herramienta, herramienta_id)
    if not h:
        raise LookupError(f"No existe la herramienta #{herramienta_id}.")
    return h


def crear_herramienta(db: Session, datos: dict) -> Herramienta:
    d = _limpiar_herramienta(datos)
    if not d.get("nombre"):
        raise ValueError("El nombre de la herramienta es obligatorio.")
    if d.get("estado") == "Asignada":
        raise ValueError("Una herramienta nueva no puede crearse como 'Asignada': regístrela y luego asígnela a un proyecto.")
    d["codigo"] = d.get("codigo") or _siguiente_codigo(db, Herramienta, "HER")
    d["categoria"] = d.get("categoria") or "Medición"
    d["estado"] = d.get("estado") or "Disponible"
    h = Herramienta(**d)
    db.add(h)
    return _guardar(db, h, f"Ya existe una herramienta con el código '{d['codigo']}'.")


def actualizar_herramienta(db: Session, herramienta_id: int, datos: dict) -> Herramienta:
    h = obtener_herramienta(db, herramienta_id)
    d = _limpiar_herramienta(datos)
    nuevo_estado = d.get("estado")
    activa = h.asignacion_activa()
    if nuevo_estado and nuevo_estado != h.estado:
        if nuevo_estado == "Asignada" and not activa:
            raise ValueError("Para marcarla como 'Asignada' use la opción de asignar a un proyecto.")
        if activa and nuevo_estado != "Asignada":
            raise ValueError("La herramienta está asignada a un proyecto: registre primero su devolución.")
    for k, v in d.items():
        if k in ("codigo", "nombre", "categoria", "estado") and not v:
            continue
        setattr(h, k, v)
    return _guardar(db, h, f"Ya existe una herramienta con el código '{d.get('codigo')}'.")


def eliminar_herramienta(db: Session, herramienta_id: int) -> None:
    h = obtener_herramienta(db, herramienta_id)
    if h.asignacion_activa():
        raise ValueError("No se puede eliminar una herramienta que está asignada a un proyecto.")
    db.delete(h)
    db.commit()


def asignar_herramienta(db: Session, herramienta_id: int, proyecto_id: int, responsable: str | None = None,
                        fecha_salida=None, observaciones: str | None = None) -> AsignacionHerramienta:
    h = obtener_herramienta(db, herramienta_id)
    proyecto = _proyecto(db, proyecto_id)
    if h.asignacion_activa():
        actual = h.asignacion_activa()
        raise ValueError(f"La herramienta ya está asignada al proyecto #{actual.proyecto_id}.")
    if h.estado in ("En mantenimiento", "Fuera de servicio"):
        raise ValueError(f"La herramienta está '{h.estado}' y no puede asignarse.")
    if h.proxima_calibracion and h.proxima_calibracion < date.today():
        raise ValueError("La herramienta tiene la calibración vencida; actualice su calibración antes de asignarla.")
    a = AsignacionHerramienta(herramienta_id=h.id, proyecto_id=proyecto.id, responsable=_texto(responsable),
                              fecha_salida=_fecha(fecha_salida, "fecha_salida") or date.today(),
                              observaciones=_texto(observaciones))
    h.estado = "Asignada"
    db.add(a)
    return _guardar(db, a, "No se pudo registrar la asignación.")


def devolver_herramienta(db: Session, herramienta_id: int, fecha_retorno=None, estado_final: str | None = None,
                         observaciones: str | None = None) -> AsignacionHerramienta:
    h = obtener_herramienta(db, herramienta_id)
    a = h.asignacion_activa()
    if not a:
        raise ValueError("La herramienta no tiene una asignación activa.")
    a.fecha_retorno = _fecha(fecha_retorno, "fecha_retorno") or date.today()
    if a.fecha_retorno < a.fecha_salida:
        raise ValueError("La fecha de retorno no puede ser anterior a la fecha de salida.")
    if observaciones:
        a.observaciones = ((a.observaciones or "") + " | Retorno: " + observaciones.strip()).strip(" |")
    estado = _en_lista(estado_final, ESTADOS_HERRAMIENTA, "estado_final") if estado_final else "Disponible"
    if estado == "Asignada":
        raise ValueError("El estado al devolver no puede ser 'Asignada'.")
    h.estado = estado
    return _guardar(db, a, "No se pudo registrar la devolución.")


def historial_asignaciones(db: Session, herramienta_id: int | None = None, proyecto_id: int | None = None):
    consulta = db.query(AsignacionHerramienta)
    if herramienta_id:
        consulta = consulta.filter(AsignacionHerramienta.herramienta_id == herramienta_id)
    if proyecto_id:
        consulta = consulta.filter(AsignacionHerramienta.proyecto_id == proyecto_id)
    return consulta.order_by(AsignacionHerramienta.fecha_salida.desc(), AsignacionHerramienta.id.desc()).all()


# ==============================================================================
# INVENTARIO
# ==============================================================================
def _limpiar_item(datos: dict) -> dict:
    d = {k: v for k, v in datos.items() if k in _CAMPOS_INVENTARIO}
    for k in ("codigo", "nombre", "unidad", "ubicacion", "proveedor", "fuente", "observaciones"):
        if k in d:
            d[k] = _texto(d[k])
    if d.get("categoria") is not None:
        d["categoria"] = _en_lista(d["categoria"], CATEGORIAS_INVENTARIO, "categoria")
    if "stock_minimo" in d:
        d["stock_minimo"] = _decimal(d["stock_minimo"], "stock_minimo") or Decimal(0)
    if "costo_unitario" in d:
        d["costo_unitario"] = _decimal(d["costo_unitario"], "costo_unitario")
    return d


def listar_inventario(db: Session, q: str | None = None, categoria: str | None = None, bajo_stock: bool = False):
    consulta = db.query(ItemInventario)
    if q:
        patron = f"%{q.strip()}%"
        consulta = consulta.filter(or_(ItemInventario.nombre.ilike(patron), ItemInventario.codigo.ilike(patron),
                                       ItemInventario.proveedor.ilike(patron)))
    if categoria:
        consulta = consulta.filter(ItemInventario.categoria == categoria)
    if bajo_stock:
        consulta = consulta.filter(ItemInventario.stock_minimo > 0,
                                   ItemInventario.cantidad <= ItemInventario.stock_minimo)
    return consulta.order_by(ItemInventario.codigo).all()


def obtener_item(db: Session, item_id: int) -> ItemInventario:
    it = db.get(ItemInventario, item_id)
    if not it:
        raise LookupError(f"No existe el ítem de inventario #{item_id}.")
    return it


def crear_item(db: Session, datos: dict, responsable: str | None = None) -> ItemInventario:
    d = _limpiar_item(datos)
    if not d.get("nombre"):
        raise ValueError("El nombre del material es obligatorio.")
    cantidad_inicial = _decimal(datos.get("cantidad"), "cantidad") or Decimal(0)
    d["codigo"] = d.get("codigo") or _siguiente_codigo(db, ItemInventario, "MAT")
    d["categoria"] = d.get("categoria") or "Material"
    d["unidad"] = d.get("unidad") or "und"
    item = ItemInventario(**d, cantidad=Decimal(0))
    db.add(item)
    _guardar(db, item, f"Ya existe un material con el código '{d['codigo']}'.")
    if cantidad_inicial > 0:
        registrar_movimiento(db, item.id, "Entrada", cantidad_inicial, responsable=responsable,
                             observaciones="Saldo inicial")
        db.refresh(item)
    return item


def actualizar_item(db: Session, item_id: int, datos: dict) -> ItemInventario:
    """Actualiza los datos descriptivos. La cantidad solo cambia mediante movimientos."""
    item = obtener_item(db, item_id)
    if "cantidad" in datos and datos["cantidad"] is not None:
        raise ValueError("La cantidad no se edita directamente: registre una entrada, una salida o un ajuste.")
    for k, v in _limpiar_item(datos).items():
        if k in ("codigo", "nombre", "categoria", "unidad") and not v:
            continue
        setattr(item, k, v)
    return _guardar(db, item, f"Ya existe un material con el código '{datos.get('codigo')}'.")


def eliminar_item(db: Session, item_id: int) -> None:
    item = obtener_item(db, item_id)
    db.delete(item)
    db.commit()


def registrar_movimiento(db: Session, item_id: int, tipo: str, cantidad, proyecto_id: int | None = None,
                         responsable: str | None = None, observaciones: str | None = None) -> MovimientoInventario:
    """
    Entrada: suma al stock. Salida: resta (consumo en un proyecto) y no permite stock negativo.
    Ajuste: fija el stock al valor contado en el conteo físico.
    """
    item = obtener_item(db, item_id)
    tipo = _en_lista(tipo, TIPOS_MOVIMIENTO, "tipo")
    valor = _decimal(cantidad, "cantidad")
    if valor is None or (valor <= 0 and tipo != "Ajuste"):
        raise ValueError("La cantidad del movimiento debe ser mayor que cero.")
    if proyecto_id:
        _proyecto(db, proyecto_id)
    actual = Decimal(item.cantidad or 0)
    if tipo == "Entrada":
        item.cantidad = actual + valor
    elif tipo == "Salida":
        if valor > actual:
            raise ValueError(f"Stock insuficiente de '{item.nombre}': hay {actual.normalize()} {item.unidad} "
                             f"y se intentan retirar {valor.normalize()}.")
        item.cantidad = actual - valor
    else:
        item.cantidad = valor
    item.actualizado_en = datetime.utcnow()
    mov = MovimientoInventario(item_id=item.id, proyecto_id=int(proyecto_id) if proyecto_id else None, tipo=tipo,
                               cantidad=valor, responsable=_texto(responsable), observaciones=_texto(observaciones))
    db.add(mov)
    return _guardar(db, mov, "No se pudo registrar el movimiento.")


def listar_movimientos(db: Session, item_id: int | None = None, proyecto_id: int | None = None, limit: int = 200):
    consulta = db.query(MovimientoInventario)
    if item_id:
        consulta = consulta.filter(MovimientoInventario.item_id == item_id)
    if proyecto_id:
        consulta = consulta.filter(MovimientoInventario.proyecto_id == proyecto_id)
    return consulta.order_by(MovimientoInventario.fecha.desc(), MovimientoInventario.id.desc()).limit(limit).all()


# ==============================================================================
# VISTA INTEGRADA POR PROYECTO Y RESUMEN
# ==============================================================================
def recursos_de_proyecto(db: Session, proyecto_id: int) -> dict:
    p = _proyecto(db, proyecto_id)
    consumos = {}
    for m in p.movimientos or []:
        if m.tipo != "Salida" or not m.item:
            continue
        c = consumos.setdefault(m.item_id, {"item_id": m.item_id, "codigo": m.item.codigo, "nombre": m.item.nombre,
                                            "unidad": m.item.unidad, "cantidad": 0.0})
        c["cantidad"] += float(m.cantidad)
    return {
        "proyecto": {"id": p.id, "titulo": p.titulo, "cliente": p.cliente, "estado": p.estado},
        "contrato": p.contrato.to_dict(con_proyectos=False) if p.contrato else None,
        "herramientas": [a.to_dict() for a in sorted(p.asignaciones or [], key=lambda a: a.fecha_salida, reverse=True)],
        "materiales_consumidos": sorted(consumos.values(), key=lambda c: c["nombre"]),
    }


def resumen_gestion(db: Session) -> dict:
    def por(campo, modelo):
        return {k or "Sin dato": n for k, n in db.query(campo, func.count(modelo.id)).group_by(campo).all()}
    hoy = date.today()
    return {
        "contratos": {"total": db.query(Contrato).count(), "por_estado": por(Contrato.estado, Contrato),
                      "proyectos_con_contrato": db.query(Proyecto).filter(Proyecto.contrato_id.isnot(None)).count()},
        "herramientas": {"total": db.query(Herramienta).count(), "por_estado": por(Herramienta.estado, Herramienta),
                         "calibracion_vencida": db.query(Herramienta).filter(Herramienta.proxima_calibracion < hoy).count()},
        "inventario": {"total": db.query(ItemInventario).count(),
                       "bajo_stock": db.query(ItemInventario).filter(ItemInventario.stock_minimo > 0,
                                                                    ItemInventario.cantidad <= ItemInventario.stock_minimo).count()},
    }
