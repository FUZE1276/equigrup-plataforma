"""
Endpoints REST de los módulos de gestión empresarial: contratos, herramientas e
inventario. Todos exigen una sesión de administrador válida, porque se trata de
información interna de Equigrup.
"""
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import gestion as g


# ------------------------------------------------------------------------------
# Esquemas de entrada (validación con Pydantic)
# ------------------------------------------------------------------------------
class ContratoIn(BaseModel):
    numero: Optional[str] = Field(None, max_length=80)
    tipo: Optional[str] = Field(None, max_length=40)
    cliente: Optional[str] = Field(None, max_length=150)
    objeto: Optional[str] = None
    fecha_inicio: Optional[date] = None
    fecha_fin: Optional[date] = None
    valor: Optional[float] = Field(None, ge=0)
    moneda: Optional[str] = Field(None, max_length=3)
    estado: Optional[str] = Field(None, max_length=30)
    documento_url: Optional[str] = Field(None, max_length=500)
    observaciones: Optional[str] = None
    proyectos_ids: Optional[list[int]] = None


class VinculoProyectosIn(BaseModel):
    proyectos_ids: list[int]
    reemplazar: bool = False


class HerramientaIn(BaseModel):
    codigo: Optional[str] = Field(None, max_length=40)
    nombre: Optional[str] = Field(None, max_length=150)
    categoria: Optional[str] = Field(None, max_length=60)
    marca: Optional[str] = Field(None, max_length=80)
    modelo: Optional[str] = Field(None, max_length=80)
    numero_serie: Optional[str] = Field(None, max_length=80)
    estado: Optional[str] = Field(None, max_length=30)
    ubicacion: Optional[str] = Field(None, max_length=120)
    fecha_calibracion: Optional[date] = None
    proxima_calibracion: Optional[date] = None
    fuente: Optional[str] = Field(None, max_length=250)
    observaciones: Optional[str] = None


class AsignacionIn(BaseModel):
    proyecto_id: int
    responsable: Optional[str] = Field(None, max_length=120)
    fecha_salida: Optional[date] = None
    observaciones: Optional[str] = None


class DevolucionIn(BaseModel):
    fecha_retorno: Optional[date] = None
    estado_final: Optional[str] = None
    observaciones: Optional[str] = None


class ItemIn(BaseModel):
    codigo: Optional[str] = Field(None, max_length=40)
    nombre: Optional[str] = Field(None, max_length=150)
    categoria: Optional[str] = Field(None, max_length=60)
    unidad: Optional[str] = Field(None, max_length=20)
    cantidad: Optional[float] = Field(None, ge=0)
    stock_minimo: Optional[float] = Field(None, ge=0)
    ubicacion: Optional[str] = Field(None, max_length=120)
    proveedor: Optional[str] = Field(None, max_length=150)
    costo_unitario: Optional[float] = Field(None, ge=0)
    fuente: Optional[str] = Field(None, max_length=250)
    observaciones: Optional[str] = None


class MovimientoIn(BaseModel):
    tipo: str
    cantidad: float = Field(..., ge=0)
    proyecto_id: Optional[int] = None
    responsable: Optional[str] = Field(None, max_length=120)
    observaciones: Optional[str] = None


def _ejecutar(funcion, *args, **kwargs):
    """Traduce los errores de negocio a respuestas HTTP comprensibles."""
    try:
        return funcion(*args, **kwargs)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        detalle = str(e)
        raise HTTPException(status_code=409 if "Ya existe" in detalle else 400, detail=detalle)


