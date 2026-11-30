/**
 * EQUIGRUP MVVM - VIEW: GestionView
 * Dibuja las tablas de contratos, herramientas e inventario y maneja el
 * formulario modal compartido (crear, editar, asignar, devolver, movimientos).
 */
class GestionView {
    constructor(vm) {
        this.vm = vm;
        this.modal = document.getElementById('modalGestion');
        this.form = document.getElementById('formGestion');
        this.modalTitulo = document.getElementById('modalGestionTitulo');
        this.modalCampos = document.getElementById('modalGestionCampos');
        this.modalMsg = document.getElementById('modalGestionMsg');
        this.accionActual = null;
        this.vm.subscribe((vm, recurso) => this.render(recurso));
        if (this.form) this.form.addEventListener('submit', e => this._enviar(e));
    }

    // ---------------------------------------------------------------- utilidades
    esc(v) {
        return String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
    }
    num(v) { return v === null || v === undefined ? '—' : Number(v).toLocaleString('es-CO', { maximumFractionDigits: 3 }); }
    badge(texto, tipo = '') { return `<span class="g-badge ${tipo}">${this.esc(texto)}</span>`; }
    claseEstado(e) {
        return ({ 'Disponible': 'ok', 'Vigente': 'ok', 'En ejecución': 'info', 'Asignada': 'info', 'Ejecutado': 'muted',
                  'Liquidado': 'muted', 'Por verificar': 'warn', 'En mantenimiento': 'warn', 'Suspendido': 'warn',
                  'Fuera de servicio': 'bad' })[e] || '';
    }

    render(recurso) {
        const cont = document.getElementById(`tabla_${recurso}`);
        if (!cont) return;
        if (this.vm.cargando[recurso]) { cont.innerHTML = '<div class="loading-spinner">Cargando datos desde PostgreSQL...</div>'; return; }
        if (this.vm.error[recurso]) { cont.innerHTML = `<div class="g-vacio">⚠️ ${this.esc(this.vm.error[recurso])}</div>`; return; }
        const filas = this.vm.datos[recurso] || [];
        const contador = document.getElementById(`contador_${recurso}`);
        if (contador) contador.textContent = filas.length;
        if (!filas.length) { cont.innerHTML = '<div class="g-vacio">No hay registros que coincidan con la búsqueda.</div>'; return; }
        cont.innerHTML = ({ contratos: () => this._tablaContratos(filas), herramientas: () => this._tablaHerramientas(filas),
                            inventario: () => this._tablaInventario(filas) })[recurso]();
        this._llenarFiltros(recurso);
    }

    _llenarFiltros(recurso) {
        const c = this.vm.catalogos;
        const sel = document.getElementById(`filtroEstado_${recurso}`);
        if (!c || !sel || sel.options.length > 1) return;
        const lista = { contratos: c.estados_contrato, herramientas: c.estados_herramienta, inventario: c.categorias_inventario }[recurso];
        lista.forEach(v => sel.add(new Option(v, v)));
    }

    _tablaContratos(filas) {
        return `<table class="g-tabla"><thead><tr><th>Número</th><th>Tipo</th><th>Cliente</th><th>Estado</th>
            <th>Valor</th><th>Vigencia</th><th>Proyectos vinculados</th><th></th></tr></thead><tbody>
            ${filas.map(c => `<tr>
                <td><strong>${this.esc(c.numero)}</strong></td><td>${this.esc(c.tipo)}</td><td>${this.esc(c.cliente)}</td>
                <td>${this.badge(c.estado, this.claseEstado(c.estado))}</td>
                <td>${c.valor === null ? '—' : this.num(c.valor) + ' ' + this.esc(c.moneda)}</td>
                <td>${this.esc(c.fecha_inicio || '—')} → ${this.esc(c.fecha_fin || '—')}</td>
                <td>${c.proyectos.map(p => `<span class="g-chip" title="${this.esc(p.titulo)}">#${p.id}</span>`).join(' ') || '<span class="g-muted">Ninguno</span>'}</td>
                <td class="g-acciones">
                    <button class="btn-secondary" onclick="gestionUI.editar('contratos', ${c.id})">✏️ Editar</button>
                    <button class="btn-secondary g-peligro" onclick="gestionUI.borrar('contratos', ${c.id}, '${this.esc(c.numero)}')">🗑️</button>
                </td></tr>`).join('')}</tbody></table>`;
    }

