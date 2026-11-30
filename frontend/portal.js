/**
 * ==============================================================================
 * EQUIGRUP S.A.S. - PORTAL INSTITUCIONAL AUTOGESTIONABLE v2.5
 * CONTROLADOR DINÁMICO DE HERO BANNER, BLOG Y MAPEO DE PARÁMETROS
 * ==============================================================================
 */

// Estado global reactivo
const PortalState = {
    allPosts: [],
    bannerPosts: [],
    currentSlideIndex: 0,
    slideInterval: null,
    selectedCategory: 'todas',
    searchTerm: '',
    visibleCount: 6,          // publicaciones visibles antes de pulsar "Ver más"
    totalProjectsCount: 51,
    activePostModal: null
};

// ==============================================================================
// 1. INICIALIZACIÓN
// ==============================================================================
document.addEventListener('DOMContentLoaded', () => {
    initNavigation();
    cargarDatosInstitucionales();
});

function initNavigation() {
    // Menú móvil
    const toggle = document.getElementById('mobileToggle');
    const menu = document.getElementById('navMenu');
    if (toggle && menu) {
        toggle.addEventListener('click', () => {
            const abierto = menu.classList.toggle('open');
            toggle.setAttribute('aria-expanded', abierto ? 'true' : 'false');
        });
        // Al elegir una sección, el menú móvil se cierra solo
        menu.querySelectorAll('.nav-link').forEach(link => {
            link.addEventListener('click', () => {
                menu.classList.remove('open');
                toggle.setAttribute('aria-expanded', 'false');
            });
        });
    }

    // El menú resalta la sección que se está viendo
    const enlaces = Array.from(document.querySelectorAll('.nav-menu .nav-link'));
    const secciones = enlaces
        .map(a => document.querySelector(a.getAttribute('href')))
        .filter(Boolean);
    if ('IntersectionObserver' in window && secciones.length) {
        const observador = new IntersectionObserver(entradas => {
            entradas.forEach(entrada => {
                if (!entrada.isIntersecting) return;
                enlaces.forEach(a => a.classList.toggle('active', a.getAttribute('href') === '#' + entrada.target.id));
            });
        }, { rootMargin: '-45% 0px -50% 0px' });
        secciones.forEach(s => observador.observe(s));
    }

    // Navegación por teclado (Flechas para Slider, Escape para Modal)
    window.addEventListener('keydown', (e) => {
        const escribiendo = e.target && /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName);
        if (e.key === 'Escape') {
            cerrarModalArticulo();
        } else if (escribiendo || document.getElementById('articleModal')?.style.display === 'flex') {
            return; // las flechas no mueven el banner mientras se escribe o se lee un artículo
        } else if (e.key === 'ArrowLeft') {
            cambiarSlide(-1);
        } else if (e.key === 'ArrowRight') {
            cambiarSlide(1);
        }
    });

    // Cerrar modal al hacer clic en el backdrop
    const modal = document.getElementById('articleModal');
    if (modal) {
        modal.addEventListener('click', (e) => {
            if (e.target === modal) {
                cerrarModalArticulo();
            }
        });
    }
}