def crear_router(usuario_actual, get_db) -> APIRouter:
    router = APIRouter(prefix="/api", tags=["Gestión empresarial"], dependencies=[Depends(usuario_actual)])

    def _nombre(usuario) -> str:
        return getattr(usuario, "nombre_completo", None) or getattr(usuario, "username", None) or "Administrador"

    # ------------------------------ Catálogos ------------------------------
    @router.get("/gestion/catalogos")
    def catalogos():
        return {
            "estados_contrato": g.ESTADOS_CONTRATO, "tipos_contrato": g.TIPOS_CONTRATO,
            "estados_herramienta": g.ESTADOS_HERRAMIENTA, "categorias_herramienta": g.CATEGORIAS_HERRAMIENTA,
            "categorias_inventario": g.CATEGORIAS_INVENTARIO, "tipos_movimiento": g.TIPOS_MOVIMIENTO,
        }

    @router.get("/gestion/resumen")
    def resumen(db: Session = Depends(get_db)):
        return g.resumen_gestion(db)

    # ------------------------------ Contratos ------------------------------
    @router.get("/contratos")
    def listar_contratos(q: Optional[str] = None, estado: Optional[str] = None, cliente: Optional[str] = None,
                         db: Session = Depends(get_db)):
        return [c.to_dict() for c in g.listar_contratos(db, q, estado, cliente)]

    @router.get("/contratos/{contrato_id}")
    def ver_contrato(contrato_id: int, db: Session = Depends(get_db)):
        return _ejecutar(g.obtener_contrato, db, contrato_id).to_dict()

    @router.post("/contratos", status_code=201)
    def crear_contrato(datos: ContratoIn, db: Session = Depends(get_db)):
        c = _ejecutar(g.crear_contrato, db, datos.model_dump(exclude_unset=True))
        return {"mensaje": "Contrato registrado", "contrato": c.to_dict()}

    @router.put("/contratos/{contrato_id}")
    def actualizar_contrato(contrato_id: int, datos: ContratoIn, db: Session = Depends(get_db)):
        c = _ejecutar(g.actualizar_contrato, db, contrato_id, datos.model_dump(exclude_unset=True))
        return {"mensaje": "Contrato actualizado", "contrato": c.to_dict()}

    @router.post("/contratos/{contrato_id}/proyectos")
    def vincular_proyectos(contrato_id: int, datos: VinculoProyectosIn, db: Session = Depends(get_db)):
        c = _ejecutar(g.vincular_proyectos, db, contrato_id, datos.proyectos_ids, datos.reemplazar)
        return {"mensaje": "Proyectos vinculados al contrato", "contrato": c.to_dict()}

    @router.delete("/contratos/{contrato_id}")
    def eliminar_contrato(contrato_id: int, db: Session = Depends(get_db)):
        _ejecutar(g.eliminar_contrato, db, contrato_id)
        return {"mensaje": "Contrato eliminado; sus proyectos quedaron sin contrato asociado"}

    # ----------------------------- Herramientas ----------------------------
    @router.get("/herramientas")
    def listar_herramientas(q: Optional[str] = None, estado: Optional[str] = None, categoria: Optional[str] = None,
                            db: Session = Depends(get_db)):
        return [h.to_dict() for h in g.listar_herramientas(db, q, estado, categoria)]

    @router.get("/herramientas/{herramienta_id}")
    def ver_herramienta(herramienta_id: int, db: Session = Depends(get_db)):
        h = _ejecutar(g.obtener_herramienta, db, herramienta_id)
        datos = h.to_dict()
        datos["historial"] = [a.to_dict() for a in g.historial_asignaciones(db, herramienta_id=h.id)]
        return datos

    @router.post("/herramientas", status_code=201)
    def crear_herramienta(datos: HerramientaIn, db: Session = Depends(get_db)):
        h = _ejecutar(g.crear_herramienta, db, datos.model_dump(exclude_unset=True))
        return {"mensaje": "Herramienta registrada", "herramienta": h.to_dict()}

    @router.put("/herramientas/{herramienta_id}")
    def actualizar_herramienta(herramienta_id: int, datos: HerramientaIn, db: Session = Depends(get_db)):
        h = _ejecutar(g.actualizar_herramienta, db, herramienta_id, datos.model_dump(exclude_unset=True))
        return {"mensaje": "Herramienta actualizada", "herramienta": h.to_dict()}

    @router.delete("/herramientas/{herramienta_id}")
    def eliminar_herramienta(herramienta_id: int, db: Session = Depends(get_db)):
        _ejecutar(g.eliminar_herramienta, db, herramienta_id)
        return {"mensaje": "Herramienta eliminada"}

    @router.post("/herramientas/{herramienta_id}/asignar", status_code=201)
    def asignar(herramienta_id: int, datos: AsignacionIn, db: Session = Depends(get_db),
                usuario=Depends(usuario_actual)):
        a = _ejecutar(g.asignar_herramienta, db, herramienta_id, datos.proyecto_id,
                      datos.responsable or _nombre(usuario), datos.fecha_salida, datos.observaciones)
        return {"mensaje": "Herramienta asignada al proyecto", "asignacion": a.to_dict()}

    @router.post("/herramientas/{herramienta_id}/devolver")
    def devolver(herramienta_id: int, datos: DevolucionIn, db: Session = Depends(get_db)):
        a = _ejecutar(g.devolver_herramienta, db, herramienta_id, datos.fecha_retorno, datos.estado_final,
                      datos.observaciones)
        return {"mensaje": "Devolución registrada", "asignacion": a.to_dict()}

    @router.get("/asignaciones")
    def listar_asignaciones(herramienta_id: Optional[int] = None, proyecto_id: Optional[int] = None,
                            db: Session = Depends(get_db)):
        return [a.to_dict() for a in g.historial_asignaciones(db, herramienta_id, proyecto_id)]

    # ------------------------------ Inventario -----------------------------
    @router.get("/inventario")
    def listar_inventario(q: Optional[str] = None, categoria: Optional[str] = None,
                          bajo_stock: bool = Query(False), db: Session = Depends(get_db)):
        return [i.to_dict() for i in g.listar_inventario(db, q, categoria, bajo_stock)]

    @router.get("/inventario/{item_id}")
    def ver_item(item_id: int, db: Session = Depends(get_db)):
        item = _ejecutar(g.obtener_item, db, item_id)
        datos = item.to_dict()
        datos["movimientos"] = [m.to_dict() for m in g.listar_movimientos(db, item_id=item.id, limit=50)]
        return datos

    @router.post("/inventario", status_code=201)
    def crear_item(datos: ItemIn, db: Session = Depends(get_db), usuario=Depends(usuario_actual)):
        item = _ejecutar(g.crear_item, db, datos.model_dump(exclude_unset=True), _nombre(usuario))
        return {"mensaje": "Material registrado en el inventario", "item": item.to_dict()}

    @router.put("/inventario/{item_id}")
    def actualizar_item(item_id: int, datos: ItemIn, db: Session = Depends(get_db)):
        item = _ejecutar(g.actualizar_item, db, item_id, datos.model_dump(exclude_unset=True))
        return {"mensaje": "Material actualizado", "item": item.to_dict()}

    @router.delete("/inventario/{item_id}")
    def eliminar_item(item_id: int, db: Session = Depends(get_db)):
        _ejecutar(g.eliminar_item, db, item_id)
        return {"mensaje": "Material eliminado del inventario"}

    @router.post("/inventario/{item_id}/movimientos", status_code=201)
    def registrar_movimiento(item_id: int, datos: MovimientoIn, db: Session = Depends(get_db),
                             usuario=Depends(usuario_actual)):
        m = _ejecutar(g.registrar_movimiento, db, item_id, datos.tipo, datos.cantidad, datos.proyecto_id,
                      datos.responsable or _nombre(usuario), datos.observaciones)
        return {"mensaje": "Movimiento registrado", "movimiento": m.to_dict(),
                "item": g.obtener_item(db, item_id).to_dict()}

    @router.get("/movimientos")
    def listar_movimientos(item_id: Optional[int] = None, proyecto_id: Optional[int] = None,
                           db: Session = Depends(get_db)):
        return [m.to_dict() for m in g.listar_movimientos(db, item_id, proyecto_id)]

    # ------------------------- Vista integrada ------------------------------
    @router.get("/proyectos/{proyecto_id}/recursos")
    def recursos_proyecto(proyecto_id: int, db: Session = Depends(get_db)):
        return _ejecutar(g.recursos_de_proyecto, db, proyecto_id)

    return router