    _tablaHerramientas(filas) {
        return `<table class="g-tabla"><thead><tr><th>Código</th><th>Herramienta</th><th>Categoría</th><th>Marca / modelo</th>
            <th>Estado</th><th>Calibración</th><th>Asignación</th><th></th></tr></thead><tbody>
            ${filas.map(h => {
                const a = h.asignacion_activa;
                return `<tr>
                <td><strong>${this.esc(h.codigo)}</strong></td><td>${this.esc(h.nombre)}${h.numero_serie ? `<br><small class="g-muted">S/N ${this.esc(h.numero_serie)}</small>` : ''}</td>
                <td>${this.esc(h.categoria)}</td><td>${this.esc([h.marca, h.modelo].filter(Boolean).join(' ') || '—')}</td>
                <td>${this.badge(h.estado, this.claseEstado(h.estado))}</td>
                <td>${h.proxima_calibracion ? (h.calibracion_vencida ? this.badge('Vencida ' + h.proxima_calibracion, 'bad') : this.esc(h.proxima_calibracion)) : '—'}</td>
                <td>${a ? `Proyecto #${a.proyecto_id}<br><small class="g-muted">${this.esc(a.responsable)} · desde ${this.esc(a.fecha_salida)}</small>` : '—'}</td>
                <td class="g-acciones">
                    ${a ? `<button class="btn-secondary" onclick="gestionUI.devolver(${h.id})">↩️ Devolver</button>`
                        : `<button class="btn-secondary" onclick="gestionUI.asignar(${h.id})">📌 Asignar</button>`}
                    <button class="btn-secondary" onclick="gestionUI.editar('herramientas', ${h.id})">✏️</button>
                    <button class="btn-secondary g-peligro" onclick="gestionUI.borrar('herramientas', ${h.id}, '${this.esc(h.codigo)}')">🗑️</button>
                </td></tr>`;
            }).join('')}</tbody></table>`;
    }

    _tablaInventario(filas) {
        return `<table class="g-tabla"><thead><tr><th>Código</th><th>Material</th><th>Categoría</th><th>Existencias</th>
            <th>Stock mínimo</th><th>Ubicación</th><th>Proveedor</th><th></th></tr></thead><tbody>
            ${filas.map(i => `<tr class="${i.bajo_stock ? 'g-fila-alerta' : ''}">
                <td><strong>${this.esc(i.codigo)}</strong></td><td>${this.esc(i.nombre)}</td><td>${this.esc(i.categoria)}</td>
                <td><strong>${this.num(i.cantidad)}</strong> ${this.esc(i.unidad)} ${i.bajo_stock ? this.badge('Bajo stock', 'bad') : ''}</td>
                <td>${this.num(i.stock_minimo)} ${this.esc(i.unidad)}</td><td>${this.esc(i.ubicacion || '—')}</td>
                <td>${this.esc(i.proveedor || '—')}</td>
                <td class="g-acciones">
                    <button class="btn-secondary" onclick="gestionUI.movimiento(${i.id})">🔄 Movimiento</button>
                    <button class="btn-secondary" onclick="gestionUI.editar('inventario', ${i.id})">✏️</button>
                    <button class="btn-secondary g-peligro" onclick="gestionUI.borrar('inventario', ${i.id}, '${this.esc(i.codigo)}')">🗑️</button>
                </td></tr>`).join('')}</tbody></table>`;
    }

