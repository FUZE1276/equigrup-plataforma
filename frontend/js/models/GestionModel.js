/**
 * EQUIGRUP MVVM - MODEL: GestionModel
 * Responsabilidad: llamadas a la API REST de los módulos de gestión
 * (contratos, herramientas e inventario). No contiene lógica de interfaz.
 */
class GestionModel {
    async _json(url, opciones = {}) {
        const res = await equiFetch(url, opciones);
        const datos = await res.json().catch(() => ({}));
        if (!res.ok) {
            throw new Error(datos.detail || datos.mensaje || `Error ${res.status} en la operación`);
        }
        return datos;
    }

    _enviar(url, metodo, cuerpo) {
        return this._json(url, {
            method: metodo,
            headers: { 'Content-Type': 'application/json' },
            body: cuerpo === undefined ? undefined : JSON.stringify(cuerpo)
        });
    }

    catalogos() { return this._json('/api/gestion/catalogos'); }
    resumen() { return this._json('/api/gestion/resumen'); }
    proyectos() { return this._json('/api/proyectos'); }

    listar(recurso, filtros = {}) {
        const qs = new URLSearchParams(Object.entries(filtros).filter(([, v]) => v !== '' && v !== null && v !== undefined));
        return this._json(`/api/${recurso}${qs.toString() ? '?' + qs : ''}`);
    }
    obtener(recurso, id) { return this._json(`/api/${recurso}/${id}`); }
    crear(recurso, datos) { return this._enviar(`/api/${recurso}`, 'POST', datos); }
    actualizar(recurso, id, datos) { return this._enviar(`/api/${recurso}/${id}`, 'PUT', datos); }
    eliminar(recurso, id) { return this._enviar(`/api/${recurso}/${id}`, 'DELETE'); }

    asignarHerramienta(id, datos) { return this._enviar(`/api/herramientas/${id}/asignar`, 'POST', datos); }
    devolverHerramienta(id, datos) { return this._enviar(`/api/herramientas/${id}/devolver`, 'POST', datos); }
    registrarMovimiento(id, datos) { return this._enviar(`/api/inventario/${id}/movimientos`, 'POST', datos); }
}
