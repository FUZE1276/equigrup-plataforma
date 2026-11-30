/**
 * ==============================================================================
 * EQUIGRUP - GESTOR DE OPERACIONES & ASISTENTE INTELIGENTE
 * ARQUITECTURA MVVM (Model - View - ViewModel)
 * ==============================================================================
 * 
 * ESTRUCTURA DEL SISTEMA:
 * 1. MODEL (M):
 *    - AuthModel: Gestión de sesiones, login, y recuperación de contraseñas por OTP.
 *    - ProjectModel: Comunicación REST con la base de datos de proyectos (/api/proyectos).
 *    - ChatModel: Conexión con el agente de IA y motor RAG (/chat).
 *    - BlogModel: Gestión de publicaciones y banner web hero (/api/blog).
 * 
 * 2. VIEWMODEL (VM):
 *    - AuthViewModel: Estado observable de autenticación y seguridad.
 *    - ProjectsViewModel: Estado reactivo de proyectos, filtros y operaciones CRUD.
 *    - ChatViewModel: Estado de la conversación, procesamiento Markdown y documentos.
 *    - BlogViewModel: Estado del feed de noticias y banner destacado.
 * 
 * 3. VIEW (V):
 *    - index.html + styles.css: Interfaz gráfica desacoplada.
 *    - AppView: Controlador de renderizado y enlace con el DOM.
 * ==============================================================================
 */

// --- 1. INSTANCIACIÓN DE COMPONENTES MVVM ---
const authModel = new AuthModel();
const projectModel = new ProjectModel();
const chatModel = new ChatModel();
const blogModel = new BlogModel();

const authViewModel = new AuthViewModel(authModel);
const projectsViewModel = new ProjectsViewModel(projectModel);
const chatViewModel = new ChatViewModel(chatModel);
const blogViewModel = new BlogViewModel(blogModel, projectModel);

const appView = new AppView(authViewModel, projectsViewModel, chatViewModel, blogViewModel);

// Exposición pública del espacio de nombres MVVM para inspección y sustentación
window.EquiMVVM = {
    Models: {
        Auth: authModel,
        Project: projectModel,
        Chat: chatModel,
        Blog: blogModel
    },
    ViewModels: {
        Auth: authViewModel,
        Projects: projectsViewModel,
        Chat: chatViewModel,
        Blog: blogViewModel
    },
    View: appView
};

// Indicador real del estado del sistema (barra lateral): consulta /api/estado
async function actualizarEstadoSistema() {
    const dot = document.getElementById('estadoSistemaDot');
    const texto = document.getElementById('estadoSistemaTexto');
    const desc = document.getElementById('estadoSistemaDesc');
    if (!texto || !desc || !authViewModel.isAuthenticated) return;

    const pintar = (color, titulo, detalle) => {
        if (dot) { dot.style.background = color; dot.style.boxShadow = `0 0 8px ${color}`; }
        texto.style.color = color;
        texto.textContent = titulo;
        desc.textContent = detalle;
    };

    try {
        const res = await equiFetch('/api/estado');
        if (!res.ok) return;
        const estado = await res.json();
        const total = estado.proyectos ? estado.proyectos.total : 0;
        const ia = estado.ollama || {};
        if (ia.disponible && ia.modelo_descargado) {
            pintar('#10b981', 'Equi Conectado', `IA activa (${ia.modelo}) · ${total} proyectos`);
        } else if (ia.disponible) {
            pintar('#f59e0b', 'Modelo de IA pendiente', `Ejecuta: ollama pull ${ia.modelo}`);
        } else {
            pintar('#f59e0b', 'Modo sin IA', `Ollama no responde · ${total} proyectos en BD`);
        }
    } catch (e) {
        pintar('#ef4444', 'Servidor sin conexión', 'No se pudo consultar el estado');
    }
}

let _estadoSesionPrevio = false;
authViewModel.subscribe(vm => {
    if (vm.isAuthenticated && !_estadoSesionPrevio) actualizarEstadoSistema();
    _estadoSesionPrevio = vm.isAuthenticated;
});
setInterval(actualizarEstadoSistema, 60000);

// --- 2. INICIALIZACIÓN DE LA APLICACIÓN ---
window.addEventListener('DOMContentLoaded', () => {
    appView.init();

    // Detección de consulta automática transferida desde el Sitio Web Institucional
    const urlParams = new URLSearchParams(window.location.search);
    const consulta = urlParams.get('consulta');
    if (consulta) {
        setTimeout(() => {
            const userInput = document.getElementById('userInput');
            if (userInput) {
                userInput.value = `¿Qué información técnica y trabajos tenemos registrados sobre "${consulta}"?`;
                const form = document.getElementById('chatForm');
                if (form && authViewModel.isAuthenticated) {
                    form.requestSubmit();
                } else {
                    userInput.focus();
                }
            }
        }, 700);
    }
});

// --- 3. PROXIES DE CONTROLADORES Y ENLACE DE EVENTOS (VIEW-MODEL BINDINGS) ---

// A. NAVEGACIÓN Y VISTAS
function cambiarVista(vista) {
    appView.switchMainView(vista);
}

// B. AUTENTICACIÓN Y SEGURIDAD
function verificarEstadoAutenticacion() {
    authViewModel.init();
}

function mostrarVistaAuth(vista) {
    authViewModel.switchView(vista);
}

function togglePasswordVisibility(inputId, btn) {
    const input = document.getElementById(inputId);
    if (!input) return;
    if (input.type === 'password') {
        input.type = 'text';
        if (btn) btn.textContent = '🙈';
    } else {
        input.type = 'password';
        if (btn) btn.textContent = '👁️';
    }
}