// ==============================================================================
// 2. CARGA DE DATOS DESDE LA API REST DE EQUIGRUP
// ==============================================================================
async function cargarDatosInstitucionales() {
    try {
        // A. Cargar publicaciones de la base de datos (/api/blog con no-cache)
        const resBlog = await fetch(`/api/blog?_t=${Date.now()}`, { cache: 'no-store' });
        if (resBlog.ok) {
            const data = await resBlog.json();
            PortalState.allPosts = Array.isArray(data) ? data : [];
            PortalState.bannerPosts = PortalState.allPosts.filter(p => p.es_banner);

            // Si no hay posts marcados para banner, usar los primeros disponibles
            if (PortalState.bannerPosts.length === 0 && PortalState.allPosts.length > 0) {
                PortalState.bannerPosts = PortalState.allPosts.slice(0, 4);
            }

            actualizarContadoresCategorias();
            renderHeroSlider();
            renderBlogCards();
        }

        // B. Cargar total de proyectos registrados (/api/proyectos con no-cache)
        const resProyectos = await fetch(`/api/proyectos?_t=${Date.now()}`, { cache: 'no-store' });
        if (resProyectos.ok) {
            const projs = await resProyectos.json();
            if (Array.isArray(projs)) {
                PortalState.totalProjectsCount = projs.length;
                const statElem = document.getElementById('statTotalProyectos');
                if (statElem) statElem.textContent = projs.length;
            }
        }

    } catch (error) {
        console.error('[Portal Equigrup] Error cargando datos:', error);
        // Sin conexión con la API: se muestra el banner institucional y un aviso en el blog
        if (PortalState.allPosts.length === 0) {
            renderHeroSlider();
            const grid = document.getElementById('blogCardsGrid');
            const counter = document.getElementById('blogResultsCount');
            if (counter) counter.textContent = 'Publicaciones no disponibles';
            if (grid) {
                grid.innerHTML = `
                    <div style="grid-column: 1 / -1; text-align: center; padding: 50px 20px; color: var(--text-muted);">
                        <div style="font-size: 40px; margin-bottom: 10px;">📡</div>
                        <p>No fue posible cargar las publicaciones en este momento. Intenta recargar la página.</p>
                    </div>`;
            }
        }
    }
}

// ==============================================================================
// 3. RENDERIZADO Y CONTROL DEL HERO BANNER SLIDER
// ==============================================================================
function renderHeroSlider() {
    const viewport = document.getElementById('sliderViewport');
    const indicators = document.getElementById('sliderIndicators');
    if (!viewport) return;

    if (PortalState.bannerPosts.length === 0) {
        viewport.innerHTML = `
            <div class="slide-item active">
                <img src="/static/assets/fondo-planta-compresor.jpg" alt="Equigrup Ingeniería" class="slide-bg">
                <div class="slide-overlay"></div>
                <div class="slide-content-container">
                    <span class="slide-badge">INGENIERÍA MECÁNICA & OPERACIONES</span>
                    <h1 class="slide-title">Grout Epóxico, Pernos de Anclaje y Nivelación de Precisión</h1>
                    <p class="slide-summary">Soluciones integrales de cimentación y alineación milimétrica para maquinaria pesada bajo norma API 686.</p>
                    <div class="slide-actions">
                        <a href="#blog" class="btn-primary-action">Ver Obras de Ingeniería</a>
                        <a href="#contacto" class="btn-secondary-action">Solicitar Asesoría Técnica</a>
                    </div>
                </div>
            </div>
        `;
        return;
    }

    let slidesHtml = '';
    let dotsHtml = '';
    const totalSlides = PortalState.bannerPosts.length;

    PortalState.bannerPosts.forEach((post, idx) => {
        const isActive = idx === 0 ? 'active' : '';
        const mediaUrl = escaparHTML(post.multimedia_url || '/static/assets/fondo-planta-compresor.jpg');
        const isVideo = post.tipo_multimedia === 'video';
        const catBadge = escaparHTML(post.categoria || 'Obra Destacada');
        const autor = escaparHTML(post.autor || 'Equigrup Operaciones');
        const fecha = escaparHTML(formatearFecha(post.creado_en));
        const titulo = escaparHTML(post.titulo);
        const tiempoLectura = calcularTiempoLectura((post.contenido || '') + ' ' + (post.resumen || ''));

        slidesHtml += `
            <div class="slide-item ${isActive}" data-slide-id="${post.id}">
                ${isVideo
                ? `<video src="${mediaUrl}" autoplay muted loop playsinline class="slide-bg"></video>`
                : `<img src="${mediaUrl}" alt="${titulo}" class="slide-bg">`
            }
                <div class="slide-overlay"></div>
                <div class="slide-content-container">
                    <span class="slide-badge">${catBadge}</span>
                    <h1 class="slide-title">${titulo}</h1>
                    <p class="slide-summary">${escaparHTML(post.resumen || '')}</p>
                    <div class="slide-meta">
                        <span>${autor}</span>
                        <span>${fecha}</span>
                    </div>
                    <div class="slide-actions">
                        <button class="btn-primary-action" onclick="abrirModalPorId(${post.id})">
                            Ver detalle del trabajo
                        </button>
                        <a href="#contacto" class="btn-secondary-action">
                            Solicitar asesoría
                        </a>
                    </div>
                </div>
            </div>
        `;

        dotsHtml += `
            <button class="indicator-dot ${isActive}" onclick="irASlide(${idx})" aria-label="Ir a diapositiva ${idx + 1}"></button>
        `;
    });

    viewport.innerHTML = slidesHtml;
    if (indicators) indicators.innerHTML = dotsHtml;

    // Configurar listeners de flechas
    const prevBtn = document.getElementById('slidePrevBtn');
    const nextBtn = document.getElementById('slideNextBtn');

    if (prevBtn) prevBtn.onclick = () => cambiarSlide(-1);
    if (nextBtn) nextBtn.onclick = () => cambiarSlide(1);

    // Iniciar temporizador automático de slider
    iniciarTemporizadorSlider();

    // Pausar en hover
    viewport.onmouseenter = detenerTemporizadorSlider;
    viewport.onmouseleave = iniciarTemporizadorSlider;
}