    // ------------------------------------------------------- formulario modal
    _campo(c, valor) {
        const v = valor ?? c.valor ?? '';
        const id = `g_${c.nombre}`;
        const req = c.requerido ? 'required' : '';
        let control;
        if (c.tipo === 'select') {
            control = `<select id="${id}" name="${c.nombre}" ${req}>${c.vacio ? `<option value="">${c.vacio}</option>` : ''}
                ${c.opciones.map(o => { const [val, txt] = Array.isArray(o) ? o : [o, o];
                    return `<option value="${this.esc(val)}" ${String(val) === String(v) ? 'selected' : ''}>${this.esc(txt)}</option>`; }).join('')}</select>`;
        } else if (c.tipo === 'multiselect') {
            const elegidos = (v || []).map(String);
            control = `<select id="${id}" name="${c.nombre}" multiple size="6">${c.opciones.map(([val, txt]) =>
                `<option value="${val}" ${elegidos.includes(String(val)) ? 'selected' : ''}>${this.esc(txt)}</option>`).join('')}</select>
                <small class="g-muted">Use Ctrl (o Cmd) para elegir varios.</small>`;
        } else if (c.tipo === 'textarea') {
            control = `<textarea id="${id}" name="${c.nombre}" rows="3">${this.esc(v)}</textarea>`;
        } else {
            control = `<input id="${id}" name="${c.nombre}" type="${c.tipo || 'text'}" value="${this.esc(v)}" ${req}
                ${c.tipo === 'number' ? 'step="any" min="0"' : ''} ${c.max ? `maxlength="${c.max}"` : ''}>`;
        }
        return `<div class="form-group ${c.ancho ? 'g-ancho' : ''}"><label for="${id}">${this.esc(c.etiqueta)}${c.requerido ? ' *' : ''}</label>${control}</div>`;
    }

    abrirFormulario(titulo, campos, valores, alEnviar) {
        this.accionActual = { campos, alEnviar };
        this.modalTitulo.textContent = titulo;
        this.modalCampos.innerHTML = `<div class="g-form-grid">${campos.map(c => this._campo(c, valores ? valores[c.nombre] : undefined)).join('')}</div>`;
        this.modalMsg.style.display = 'none';
        this.modal.style.display = 'flex';
    }

    cerrar() { this.modal.style.display = 'none'; this.accionActual = null; }

    async _enviar(e) {
        e.preventDefault();
        if (!this.accionActual) return;
        const datos = {};
        for (const c of this.accionActual.campos) {
            const el = document.getElementById(`g_${c.nombre}`);
            if (!el) continue;
            if (c.tipo === 'multiselect') { datos[c.nombre] = [...el.selectedOptions].map(o => Number(o.value)); continue; }
            const v = el.value.trim();
            if (v === '') { if (c.enviarVacio) datos[c.nombre] = null; continue; }
            datos[c.nombre] = c.tipo === 'number' ? Number(v) : (c.entero ? Number(v) : v);
        }
        const boton = this.form.querySelector('button[type="submit"]');
        boton.disabled = true;
        try {
            const r = await this.accionActual.alEnviar(datos);
            this.cerrar();
            this.aviso(r && r.mensaje ? r.mensaje : 'Operación realizada');
        } catch (err) {
            this.modalMsg.textContent = '⚠️ ' + err.message;
            this.modalMsg.style.display = 'block';
        } finally {
            boton.disabled = false;
        }
    }

    aviso(texto) {
        const t = document.getElementById('gestionToast');
        if (!t) return;
        t.textContent = '✅ ' + texto;
        t.style.display = 'block';
        clearTimeout(this._toast);
        this._toast = setTimeout(() => { t.style.display = 'none'; }, 3500);
    }
}


/* ---------------------------------------------------------------------------
 * Controlador de la interfaz (acciones de los botones del HTML)
 * ------------------------------------------------------------------------- */