async function ejecutarLogin(event) {
    event.preventDefault();
    const btn = document.getElementById('btnLoginSubmit');
    const msgBox = document.getElementById('authLoginMsg');
    const usuario = document.getElementById('loginUsuario').value.trim();
    const password = document.getElementById('loginPassword').value;
    const chkRecordar = document.getElementById('loginRecordar');
    const recordar = chkRecordar ? chkRecordar.checked : true;

    if (!usuario || !password) return;

    btn.disabled = true;
    btn.innerHTML = '<span>⏳</span> Verificando credenciales...';
    if (msgBox) msgBox.style.display = 'none';

    try {
        const data = await authViewModel.login(usuario, password, recordar);

        if (msgBox) {
            msgBox.className = 'auth-msg-box auth-msg-success';
            msgBox.textContent = `✅ ${data.mensaje || 'Acceso concedido. Entrando al sistema...'}`;
            msgBox.style.display = 'block';
        }

        const passInput = document.getElementById('loginPassword');
        if (passInput) passInput.value = '';

        setTimeout(() => {
            if (msgBox) msgBox.style.display = 'none';
            const userInput = document.getElementById('userInput');
            if (userInput) userInput.focus();
        }, 500);

    } catch (error) {
        if (msgBox) {
            msgBox.className = 'auth-msg-box auth-msg-error';
            msgBox.textContent = `❌ ${error.message}`;
            msgBox.style.display = 'block';
        }
    } finally {
        btn.disabled = false;
        btn.innerHTML = '<span>🚀</span> Iniciar Sesión';
    }
}

async function solicitarCodigoRecuperacion(event) {
    event.preventDefault();
    const btn = document.getElementById('btnRecuperarSubmit');
    const msgBox = document.getElementById('authRecuperarMsg');
    const identificador = document.getElementById('recuperarIdentificador').value.trim();

    if (!identificador) return;

    btn.disabled = true;
    btn.innerHTML = '<span>⏳</span> Enviando código de seguridad...';
    if (msgBox) msgBox.style.display = 'none';

    try {
        const data = await authViewModel.requestOtp(identificador);

        // Al servidor se reenvía el identificador escrito; en pantalla solo se muestra el correo enmascarado
        document.getElementById('resetEmailHidden').value = data.identificador || identificador;
        const lbl = document.getElementById('correoDestinoLabel');
        if (lbl) lbl.textContent = data.email || 'tu correo registrado';

        const msgCambiar = document.getElementById('authCambiarMsg');
        if (msgCambiar) {
            msgCambiar.className = 'auth-msg-box auth-msg-info';
            let devNotice = data.codigo_dev ? `<br><small style="margin-top: 4px; display: block; color: #f59e0b;">(Modo Local: Código <strong>${appView.escaparHTML(data.codigo_dev)}</strong>)</small>` : '';
            msgCambiar.innerHTML = `📨 ${appView.escaparHTML(data.mensaje)}${devNotice}`;
            msgCambiar.style.display = 'block';
        }

    } catch (error) {
        if (msgBox) {
            msgBox.className = 'auth-msg-box auth-msg-error';
            msgBox.textContent = `❌ ${error.message}`;
            msgBox.style.display = 'block';
        }
    } finally {
        btn.disabled = false;
        btn.innerHTML = '<span>📨</span> Enviar Código de Verificación';
    }
}

async function guardarNuevaPassword(event) {
    event.preventDefault();
    const btn = document.getElementById('btnCambiarPassSubmit');
    const msgBox = document.getElementById('authCambiarMsg');
    const email = document.getElementById('resetEmailHidden').value;
    const codigo = document.getElementById('resetCodigoOtp').value.trim();
    const nuevaPass = document.getElementById('resetNuevaPassword').value;
    const confirmarPass = document.getElementById('resetConfirmarPassword').value;

    btn.disabled = true;
    btn.innerHTML = '<span>⏳</span> Actualizando contraseña...';

    try {
        const data = await authViewModel.resetPassword(email, codigo, nuevaPass, confirmarPass);

        if (msgBox) {
            msgBox.className = 'auth-msg-box auth-msg-success';
            msgBox.textContent = '✅ ¡Contraseña actualizada exitosamente! Redirigiendo al login...';
            msgBox.style.display = 'block';
        }

        setTimeout(() => {
            authViewModel.switchView('login');
            const loginUser = document.getElementById('loginUsuario');
            if (loginUser) loginUser.value = email;
            const loginPass = document.getElementById('loginPassword');
            if (loginPass) {
                loginPass.value = '';
                loginPass.focus();
            }
            const formCambiar = document.getElementById('formCambiarPassword');
            if (formCambiar) formCambiar.reset();
            const msgLogin = document.getElementById('authLoginMsg');
            if (msgLogin) {
                msgLogin.className = 'auth-msg-box auth-msg-success';
                msgLogin.textContent = '✅ Contraseña actualizada. Ingresa con tu nueva clave.';
                msgLogin.style.display = 'block';
            }
        }, 1500);

    } catch (error) {
        if (msgBox) {
            msgBox.className = 'auth-msg-box auth-msg-error';
            msgBox.textContent = `❌ ${error.message}`;
            msgBox.style.display = 'block';
        }
    } finally {
        btn.disabled = false;
        btn.innerHTML = '<span>💾</span> Actualizar Contraseña e Ingresar';
    }
}

function cerrarSesion() {
    if (confirm('¿Deseas cerrar tu sesión de Equigrup?')) {
        authViewModel.logout();
    }
}

// C. CHAT CON EQUI
function handleKeyDown(event) {
    if (event.key === 'Enter' && !event.shiftKey) {
        event.preventDefault();
        document.getElementById('chatForm').requestSubmit();
    }
}

async function enviarMensajeChat(event) {
    event.preventDefault();
    const input = document.getElementById('userInput');
    const mensaje = input ? input.value.trim() : '';
    if (!mensaje) return;

    input.value = '';
    input.style.height = 'auto';

    await chatViewModel.sendMessage(mensaje);
    if (input) input.focus();
}