function iniciarTemporizadorSlider() {
    detenerTemporizadorSlider();
    if (PortalState.bannerPosts.length > 1) {
        PortalState.slideInterval = setInterval(() => {
            cambiarSlide(1);
        }, 6500);
    }
}

function detenerTemporizadorSlider() {
    if (PortalState.slideInterval) {
        clearInterval(PortalState.slideInterval);
        PortalState.slideInterval = null;
    }
}

function cambiarSlide(direccion) {
    const total = PortalState.bannerPosts.length;
    if (total <= 1) return;

    let nuevoIndice = PortalState.currentSlideIndex + direccion;
    if (nuevoIndice < 0) nuevoIndice = total - 1;
    if (nuevoIndice >= total) nuevoIndice = 0;

    irASlide(nuevoIndice);
}

function irASlide(indice) {
    const slides = document.querySelectorAll('.slide-item');
    const dots = document.querySelectorAll('.indicator-dot');

    if (!slides.length) return;

    slides.forEach((s, idx) => {
        s.classList.toggle('active', idx === indice);
    });

    dots.forEach((d, idx) => {
        d.classList.toggle('active', idx === indice);
    });

    PortalState.currentSlideIndex = indice;
}

// ==============================================================================
// 4. RENDERIZADO Y CONTROL DEL BLOG DE INGENIERÍA
// ==============================================================================
function renderBlogCards() {
    const grid = document.getElementById('blogCardsGrid');
    const counterElem = document.getElementById('blogResultsCount');
    const clearBtn = document.getElementById('btnClearSearch');
    if (!grid) return;

    // Mostrar u ocultar botón de limpiar búsqueda
    if (clearBtn) {
        clearBtn.style.display = PortalState.searchTerm.trim() ? 'block' : 'none';
    }

    // Filtrar por categoría y término de búsqueda
    const filtrados = PortalState.allPosts.filter(post => {
        // 1. Filtro por categoría
        const matchCat = (PortalState.selectedCategory === 'todas') ||
            (post.categoria && post.categoria.toLowerCase().includes(PortalState.selectedCategory.toLowerCase()));

        // 2. Filtro por búsqueda
        const term = PortalState.searchTerm.toLowerCase().trim();
        const matchSearch = !term ||
            (post.titulo && post.titulo.toLowerCase().includes(term)) ||
            (post.resumen && post.resumen.toLowerCase().includes(term)) ||
            (post.contenido && post.contenido.toLowerCase().includes(term)) ||
            (post.categoria && post.categoria.toLowerCase().includes(term));

        return matchCat && matchSearch;
    });

    // Actualizar indicador de conteo en vivo
    if (counterElem) {
        if (PortalState.searchTerm.trim() || PortalState.selectedCategory !== 'todas') {
            counterElem.textContent = `Mostrando ${filtrados.length} de ${PortalState.allPosts.length} publicaciones`;
        } else {
            counterElem.textContent = `${PortalState.allPosts.length} publicaciones`;
        }
    }

    if (filtrados.length === 0) {
        const cajaMas = document.getElementById('blogMoreBox');
        if (cajaMas) cajaMas.style.display = 'none';
        grid.innerHTML = `
            <div style="grid-column: 1 / -1; text-align: center; padding: 60px 20px; background: rgba(11,22,34,0.5); border: 1px dashed var(--border-color); border-radius: var(--radius-md); color: var(--steel-gray);">
                <div style="font-size: 46px; margin-bottom: 14px;">🔍</div>
                <h3 style="color: #fff; font-size: 19px; margin-bottom: 8px;">No se encontraron artículos técnicos coincidentes</h3>
                <p style="font-size: 14px; max-width: 450px; margin: 0 auto 18px auto; color: var(--text-muted);">
                    Intenta con otra palabra clave como <em>Grout, Cimentación, Nivelación, Pernos</em> o selecciona otra especialidad.
                </p>
                <button class="btn-primary-action" style="padding: 9px 20px;" onclick="limpiarFiltrosBlog()">
                    <span>↺</span> Restablecer todos los filtros
                </button>
            </div>
        `;
        return;
    }

    let cardsHtml = '';

    // Se muestran primero las más recientes; el resto aparece con "Ver más"
    const visibles = filtrados.slice(0, PortalState.visibleCount);
    const moreBox = document.getElementById('blogMoreBox');
    const moreBtn = document.getElementById('btnBlogMore');
    if (moreBox) {
        const restantes = filtrados.length - visibles.length;
        moreBox.style.display = restantes > 0 ? 'flex' : 'none';
        if (moreBtn) moreBtn.textContent = `Ver más publicaciones (${restantes})`;
    }

    visibles.forEach(post => {
        const mediaUrl = escaparHTML(post.multimedia_url || '/static/assets/fondo-planta-compresor.jpg');
        const isVideo = post.tipo_multimedia === 'video';
        const catBadge = escaparHTML(post.categoria || 'Ingeniería');
        const fecha = escaparHTML(formatearFecha(post.creado_en));
        const autor = escaparHTML(post.autor || 'Equigrup Operaciones');
        const titulo = escaparHTML(post.titulo);
        const esBanner = post.es_banner;
        const tiempoLectura = calcularTiempoLectura((post.contenido || '') + ' ' + (post.resumen || ''));

        cardsHtml += `
            <article class="blog-card" onclick="abrirModalPorId(${post.id})" style="cursor: pointer;">
                <div class="blog-card-media">
                    ${isVideo
                ? `<video src="${mediaUrl}" muted playsinline preload="metadata"></video>`
                : `<img src="${mediaUrl}" alt="${titulo}" loading="lazy">`
            }
                    <span class="card-category-badge">${catBadge}</span>
                </div>

                <div class="blog-card-body">
                    <div class="card-date-author">
                        <span>${fecha}</span>
                        <span>${autor}</span>
                    </div>

                    <h3 class="blog-card-title">${titulo}</h3>
                    <p class="blog-card-summary">${escaparHTML(post.resumen || '')}</p>

                    <button class="btn-read-more" type="button">
                        <span>Leer artículo</span>
                        <span>→</span>
                    </button>
                </div>
            </article>
        `;
    });

    grid.innerHTML = cardsHtml;
}

