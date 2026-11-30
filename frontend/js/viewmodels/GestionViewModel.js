/**
 * EQUIGRUP MVVM - VIEWMODEL: GestionViewModel
 * Estado y acciones de los módulos de contratos, herramientas e inventario.
 * La vista se suscribe y vuelve a dibujar cuando el estado cambia.
 */
class GestionViewModel {
    constructor(model) {
        this.model = model;
        this.listeners = [];
        this.catalogos = null;
        this.proyectos = [];
        this.datos = { contratos: [], herramientas: [], inventario: [] };
        this.filtros = { contratos: {}, herramientas: {}, inventario: {} };
        this.cargando = {};
        this.error = {};
    }

    subscribe(fn) { this.listeners.push(fn); }
    _notificar(recurso) { this.listeners.forEach(fn => fn(this, recurso)); }

    async asegurarCatalogos() {
        if (!this.catalogos) this.catalogos = await this.model.catalogos();
        if (!this.proyectos.length) {
            try { this.proyectos = await this.model.proyectos(); } catch (e) { this.proyectos = []; }
        }
    }

    async cargar(recurso) {
        this.cargando[recurso] = true;
        this.error[recurso] = null;
        this._notificar(recurso);
        try {
            await this.asegurarCatalogos();
            this.datos[recurso] = await this.model.listar(recurso, this.filtros[recurso]);
        } catch (e) {
            this.error[recurso] = e.message;
        }
        this.cargando[recurso] = false;
        this._notificar(recurso);
    }

    filtrar(recurso, filtros) {
        this.filtros[recurso] = { ...this.filtros[recurso], ...filtros };
        return this.cargar(recurso);
    }

    async guardar(recurso, id, datos) {
        const r = id ? await this.model.actualizar(recurso, id, datos) : await this.model.crear(recurso, datos);
        await this.cargar(recurso);
        return r;
    }

    async eliminar(recurso, id) {
        const r = await this.model.eliminar(recurso, id);
        await this.cargar(recurso);
        return r;
    }

    async asignar(id, datos) { const r = await this.model.asignarHerramienta(id, datos); await this.cargar('herramientas'); return r; }
    async devolver(id, datos) { const r = await this.model.devolverHerramienta(id, datos); await this.cargar('herramientas'); return r; }
    async movimiento(id, datos) { const r = await this.model.registrarMovimiento(id, datos); await this.cargar('inventario'); return r; }

    buscar(recurso, id) { return (this.datos[recurso] || []).find(x => x.id === Number(id)); }
}