function consultarEquiSobreProyecto(titulo) {
    cambiarVista('chat');
    const input = document.getElementById('userInput');
    if (input) {
        input.value = `¿Qué información técnica y trabajos tenemos registrados sobre "${titulo}"?`;
        document.getElementById('chatForm').requestSubmit();
    }
}

// D. PROYECTOS Y CATÁLOGO
function cargarProyectos() {
    projectsViewModel.loadProjects();
}

function filtrarProyectos() {
    const inputBusqueda = document.getElementById('searchProyectosInput');
    const inputEstado = document.getElementById('filterEstado');
    const inputCat = document.getElementById('filterCategoria');

    projectsViewModel.setFilters(
        inputBusqueda ? inputBusqueda.value : '',
        inputEstado ? inputEstado.value : '',
        inputCat ? inputCat.value : ''
    );
}

function limpiarFiltros() {
    const inputBusqueda = document.getElementById('searchProyectosInput');
    const inputEstado = document.getElementById('filterEstado');
    const inputCat = document.getElementById('filterCategoria');
    if (inputBusqueda) inputBusqueda.value = '';
    if (inputEstado) inputEstado.value = '';
    if (inputCat) inputCat.value = '';

    projectsViewModel.clearFilters();
}

async function guardarProyecto(event) {
    event.preventDefault();
    const btn = document.getElementById('btnGuardarProyecto');
    const msgEstado = document.getElementById('msgProyectoEstado');
    btn.disabled = true;
    msgEstado.textContent = 'Guardando en la base de datos...';
    msgEstado.style.color = '#38bdf8';

    try {
        const fotoInput = document.getElementById('projFoto');
        const archivoFoto = (fotoInput && fotoInput.files.length > 0) ? fotoInput.files[0] : null;

        const datosProyecto = {
            titulo: document.getElementById('projTitulo').value,
            cliente: document.getElementById('projCliente').value,
            ubicacion: document.getElementById('projUbicacion').value,
            categoria: document.getElementById('projCategoria').value,
            estado: document.getElementById('projEstado').value,
            maquinaria: document.getElementById('projMaquinaria').value,
            descripcion: document.getElementById('projDescripcion').value
        };

        await projectsViewModel.saveProject(datosProyecto, archivoFoto);

        msgEstado.textContent = '✅ ¡Proyecto guardado exitosamente!';
        msgEstado.style.color = '#10b981';
        document.getElementById('formProyecto').reset();

        setTimeout(() => {
            msgEstado.textContent = '';
            cambiarVista('proyectos');
        }, 1000);

    } catch (error) {
        msgEstado.textContent = `❌ Error: ${error.message}`;
        msgEstado.style.color = '#ef4444';
    } finally {
        btn.disabled = false;
    }
}

let _proyectoEditandoId = null;

async function abrirModalEditarPorId(id) {
    const proyecto = projectsViewModel.getProjectById(id);
    if (!proyecto) return;

    _proyectoEditandoId = id;
    document.getElementById('editProjId').value = proyecto.id;
    document.getElementById('editProjTitulo').value = proyecto.titulo || '';
    document.getElementById('editProjCliente').value = proyecto.cliente || '';
    document.getElementById('editProjUbicacion').value = proyecto.ubicacion || '';
    document.getElementById('editProjCategoria').value = proyecto.categoria || 'Informe Técnico';
    document.getElementById('editProjEstado').value = proyecto.estado || 'Completado';
    document.getElementById('editProjMaquinaria').value = proyecto.maquinaria || '';
    document.getElementById('editProjDescripcion').value = proyecto.descripcion || '';

    // Foto Principal
    const imgPreview = document.getElementById('editProjFotoPreview');
    const sinFoto = document.getElementById('editProjSinFoto');
    const btnDelFoto = document.getElementById('btnEliminarFotoProj');
    const inputFoto = document.getElementById('editProjFotoInput');
    if (inputFoto) inputFoto.value = '';

    if (proyecto.imagen_url) {
        imgPreview.src = proyecto.imagen_url;
        imgPreview.style.display = 'block';
        if (sinFoto) sinFoto.style.display = 'none';
        if (btnDelFoto) btnDelFoto.style.display = 'inline-block';
    } else {
        if (imgPreview) imgPreview.style.display = 'none';
        if (sinFoto) sinFoto.style.display = 'block';
        if (btnDelFoto) btnDelFoto.style.display = 'none';
    }

    // Reset campos de nueva evidencia
    const inputNuevoMedia = document.getElementById('editProjNuevoMediaArchivo');
    if (inputNuevoMedia) inputNuevoMedia.value = '';
    const tituloNuevoMedia = document.getElementById('editProjNuevoMediaTitulo');
    if (tituloNuevoMedia) tituloNuevoMedia.value = '';
    const lblNuevoMedia = document.getElementById('lblEditProjNuevoMedia');
    if (lblNuevoMedia) { lblNuevoMedia.textContent = ''; lblNuevoMedia.style.display = 'none'; }

    // Cargar evidencias asociadas
    await refrescarEvidenciasProyectoModal(id);

    document.getElementById('modalEditar').style.display = 'flex';
}