function actualizarContadoresCategorias() {
    const categoriesMap = {
        'todas': PortalState.allPosts.length,
        'Grout Chockfast & Monolitismo': 0,
        'Alineación & Nivelación': 0,
        'Pernos de Anclaje': 0,
        'Obras y Proyectos Destacados': 0
    };

    PortalState.allPosts.forEach(post => {
        const cat = post.categoria || '';
        for (const k in categoriesMap) {
            if (k !== 'todas' && cat.toLowerCase().includes(k.toLowerCase())) {
                categoriesMap[k]++;
            }
        }
    });

    // Actualizar badges dentro de los botones de categorías
    const pills = document.querySelectorAll('.cat-pill');
    pills.forEach(p => {
        const fullText = p.getAttribute('data-category') || p.innerText.split('(')[0].trim();
        p.setAttribute('data-category', fullText);

        let count = 0;
        if (fullText.includes('Todas')) count = categoriesMap['todas'];
        else if (fullText.includes('Grout')) count = categoriesMap['Grout Chockfast & Monolitismo'];
        else if (fullText.includes('Nivelación')) count = categoriesMap['Alineación & Nivelación'];
        else if (fullText.includes('Pernos')) count = categoriesMap['Pernos de Anclaje'];
        else if (fullText.includes('Obras')) count = categoriesMap['Obras y Proyectos Destacados'];

        p.innerHTML = `${escaparHTML(fullText)} <span class="cat-count-badge">${count}</span>`;
    });
}