const gestionUI = (() => {
    let vm, view;

    function proyectosOpciones() { return vm.proyectos.map(p => [p.id, `#${p.id} · ${p.titulo.slice(0, 70)}`]); }

    function camposContrato() {
        const c = vm.catalogos;
        return [
            { nombre: 'numero', etiqueta: 'Número de contrato u orden', requerido: true, max: 80 },
            { nombre: 'tipo', etiqueta: 'Tipo', tipo: 'select', opciones: c.tipos_contrato, valor: 'Orden de compra' },
            { nombre: 'cliente', etiqueta: 'Cliente', requerido: true, max: 150 },
            { nombre: 'estado', etiqueta: 'Estado', tipo: 'select', opciones: c.estados_contrato, valor: 'Vigente' },
            { nombre: 'fecha_inicio', etiqueta: 'Fecha de inicio', tipo: 'date', enviarVacio: true },
            { nombre: 'fecha_fin', etiqueta: 'Fecha de terminación', tipo: 'date', enviarVacio: true },
            { nombre: 'valor', etiqueta: 'Valor', tipo: 'number', enviarVacio: true },
            { nombre: 'moneda', etiqueta: 'Moneda', tipo: 'select', opciones: ['COP', 'USD'], valor: 'COP' },
            { nombre: 'objeto', etiqueta: 'Objeto / alcance', tipo: 'textarea', ancho: true },
            { nombre: 'proyectos_ids', etiqueta: 'Proyectos que respalda', tipo: 'multiselect', opciones: proyectosOpciones(), ancho: true },
            { nombre: 'observaciones', etiqueta: 'Observaciones', tipo: 'textarea', ancho: true },
        ];
    }

    function camposHerramienta() {
        const c = vm.catalogos;
        return [
            { nombre: 'codigo', etiqueta: 'Código (vacío = automático)', max: 40 },
            { nombre: 'nombre', etiqueta: 'Nombre', requerido: true, max: 150 },
            { nombre: 'categoria', etiqueta: 'Categoría', tipo: 'select', opciones: c.categorias_herramienta, valor: 'Medición' },
            { nombre: 'estado', etiqueta: 'Estado', tipo: 'select', opciones: c.estados_herramienta.filter(e => e !== 'Asignada'), valor: 'Disponible' },
            { nombre: 'marca', etiqueta: 'Marca', max: 80 },
            { nombre: 'modelo', etiqueta: 'Modelo', max: 80 },
            { nombre: 'numero_serie', etiqueta: 'Número de serie', max: 80 },
            { nombre: 'ubicacion', etiqueta: 'Ubicación', max: 120 },
            { nombre: 'fecha_calibracion', etiqueta: 'Última calibración', tipo: 'date', enviarVacio: true },
            { nombre: 'proxima_calibracion', etiqueta: 'Próxima calibración', tipo: 'date', enviarVacio: true },
            { nombre: 'observaciones', etiqueta: 'Observaciones', tipo: 'textarea', ancho: true },
        ];
    }

    function camposItem(nuevo) {
        const c = vm.catalogos;
        const campos = [
            { nombre: 'codigo', etiqueta: 'Código (vacío = automático)', max: 40 },
            { nombre: 'nombre', etiqueta: 'Material', requerido: true, max: 150 },
            { nombre: 'categoria', etiqueta: 'Categoría', tipo: 'select', opciones: c.categorias_inventario, valor: 'Material' },
            { nombre: 'unidad', etiqueta: 'Unidad (und, kit, kg, L, m)', valor: 'und', max: 20 },
            { nombre: 'stock_minimo', etiqueta: 'Stock mínimo', tipo: 'number', valor: 0 },
            { nombre: 'ubicacion', etiqueta: 'Ubicación', max: 120 },
            { nombre: 'proveedor', etiqueta: 'Proveedor', max: 150 },
            { nombre: 'costo_unitario', etiqueta: 'Costo unitario (COP)', tipo: 'number', enviarVacio: true },
            { nombre: 'observaciones', etiqueta: 'Observaciones', tipo: 'textarea', ancho: true },
        ];
        if (nuevo) campos.splice(4, 0, { nombre: 'cantidad', etiqueta: 'Cantidad inicial', tipo: 'number', valor: 0 });
        return campos;
    }

    async function preparar() { await vm.asegurarCatalogos(); }

    return {
        init() {
            vm = new GestionViewModel(new GestionModel());
            view = new GestionView(vm);
        },
        cargar(recurso) { return vm.cargar(recurso); },
        filtrar(recurso) {
            const q = document.getElementById(`buscar_${recurso}`)?.value || '';
            const sel = document.getElementById(`filtroEstado_${recurso}`)?.value || '';
            const filtros = recurso === 'inventario' ? { q, categoria: sel, bajo_stock: document.getElementById('soloBajoStock')?.checked ? 'true' : '' }
                                                     : { q, estado: sel };
            clearTimeout(this._t);
            this._t = setTimeout(() => vm.filtrar(recurso, filtros), 250);
        },
        async nuevo(recurso) {
            await preparar();
            const def = { contratos: ['📑 Registrar contrato u orden', camposContrato()],
                          herramientas: ['🧰 Registrar herramienta', camposHerramienta()],
                          inventario: ['📦 Registrar material', camposItem(true)] }[recurso];
            view.abrirFormulario(def[0], def[1], null, datos => vm.guardar(recurso, null, datos));
        },
        async editar(recurso, id) {
            await preparar();
            const actual = vm.buscar(recurso, id);
            if (!actual) return;
            const valores = { ...actual };
            if (recurso === 'contratos') valores.proyectos_ids = (actual.proyectos || []).map(p => p.id);
            const def = { contratos: [`✏️ Editar ${actual.numero}`, camposContrato()],
                          herramientas: [`✏️ Editar ${actual.codigo}`, camposHerramienta().filter(c => !(actual.estado === 'Asignada' && c.nombre === 'estado'))],
                          inventario: [`✏️ Editar ${actual.codigo}`, camposItem(false)] }[recurso];
            view.abrirFormulario(def[0], def[1], valores, datos => vm.guardar(recurso, id, datos));
        },
        async borrar(recurso, id, nombre) {
            if (!confirm(`¿Eliminar ${nombre}? Esta acción no se puede deshacer.`)) return;
            try { const r = await vm.eliminar(recurso, id); view.aviso(r.mensaje); }
            catch (e) { alert(e.message); }
        },
        async asignar(id) {
            await preparar();
            const h = vm.buscar('herramientas', id);
            view.abrirFormulario(`📌 Asignar ${h.codigo} a un proyecto`, [
                { nombre: 'proyecto_id', etiqueta: 'Proyecto', tipo: 'select', opciones: proyectosOpciones(), requerido: true, vacio: 'Seleccione...', entero: true, ancho: true },
                { nombre: 'responsable', etiqueta: 'Responsable', max: 120 },
                { nombre: 'fecha_salida', etiqueta: 'Fecha de salida', tipo: 'date', valor: new Date().toISOString().slice(0, 10) },
                { nombre: 'observaciones', etiqueta: 'Observaciones', tipo: 'textarea', ancho: true },
            ], null, datos => vm.asignar(id, datos));
        },
        async devolver(id) {
            await preparar();
            const h = vm.buscar('herramientas', id);
            view.abrirFormulario(`↩️ Registrar devolución de ${h.codigo}`, [
                { nombre: 'fecha_retorno', etiqueta: 'Fecha de retorno', tipo: 'date', valor: new Date().toISOString().slice(0, 10) },
                { nombre: 'estado_final', etiqueta: 'Estado al regresar', tipo: 'select', opciones: vm.catalogos.estados_herramienta.filter(e => e !== 'Asignada'), valor: 'Disponible' },
                { nombre: 'observaciones', etiqueta: 'Observaciones', tipo: 'textarea', ancho: true },
            ], null, datos => vm.devolver(id, datos));
        },
        async movimiento(id) {
            await preparar();
            const it = vm.buscar('inventario', id);
            view.abrirFormulario(`🔄 Movimiento de ${it.codigo} – ${it.nombre} (${it.cantidad} ${it.unidad})`, [
                { nombre: 'tipo', etiqueta: 'Tipo de movimiento', tipo: 'select', opciones: [['Entrada', 'Entrada (compra o devolución)'], ['Salida', 'Salida (consumo en proyecto)'], ['Ajuste', 'Ajuste (conteo físico)']], valor: 'Entrada' },
                { nombre: 'cantidad', etiqueta: `Cantidad (${it.unidad})`, tipo: 'number', requerido: true },
                { nombre: 'proyecto_id', etiqueta: 'Proyecto (para salidas)', tipo: 'select', opciones: proyectosOpciones(), vacio: 'Ninguno', entero: true, ancho: true },
                { nombre: 'responsable', etiqueta: 'Responsable', max: 120 },
                { nombre: 'observaciones', etiqueta: 'Observaciones', tipo: 'textarea', ancho: true },
            ], null, datos => vm.movimiento(id, datos));
        },
        cerrar() { view.cerrar(); },
    };
})();

document.addEventListener('DOMContentLoaded', () => gestionUI.init());