async function refrescarEvidenciasProyectoModal(id) {
    const container = document.getElementById('editProjMediaList');
    const countBadge = document.getElementById('editProjMediaCount');
    if (!container) return;

    container.innerHTML = '<div style="color: #94a3b8; font-size: 12px; padding: 6px;">Cargando archivos asociados...</div>';

    try {
        const items = await projectsViewModel.loadMedia(id);
        if (countBadge) countBadge.textContent = items.length;

        if (items.length === 0) {
            container.innerHTML = '<div style="color: #64748b; font-size: 12px; font-style: italic; padding: 6px;">No hay evidencias o archivos adicionales vinculados a este proyecto aún.</div>';
            return;
        }

        container.innerHTML = '';
        items.forEach(m => {
            const row = document.createElement('div');
            row.style.cssText = 'display: flex; align-items: center; justify-content: space-between; gap: 8px; background: rgba(15, 23, 42, 0.6); padding: 6px 10px; border-radius: 6px; border: 1px solid #334155; font-size: 12px;';

            const esImg = m.tipo === 'imagen';
            const thumb = esImg
                ? `<img src="${m.archivo_url}" style="width: 32px; height: 32px; object-fit: cover; border-radius: 4px; border: 1px solid #475569;">`
                : `<span style="font-size: 20px;">📄</span>`;

            row.innerHTML = `
                <div style="display: flex; align-items: center; gap: 8px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; flex: 1;">
                    ${thumb}
                    <div style="overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">
                        <div style="font-weight: 600; color: #f1f5f9; overflow: hidden; text-overflow: ellipsis;">${appView.escaparHTML(m.titulo || 'Archivo')}</div>
                        <a href="${m.archivo_url}" target="_blank" style="color: #38bdf8; text-decoration: none; font-size: 11px;">Abrir archivo ↗</a>
                    </div>
                </div>
                <button type="button" class="btn-act btn-del" onclick="eliminarMediaDeProyecto(${m.id}, ${id})" style="padding: 4px 8px; font-size: 11px;" title="Eliminar este archivo">
                    🗑️
                </button>
            `;
            container.appendChild(row);
        });
    } catch (e) {
        container.innerHTML = `<div style="color: #ef4444; font-size: 12px;">Error al cargar evidencias: ${e.message}</div>`;
    }
}

async function quitarFotoProyectoModal() {
    if (!_proyectoEditandoId) return;
    if (!confirm('¿Deseas quitar la imagen principal de este proyecto?')) return;

    try {
        await projectsViewModel.deleteProjectImage(_proyectoEditandoId);
        const imgPreview = document.getElementById('editProjFotoPreview');
        const sinFoto = document.getElementById('editProjSinFoto');
        const btnDelFoto = document.getElementById('btnEliminarFotoProj');
        if (imgPreview) imgPreview.style.display = 'none';
        if (sinFoto) sinFoto.style.display = 'block';
        if (btnDelFoto) btnDelFoto.style.display = 'none';
    } catch (e) {
        alert('Error al quitar foto: ' + e.message);
    }
}

async function manejarSeleccionFotoProyecto(input) {
    if (!_proyectoEditandoId || !input.files || !input.files[0]) return;
    const file = input.files[0];

    try {
        await projectsViewModel.updateProjectImage(_proyectoEditandoId, file);
        const proyecto = projectsViewModel.getProjectById(_proyectoEditandoId);
        const imgPreview = document.getElementById('editProjFotoPreview');
        const sinFoto = document.getElementById('editProjSinFoto');
        const btnDelFoto = document.getElementById('btnEliminarFotoProj');

        if (proyecto && proyecto.imagen_url && imgPreview) {
            imgPreview.src = proyecto.imagen_url + '?t=' + Date.now();
            imgPreview.style.display = 'block';
            if (sinFoto) sinFoto.style.display = 'none';
            if (btnDelFoto) btnDelFoto.style.display = 'inline-block';
        }
    } catch (e) {
        alert('Error al subir nueva imagen principal: ' + e.message);
    }
}

function manejarSeleccionNuevoMedia(input) {
    const lbl = document.getElementById('lblEditProjNuevoMedia');
    if (input.files && input.files[0] && lbl) {
        lbl.textContent = `📎 Seleccionado: ${input.files[0].name} (${(input.files[0].size / 1024).toFixed(1)} KB)`;
        lbl.style.display = 'block';
    }
}

async function subirEvidenciaDesdeModalProyecto() {
    if (!_proyectoEditandoId) return;
    const inputArchivo = document.getElementById('editProjNuevoMediaArchivo');
    const inputTitulo = document.getElementById('editProjNuevoMediaTitulo');
    const btn = document.getElementById('btnSubirNuevoMediaProj');

    if (!inputArchivo || !inputArchivo.files || !inputArchivo.files[0]) {
        alert('Por favor selecciona primero un archivo (imagen o PDF) para adjuntar.');
        return;
    }

    const file = inputArchivo.files[0];
    const titulo = inputTitulo.value.trim() || file.name;

    btn.disabled = true;
    btn.textContent = '⏳ Subiendo...';

    try {
        await projectsViewModel.addProjectMedia(_proyectoEditandoId, file, titulo);
        inputArchivo.value = '';
        inputTitulo.value = '';
        const lbl = document.getElementById('lblEditProjNuevoMedia');
        if (lbl) { lbl.textContent = ''; lbl.style.display = 'none'; }
        await refrescarEvidenciasProyectoModal(_proyectoEditandoId);
        await cargarGaleriaMultimedia();
    } catch (e) {
        alert('Error al adjuntar archivo: ' + e.message);
    } finally {
        btn.disabled = false;
        btn.textContent = '📤 Adjuntar';
    }
}

async function eliminarMediaDeProyecto(mediaId, projId) {
    if (!confirm('¿Eliminar este archivo / evidencia del proyecto?')) return;
    try {
        await projectsViewModel.deleteMedia(mediaId);
        await refrescarEvidenciasProyectoModal(projId);
        await cargarGaleriaMultimedia();
    } catch (e) {
        alert('Error al eliminar archivo: ' + e.message);
    }
}

function cerrarModalEditar() {
    document.getElementById('modalEditar').style.display = 'none';
    _proyectoEditandoId = null;
}