function mostrarMasPublicaciones() {
    PortalState.visibleCount += 6;
    renderBlogCards();
}

function seleccionarCategoria(categoria) {
    PortalState.selectedCategory = categoria;
    PortalState.visibleCount = 6;

    const pills = document.querySelectorAll('.cat-pill');
    pills.forEach(p => {
        const catAttr = p.getAttribute('data-category') || p.textContent;
        if (categoria === 'todas') {
            p.classList.toggle('active', catAttr.includes('Todas'));
        } else {
            p.classList.toggle('active', catAttr.toLowerCase().includes(categoria.toLowerCase()) || (p.onclick && p.onclick.toString().includes(categoria)));
        }
    });

    renderBlogCards();
}

function filtrarPublicacionesBlog() {
    const input = document.getElementById('blogSearchInput');
    PortalState.searchTerm = input ? input.value : '';
    PortalState.visibleCount = 6;
    renderBlogCards();
}

function limpiarFiltrosBlog() {
    PortalState.selectedCategory = 'todas';
    PortalState.searchTerm = '';
    const input = document.getElementById('blogSearchInput');
    if (input) input.value = '';
    seleccionarCategoria('todas');
}

// ==============================================================================
// 5. MODAL DE LECTURA TÉCNICA INMERSIVA
// ==============================================================================
function abrirModalPorId(id) {
    const post = PortalState.allPosts.find(p => p.id === id);
    if (!post) return;

    PortalState.activePostModal = post;

    const modal = document.getElementById('articleModal');
    const mediaContainer = document.getElementById('modalMediaContainer');
    const catBadge = document.getElementById('modalCategoryBadge');
    const dateElem = document.getElementById('modalDate');
    const authorElem = document.getElementById('modalAuthor');
    const timeElem = document.getElementById('modalReadingTime');
    const titleElem = document.getElementById('modalArticleTitle');
    const summaryElem = document.getElementById('modalArticleSummary');
    const contentElem = document.getElementById('modalArticleContent');
    const askBtn = document.getElementById('modalBtnAskEqui');

    if (!modal) return;

    // 1. Multimedia
    const mediaUrl = escaparHTML(post.multimedia_url || '/static/assets/fondo-planta-compresor.jpg');
    if (post.tipo_multimedia === 'video') {
        mediaContainer.innerHTML = `
            <video controls autoplay style="width: 100%; max-height: 380px; object-fit: contain; background: #000;">
                <source src="${mediaUrl}">
            </video>
        `;
    } else {
        mediaContainer.innerHTML = `
            <img src="${mediaUrl}" alt="${escaparHTML(post.titulo)}" style="width: 100%; max-height: 380px; object-fit: cover;">
        `;
    }

    // 2. Metadatos
    if (catBadge) catBadge.textContent = post.categoria || 'Ingeniería';
    if (dateElem) dateElem.textContent = '📅 ' + formatearFecha(post.creado_en);
    if (authorElem) authorElem.textContent = '👤 ' + (post.autor || 'Equigrup');
    if (timeElem) timeElem.textContent = calcularTiempoLectura((post.contenido || '') + ' ' + (post.resumen || ''));
    if (titleElem) titleElem.textContent = post.titulo;
    if (summaryElem) summaryElem.textContent = post.resumen || '';
    if (contentElem) contentElem.textContent = post.contenido;

    // 3. Botón de enlace hacia Contacto Técnico
    if (askBtn) {
        askBtn.href = '#contacto';
        askBtn.innerHTML = '<span>📞</span> Consultar con Ingeniería';
        askBtn.onclick = cerrarModalArticulo;
    }

    modal.style.display = 'flex';
    document.body.style.overflow = 'hidden';
}

