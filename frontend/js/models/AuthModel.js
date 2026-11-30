/**
 * EQUIGRUP MVVM - MODEL: AuthModel
 * Responsabilidad: Gestión de llamadas a la API REST de Autenticación, Sesiones y Seguridad.
 *
 * La sesión viaja en una cookie HttpOnly firmada por el servidor (y, como respaldo,
 * en la cabecera Authorization). El navegador solo guarda los datos visibles del usuario.
 */
class AuthModel {
    constructor() {
        this.baseUrl = '/api/auth';
        this.tokenKey = 'equi_auth_token';
        this.userKey = 'equi_user';
    }

    /** Lee primero la sesión temporal (pestaña) y luego la recordada. */
    _leer(clave) {
        try {
            return sessionStorage.getItem(clave) || localStorage.getItem(clave);
        } catch {
            return null;
        }
    }

    getToken() {
        return this._leer(this.tokenKey);
    }

    getUser() {
        const u = this._leer(this.userKey);
        try {
            return u ? JSON.parse(u) : null;
        } catch {
            return null;
        }
    }

    /** 'recordar' = true guarda la sesión en el equipo; false solo hasta cerrar el navegador. */
    setSession(token, usuario, recordar = true) {
        this.clearSession();
        try {
            const almacen = recordar ? localStorage : sessionStorage;
            almacen.setItem(this.tokenKey, token);
            if (usuario) {
                almacen.setItem(this.userKey, JSON.stringify(usuario));
            }
        } catch (e) {
            console.warn('No se pudo guardar la sesión en el navegador:', e);
        }
    }

    clearSession() {
        try {
            [localStorage, sessionStorage].forEach(almacen => {
                almacen.removeItem(this.tokenKey);
                almacen.removeItem(this.userKey);
            });
        } catch { /* almacenamiento no disponible */ }
    }

    async login(username, password, recordar = true) {
        const res = await fetch(`${this.baseUrl}/login`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin',
            body: JSON.stringify({ username, password, recordar })
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            throw new Error(data.detail || 'Credenciales incorrectas');
        }
        this.setSession(data.token, data.usuario, recordar);
        return data;
    }

    /** Pregunta al servidor si la sesión guardada sigue vigente. Retorna el usuario o null. */
    async verificarSesion() {
        const res = await fetch(`${this.baseUrl}/verificar-sesion`, {
            credentials: 'same-origin',
            headers: this.getToken() ? { 'Authorization': `Bearer ${this.getToken()}` } : {}
        });
        if (res.status === 401) return null;
        if (!res.ok) throw new Error(`Error del servidor: ${res.status}`);
        const data = await res.json();
        return data.usuario || {};
    }

    async logout() {
        try {
            await fetch(`${this.baseUrl}/logout`, { method: 'POST', credentials: 'same-origin' });
        } catch { /* sin conexión: igual se limpia la sesión local */ }
        this.clearSession();
    }

    async solicitarCodigo(emailOUsername) {
        const res = await fetch(`${this.baseUrl}/solicitar-codigo`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ email_o_username: emailOUsername })
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            throw new Error(data.detail || 'No se pudo generar el código');
        }
        return data;
    }

    async cambiarPassword(email, codigo, nuevaPassword) {
        const res = await fetch(`${this.baseUrl}/verificar-y-cambiar-password`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ email, codigo, nueva_password: nuevaPassword })
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            throw new Error(data.detail || 'Código inválido o expirado');
        }
        return data;
    }
}

/**
 * fetch autenticado para toda la aplicación administrativa.
 * Adjunta la sesión y, si el servidor responde 401 (sesión vencida),
 * avisa a la aplicación para volver a la pantalla de acceso.
 */
async function equiFetch(url, opciones = {}) {
    const headers = Object.assign({}, opciones.headers || {});
    let token = null;
    try {
        token = sessionStorage.getItem('equi_auth_token') || localStorage.getItem('equi_auth_token');
    } catch { /* almacenamiento no disponible */ }
    if (token && !headers['Authorization']) {
        headers['Authorization'] = `Bearer ${token}`;
    }
    const res = await fetch(url, Object.assign({ credentials: 'same-origin' }, opciones, { headers }));
    if (res.status === 401) {
        window.dispatchEvent(new CustomEvent('equi:sesion-expirada'));
    }
    return res;
}

// Exportar al ámbito global para la arquitectura MVVM
window.AuthModel = AuthModel;
window.equiFetch = equiFetch;