async function guardarEdicionProyecto(event) {
    event.preventDefault();
    const id = document.getElementById('editProjId').value;
    const datos = {
        titulo: document.getElementById('editProjTitulo').value.trim(),
        cliente: document.getElementById('editProjCliente').value.trim(),
        ubicacion: document.getElementById('editProjUbicacion').value.trim(),
        categoria: document.getElementById('editProjCategoria').value,
        estado: document.getElementById('editProjEstado').value,
        maquinaria: document.getElementById('editProjMaquinaria').value.trim(),
        descripcion: document.getElementById('editProjDescripcion').value.trim()
    };

    try {
        await projectsViewModel.updateProject(id, datos);
        cerrarModalEditar();
    } catch (e) {
        alert('Error al actualizar: ' + e.message);
    }
}

async function eliminarProyecto(id, titulo) {
    if (!confirm(`¿Eliminar el proyecto:\n"${titulo}"?\n\n⚠️ NOTA: Al eliminar este proyecto, también se retirarán de inmediato las publicaciones del blog asociadas y el banner en la página web.`)) {
        return;
    }

    try {
        await projectsViewModel.deleteProject(id);
        await blogViewModel.loadPosts();
        await blogViewModel.loadProjectOptions();
        await cargarGaleriaMultimedia();
    } catch (e) {
        alert('Error al eliminar: ' + e.message);
    }
}

function mostrarAvisoSinDoc(titulo, id) {
    if (confirm(`ℹ️ El proyecto "${titulo}" está registrado en la base de datos de Equigrup, pero aún no tiene un archivo PDF o informe digital adjunto en el servidor.\n\n¿Deseas ir al módulo "Subir Multimedia" para adjuntarle un archivo o fotografía?`)) {
        cambiarVista('multimedia');
        const select = document.getElementById('mediaProyectoSelect');
        if (select) select.value = id;
    }
}

// E. MULTIMEDIA
async function subirMultimedia(event) {
    event.preventDefault();
    const btn = document.getElementById('btnSubirMedia');
    const msgEstado = document.getElementById('msgMediaEstado');
    const archivoInput = document.getElementById('mediaArchivo');
    const proyectoId = document.getElementById('mediaProyectoSelect').value;
    const titulo = document.getElementById('mediaTitulo').value.trim();

    if (!archivoInput.files.length) return;

    btn.disabled = true;
    msgEstado.textContent = 'Subiendo archivo...';
    msgEstado.style.color = '#38bdf8';

    try {
        const formData = new FormData();
        formData.append('archivo', archivoInput.files[0]);
        formData.append('titulo', titulo);
        if (proyectoId) formData.append('proyecto_id', proyectoId);

        await projectModel.subirArchivo(formData);

        msgEstado.textContent = '✅ ¡Archivo subido correctamente!';
        msgEstado.style.color = '#10b981';
        document.getElementById('formMedia').reset();
        const lbl = document.getElementById('lblMediaArchivo');
        if (lbl) lbl.textContent = '';

        await cargarGaleriaMultimedia();
        await projectsViewModel.loadProjects();

        setTimeout(() => {
            msgEstado.textContent = '';
        }, 2000);

    } catch (error) {
        msgEstado.textContent = `❌ Error: ${error.message}`;
        msgEstado.style.color = '#ef4444';
    } finally {
        btn.disabled = false;
    }
}

async function cargarGaleriaMultimedia() {
    const grid = document.getElementById('galeriaMultimediaGrid');
    const contador = document.getElementById('contadorMediaGaleria');
    const filtroSelect = document.getElementById('filtroMediaProyecto');
    if (!grid) return;

    grid.innerHTML = '<div style="grid-column: 1/-1; text-align: center; padding: 30px; color: #94a3b8;">🔄 Cargando galería de evidencias...</div>';

    try {
        const filtroProyectoId = filtroSelect ? filtroSelect.value : null;
        const items = await projectModel.obtenerMultimedia(filtroProyectoId || null);

        if (contador) contador.textContent = items.length;

        // Actualizar opciones del select
        if (filtroSelect && filtroSelect.options.length <= 1) {
            const proyectos = await projectModel.obtenerTodos();
            proyectos.forEach(p => {
                const opt = document.createElement('option');
                opt.value = p.id;
                opt.textContent = `[#${p.id}] ${p.titulo}`;
                filtroSelect.appendChild(opt);
            });
        }

        if (items.length === 0) {
            grid.innerHTML = `
                <div style="grid-column: 1/-1; text-align: center; padding: 40px; color: #94a3b8; background: #0f172a; border-radius: 12px; border: 1px solid #334155;">
                    <div style="font-size: 32px; margin-bottom: 8px;">📁</div>
                    <p>No se encontraron archivos o evidencias multimedia en el servidor.</p>
                </div>
            `;
            return;
        }

        grid.innerHTML = '';
        items.forEach(m => {
            const card = document.createElement('div');
            card.style.cssText = 'background: #0f172a; border: 1px solid #334155; border-radius: 10px; overflow: hidden; display: flex; flex-direction: column; transition: transform 0.2s;';

            const esImg = m.tipo === 'imagen';
            const esVideo = m.tipo === 'video';

            let mediaPreview = '';
            if (esImg) {
                mediaPreview = `<div style="height: 140px; background-image: url('${m.archivo_url}'); background-size: cover; background-position: center;"></div>`;
            } else if (esVideo) {
                mediaPreview = `<div style="height: 140px; background: #000; display: flex; align-items: center; justify-content: center; font-size: 36px;">🎬</div>`;
            } else {
                mediaPreview = `<div style="height: 140px; background: #1e293b; display: flex; align-items: center; justify-content: center; font-size: 44px;">📄</div>`;
            }

            card.innerHTML = `
                ${mediaPreview}
                <div style="padding: 12px; display: flex; flex-direction: column; flex: 1;">
                    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;">
                        <span class="badge" style="background: rgba(56, 189, 248, 0.15); color: #38bdf8; font-size: 11px;">${m.tipo.toUpperCase()}</span>
                        <span style="font-size: 11px; color: #64748b;">${m.subido_en || ''}</span>
                    </div>
                    <div style="font-weight: 700; font-size: 13.5px; color: #f1f5f9; margin-bottom: 4px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">
                        ${appView.escaparHTML(m.titulo || 'Sin título')}
                    </div>
                    <div style="font-size: 11.5px; color: #94a3b8; margin-bottom: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">
                        🏢 ${appView.escaparHTML(m.proyecto_titulo || 'General')}
                    </div>
                    <div style="margin-top: auto; display: flex; gap: 8px; justify-content: space-between; border-top: 1px solid #1e293b; padding-top: 8px;">
                        <a href="${m.archivo_url}" target="_blank" class="btn-secondary" style="padding: 5px 10px; font-size: 11.5px; text-decoration: none; display: inline-flex; align-items: center; gap: 4px;">
                            👁️ Abrir
                        </a>
                        <button type="button" class="btn-act btn-del" onclick="eliminarArchivoMultimedia(${m.id}, ${appView.jsAttr(m.titulo || 'archivo')})" style="padding: 5px 10px; font-size: 11.5px;">
                            🗑️ Eliminar
                        </button>
                    </div>
                </div>
            `;
            grid.appendChild(card);
        });

    } catch (e) {
        grid.innerHTML = `<div style="grid-column: 1/-1; text-align: center; padding: 20px; color: #ef4444;">Error al cargar galería: ${e.message}</div>`;
    }
}