function cerrarModalArticulo() {
    const modal = document.getElementById('articleModal');
    if (modal) {
        modal.style.display = 'none';
        document.body.style.overflow = 'auto';

        const mediaContainer = document.getElementById('modalMediaContainer');
        if (mediaContainer) mediaContainer.innerHTML = '';
        PortalState.activePostModal = null;
    }
}

function copiarFichaTecnicaModal() {
    const post = PortalState.activePostModal;
    if (!post) return;

    const texto = `EQUIGRUP S.A.S. - FICHA TÉCNICA OFICIAL\n\n` +
        `Título: ${post.titulo}\n` +
        `Especialidad: ${post.categoria || 'Ingeniería'}\n` +
        `Autor: ${post.autor || 'Equigrup'}\n\n` +
        `Resumen Ejecutivo:\n${post.resumen || 'Sin resumen'}\n\n` +
        `Detalle de Procedimiento:\n${post.contenido}\n\n` +
        `Más información en: ${window.location.origin}/#blog`;

    if (!navigator.clipboard || !navigator.clipboard.writeText) {
        mostrarToast('⚠️ Tu navegador no permite copiar automáticamente. Puedes seleccionar el texto.');
        return;
    }

    navigator.clipboard.writeText(texto).then(() => {
        mostrarToast('📋 ¡Ficha técnica copiada al portapapeles con éxito!');
    }).catch(() => {
        mostrarToast('⚠️ No se pudo copiar automáticamente. Puedes seleccionar el texto.');
    });
}

// ==============================================================================
// 6. TOAST NOTIFICACIONES
// ==============================================================================
function mostrarToast(mensaje) {
    let toast = document.getElementById('portalToast');
    if (!toast) {
        toast = document.createElement('div');
        toast.id = 'portalToast';
        toast.className = 'portal-toast';
        document.body.appendChild(toast);
    }
    toast.textContent = mensaje;
    toast.classList.add('visible');
    setTimeout(() => {
        toast.classList.remove('visible');
    }, 3800);
}

// ==============================================================================
// 7. UTILIDADES
// ==============================================================================
/** Escapa texto proveniente de la base de datos antes de insertarlo como HTML. */
function escaparHTML(valor) {
    if (valor === null || valor === undefined) return '';
    return String(valor)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#039;');
}

function formatearFecha(fechaStr) {
    if (!fechaStr) return 'Fecha Reciente';
    try {
        const d = new Date(String(fechaStr).replace(' ', 'T'));
        if (isNaN(d.getTime())) return fechaStr;
        const meses = [
            'Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio',
            'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre'
        ];
        return `${d.getDate()} de ${meses[d.getMonth()]}, ${d.getFullYear()}`;
    } catch {
        return fechaStr;
    }
}

function calcularTiempoLectura(texto) {
    if (!texto) return '⏱️ 1 min de lectura';
    const palabras = texto.trim().split(/\s+/).length;
    const minutos = Math.max(1, Math.ceil(palabras / 180));
    return `⏱️ ${minutos} min de lectura`;
}