async function eliminarArchivoMultimedia(id, titulo) {
    if (!confirm(`¿Estás seguro de que deseas eliminar permanentemente el archivo:\n"${titulo}"?`)) return;

    try {
        await projectModel.eliminarMultimedia(id);
        await cargarGaleriaMultimedia();
        await projectsViewModel.loadProjects();
    } catch (e) {
        alert('Error al eliminar archivo: ' + e.message);
    }
}

// F. BLOG & BANNER WEB
function cambiarPestanaBlog(pestana) {
    const btnPub = document.getElementById('tabBtnBlogPublicar');
    const btnFeed = document.getElementById('tabBtnBlogFeed');
    const secPub = document.getElementById('seccionBlogPublicar');
    const secFeed = document.getElementById('seccionBlogFeed');

    if (pestana === 'publicar') {
        if (btnPub) {
            btnPub.style.background = '#2563eb';
            btnPub.style.color = '#fff';
            btnPub.style.borderColor = '#3b82f6';
        }
        if (btnFeed) {
            btnFeed.style.background = '#0f172a';
            btnFeed.style.color = '#cbd5e1';
            btnFeed.style.borderColor = '#334155';
        }
        if (secPub) secPub.style.display = 'block';
        if (secFeed) secFeed.style.display = 'none';
        blogViewModel.setTab('publicar');
    } else {
        if (btnFeed) {
            btnFeed.style.background = '#2563eb';
            btnFeed.style.color = '#fff';
            btnFeed.style.borderColor = '#3b82f6';
        }
        if (btnPub) {
            btnPub.style.background = '#0f172a';
            btnPub.style.color = '#cbd5e1';
            btnPub.style.borderColor = '#334155';
        }
        if (secPub) secPub.style.display = 'none';
        if (secFeed) secFeed.style.display = 'block';
        blogViewModel.setTab('feed');
        blogViewModel.loadPosts();
    }
}

function autocompletarDesdeProyecto() {
    const select = document.getElementById('blogProyectoSelect');
    if (!select || !select.value) return;

    const p = blogViewModel.getProjectForAutofill(select.value);
    if (!p) return;

    const tituloInput = document.getElementById('blogTitulo');
    const resumenInput = document.getElementById('blogResumen');
    const contenidoInput = document.getElementById('blogContenido');
    const categoriaSelect = document.getElementById('blogCategoria');

    if (tituloInput) tituloInput.value = p.titulo || '';
    if (resumenInput) {
        const clienteTxt = p.cliente ? ` para ${p.cliente}` : '';
        const maqTxt = p.maquinaria ? ` en ${p.maquinaria}` : '';
        resumenInput.value = `Proyecto de ${p.categoria || 'ingeniería'}${clienteTxt}${maqTxt}.`;
    }
    if (contenidoInput) {
        let texto = `${p.descripcion || ''}\n\nDetalles Técnicos de la Obra:\n- Cliente: ${p.cliente || 'No especificado'}\n- Ubicación: ${p.ubicacion || 'Planta'}\n- Maquinaria/Equipos: ${p.maquinaria || 'No especificada'}\n- Estado: ${p.estado || 'Completado'}`;
        contenidoInput.value = texto.trim();
    }
    if (categoriaSelect && p.categoria) {
        if (p.categoria.toLowerCase().includes('instalaci')) categoriaSelect.value = 'Instalación & Montaje';
        else if (p.categoria.toLowerCase().includes('manten')) categoriaSelect.value = 'Mantenimiento Industrial';
        else categoriaSelect.value = 'Obras y Proyectos Destacados';
    }
}

function previsualizarMultimediaBlog(input) {
    const previewContainer = document.getElementById('blogMediaPreview');
    const dropzoneContent = document.getElementById('blogDropzoneContent');
    if (!previewContainer) return;

    if (input.files && input.files[0]) {
        const file = input.files[0];
        const isVideo = file.type.startsWith('video/') || /\.(mp4|webm|mov|avi|mkv)$/i.test(file.name);
        const fileUrl = URL.createObjectURL(file);

        if (dropzoneContent) dropzoneContent.style.display = 'none';
        previewContainer.style.display = 'block';

        if (isVideo) {
            previewContainer.innerHTML = `
                <div style="max-width: 100%; border-radius: 8px; overflow: hidden; position: relative;">
                    <video controls autoplay muted loop style="width: 100%; max-height: 260px; object-fit: contain; background: #000; border-radius: 8px;">
                        <source src="${fileUrl}" type="${file.type || 'video/mp4'}">
                        Tu navegador no soporta el reproductor de video.
                    </video>
                    <div style="margin-top: 8px; font-size: 12.5px; color: #38bdf8; font-weight: 600;">
                        🎬 Video seleccionado: ${appView.escaparHTML(file.name)} (${(file.size / (1024*1024)).toFixed(2)} MB)
                    </div>
                </div>
            `;
        } else {
            previewContainer.innerHTML = `
                <div style="max-width: 100%; border-radius: 8px; overflow: hidden;">
                    <img src="${fileUrl}" alt="Preview" style="width: 100%; max-height: 260px; object-fit: cover; border-radius: 8px; border: 1px solid #38bdf8;">
                    <div style="margin-top: 8px; font-size: 12.5px; color: #38bdf8; font-weight: 600;">
                        📸 Imagen seleccionada: ${appView.escaparHTML(file.name)}
                    </div>
                </div>
            `;
        }
    }
}

function limpiarFormularioBlog() {
    const form = document.getElementById('formPublicarBlog');
    if (form) form.reset();
    const preview = document.getElementById('blogMediaPreview');
    const dropzoneContent = document.getElementById('blogDropzoneContent');
    if (preview) {
        preview.innerHTML = '';
        preview.style.display = 'none';
    }
    if (dropzoneContent) dropzoneContent.style.display = 'block';
    const select = document.getElementById('blogProyectoSelect');
    if (select) select.value = '';
}

async function guardarPublicacionBlog(event) {
    event.preventDefault();
    const btn = document.getElementById('btnSubmitBlog');
    const msg = document.getElementById('msgBlogEstado');
    const titulo = document.getElementById('blogTitulo').value.trim();
    const resumen = document.getElementById('blogResumen').value.trim();
    const contenido = document.getElementById('blogContenido').value.trim();
    const categoria = document.getElementById('blogCategoria').value;
    const esBanner = document.getElementById('blogEsBanner').checked;
    const autor = document.getElementById('blogAutor').value.trim() || 'Equigrup';
    const proyectoId = document.getElementById('blogProyectoSelect').value;
    const archivoInput = document.getElementById('blogArchivoInput');

    if (!titulo || !contenido) {
        alert('Por favor completa el título y el contenido de la publicación.');
        return;
    }

    btn.disabled = true;
    msg.textContent = '⏳ Publicando en el portal y banner...';
    msg.style.color = '#38bdf8';

    try {
        const formData = new FormData();
        formData.append('titulo', titulo);
        formData.append('resumen', resumen);
        formData.append('contenido', contenido);
        formData.append('categoria', categoria);
        formData.append('es_banner', esBanner);
        formData.append('autor', autor);
        if (proyectoId) formData.append('proyecto_id', proyectoId);
        if (archivoInput.files && archivoInput.files[0]) {
            formData.append('archivo', archivoInput.files[0]);
        }

        await blogViewModel.publishPost(formData);

        msg.textContent = '✅ ¡Publicado exitosamente en el Blog y Banner Web!';
        msg.style.color = '#10b981';

        setTimeout(() => {
            msg.textContent = '';
            limpiarFormularioBlog();
            cambiarPestanaBlog('feed');
        }, 1200);

    } catch (e) {
        msg.textContent = `❌ Error: ${e.message}`;
        msg.style.color = '#ef4444';
    } finally {
        btn.disabled = false;
    }
}

async function toggleBannerPublicacion(id) {
    try {
        await blogViewModel.toggleBanner(id);
    } catch (e) {
        alert(`Error: ${e.message}`);
    }
}

async function eliminarPublicacionBlog(id, titulo) {
    if (!confirm(`¿Estás seguro de que deseas eliminar la publicación "${titulo}" del blog y banner?`)) return;
    try {
        await blogViewModel.deletePost(id);
    } catch (e) {
        alert(`Error: ${e.message}`);
    }
}

let _blogEditandoId = null;

function abrirModalEditarBlog(id) {
    const pub = blogViewModel.getPostById(id);
    if (!pub) return;

    _blogEditandoId = id;
    document.getElementById('editBlogId').value = pub.id;
    document.getElementById('editBlogTitulo').value = pub.titulo || '';
    document.getElementById('editBlogResumen').value = pub.resumen || '';
    document.getElementById('editBlogContenido').value = pub.contenido || '';
    document.getElementById('editBlogCategoria').value = pub.categoria || 'Obras y Proyectos Destacados';
    document.getElementById('editBlogEsBanner').checked = Boolean(pub.es_banner);

    // Reset del input de reemplazo
    const inputMedia = document.getElementById('editBlogArchivoInput');
    if (inputMedia) inputMedia.value = '';
    const nuevoPreview = document.getElementById('editBlogNuevoMediaPreview');
    if (nuevoPreview) { nuevoPreview.innerHTML = ''; nuevoPreview.style.display = 'none'; }

    refrescarMediaBlogModal(pub);

    document.getElementById('modalEditarBlog').style.display = 'flex';
}

function refrescarMediaBlogModal(pub) {
    const previewBox = document.getElementById('editBlogMediaPreviewBox');
    const btnDelMedia = document.getElementById('btnEliminarMediaBlog');
    if (!previewBox) return;

    if (pub && pub.multimedia_url) {
        if (pub.tipo_multimedia === 'video') {
            previewBox.innerHTML = `
                <video controls style="width: 120px; height: 75px; object-fit: cover; border-radius: 6px; background: #000;">
                    <source src="${pub.multimedia_url}">
                </video>
                <div style="font-size: 12px; color: #f1f5f9; overflow: hidden; text-overflow: ellipsis;">
                    <div style="font-weight: 600; color: #38bdf8;">🎬 Video en bucle / reproductor</div>
                    <a href="${pub.multimedia_url}" target="_blank" style="color: #94a3b8; font-size: 11px;">Ver archivo completo ↗</a>
                </div>
            `;
        } else {
            previewBox.innerHTML = `
                <img src="${pub.multimedia_url}" alt="Preview" style="width: 120px; height: 75px; object-fit: cover; border-radius: 6px; border: 1px solid #475569;">
                <div style="font-size: 12px; color: #f1f5f9; overflow: hidden; text-overflow: ellipsis;">
                    <div style="font-weight: 600; color: #38bdf8;">📸 Fotografía activa</div>
                    <a href="${pub.multimedia_url}" target="_blank" style="color: #94a3b8; font-size: 11px;">Ver foto completa ↗</a>
                </div>
            `;
        }
        if (btnDelMedia) btnDelMedia.style.display = 'inline-block';
    } else {
        previewBox.innerHTML = `
            <div style="font-size: 26px; opacity: 0.6;">📰</div>
            <div style="font-size: 12px; color: #94a3b8;">
                Sin fotografía o video propio (se muestra con plantilla por defecto).
            </div>
        `;
        if (btnDelMedia) btnDelMedia.style.display = 'none';
    }
}

async function eliminarMediaPublicacionModal() {
    if (!_blogEditandoId) return;
    if (!confirm('¿Deseas eliminar la fotografía o video de esta publicación?')) return;

    try {
        await blogViewModel.deletePostMedia(_blogEditandoId);
        const pubActualizada = blogViewModel.getPostById(_blogEditandoId);
        refrescarMediaBlogModal(pubActualizada);
        const nuevoPreview = document.getElementById('editBlogNuevoMediaPreview');
        if (nuevoPreview) { nuevoPreview.innerHTML = ''; nuevoPreview.style.display = 'none'; }
    } catch (e) {
        alert('Error al eliminar multimedia: ' + e.message);
    }
}

function manejarSeleccionMediaBlog(input) {
    const nuevoPreview = document.getElementById('editBlogNuevoMediaPreview');
    if (!nuevoPreview) return;

    if (input.files && input.files[0]) {
        const file = input.files[0];
        const isVideo = file.type.startsWith('video/') || /\.(mp4|webm|mov|avi)$/i.test(file.name);
        const fileUrl = URL.createObjectURL(file);

        nuevoPreview.style.display = 'block';
        nuevoPreview.innerHTML = `
            <div style="display: flex; align-items: center; justify-content: space-between; gap: 10px;">
                <div style="font-size: 12px; color: #10b981; font-weight: 600;">
                    🔄 Nuevo archivo seleccionado para reemplazar:
                </div>
                <button type="button" class="btn-act btn-del" onclick="cancelarReemplazoMediaBlog()" style="padding: 2px 8px; font-size: 11px;">✕ Cancelar</button>
            </div>
            <div style="display: flex; align-items: center; gap: 10px; margin-top: 6px;">
                ${isVideo ? `<video controls style="width: 80px; height: 50px; object-fit: cover; border-radius: 4px;"><source src="${fileUrl}"></video>` : `<img src="${fileUrl}" style="width: 80px; height: 50px; object-fit: cover; border-radius: 4px; border: 1px solid #10b981;">`}
                <div style="font-size: 11.5px; color: #cbd5e1;">
                    <strong>${appView.escaparHTML(file.name)}</strong> (${(file.size / (1024*1024)).toFixed(2)} MB)<br>
                    <span style="color: #94a3b8;">Se subirá y reemplazará al hacer clic en "💾 Guardar Cambios".</span>
                </div>
            </div>
        `;
    }
}

function cancelarReemplazoMediaBlog() {
    const input = document.getElementById('editBlogArchivoInput');
    if (input) input.value = '';
    const nuevoPreview = document.getElementById('editBlogNuevoMediaPreview');
    if (nuevoPreview) { nuevoPreview.innerHTML = ''; nuevoPreview.style.display = 'none'; }
}

function cerrarModalEditarBlog() {
    document.getElementById('modalEditarBlog').style.display = 'none';
    _blogEditandoId = null;
}

async function guardarEdicionBlog(event) {
    event.preventDefault();
    const id = document.getElementById('editBlogId').value;
    const datos = {
        titulo: document.getElementById('editBlogTitulo').value.trim(),
        resumen: document.getElementById('editBlogResumen').value.trim(),
        contenido: document.getElementById('editBlogContenido').value.trim(),
        categoria: document.getElementById('editBlogCategoria').value,
        es_banner: document.getElementById('editBlogEsBanner').checked
    };

    const inputMedia = document.getElementById('editBlogArchivoInput');
    const nuevoArchivo = (inputMedia && inputMedia.files && inputMedia.files[0]) ? inputMedia.files[0] : null;

    try {
        if (nuevoArchivo) {
            await blogViewModel.updatePostMedia(id, nuevoArchivo);
        }
        await blogViewModel.updatePost(id, datos);
        cerrarModalEditarBlog();
    } catch (e) {
        alert(`Error al guardar: ${e.message}`);
    }
}

// G. HELPERS UI
function mostrarNombreArchivo(inputId, labelId) {
    const input = document.getElementById(inputId);
    const label = document.getElementById(labelId);
    if (input && input.files && input.files[0] && label) {
        label.textContent = "📄 Archivo seleccionado: " + input.files[0].name;
    }
}
