/**
 * EQUIGRUP MVVM - VIEWMODEL: AuthViewModel
 * Responsabilidad: Manejo del estado reactivo de autenticación, control de vistas de login/recuperación y validaciones.
 */
class AuthViewModel {
    constructor(authModel) {
        this.model = authModel || new AuthModel();
        this.isAuthenticated = false;
        this.currentUser = null;
        this.activeAuthView = 'login'; // 'login' | 'recuperar' | 'cambiar'
        this.sessionMessage = '';      // aviso para la pantalla de acceso (ej. sesión expirada)
        this.listeners = [];

        // Cualquier respuesta 401 del servidor devuelve al usuario a la pantalla de acceso
        window.addEventListener('equi:sesion-expirada', () => this.handleSessionExpired());
    }

    subscribe(listener) {
        this.listeners.push(listener);
    }

    notify() {
        this.listeners.forEach(cb => cb(this));
    }

    init() {
        const token = this.model.getToken();
        const user = this.model.getUser();
        if (token) {
            this.isAuthenticated = true;
            this.currentUser = user || { nombre_completo: 'Freddy', username: 'freddy' };
        } else {
            this.isAuthenticated = false;
            this.currentUser = null;
            this.activeAuthView = 'login';
        }
        this.notify();

        // La sesión guardada se confirma con el servidor (puede haber expirado)
        if (token) {
            this.model.verificarSesion()
                .then(usuario => {
                    if (usuario === null) {
                        this.handleSessionExpired();
                    } else if (usuario.username) {
                        this.currentUser = usuario;
                        this.notify();
                    }
                })
                .catch(e => console.warn('No se pudo verificar la sesión:', e));
        }
    }

    handleSessionExpired() {
        if (!this.isAuthenticated) return;
        this.model.clearSession();
        this.isAuthenticated = false;
        this.currentUser = null;
        this.activeAuthView = 'login';
        this.sessionMessage = 'Tu sesión expiró o no es válida. Inicia sesión nuevamente.';
        this.notify();
    }

    switchView(viewName) {
        this.activeAuthView = viewName;
        this.notify();
    }

    async login(username, password, recordar = true) {
        if (!username || !password) {
            throw new Error('Por favor ingresa tu usuario y contraseña.');
        }
        const data = await this.model.login(username, password, recordar);
        this.sessionMessage = '';
        this.isAuthenticated = true;
        this.currentUser = data.usuario || { nombre_completo: username, username: username };
        this.notify();
        return data;
    }

    async requestOtp(emailOUsername) {
        if (!emailOUsername) {
            throw new Error('Por favor ingresa tu correo o nombre de usuario.');
        }
        const data = await this.model.solicitarCodigo(emailOUsername);
        this.activeAuthView = 'cambiar';
        this.notify();
        return data;
    }

    async resetPassword(email, codigo, nuevaPass, confirmarPass) {
        if (!codigo || codigo.length < 6) {
            throw new Error('Por favor ingresa el código completo de 6 dígitos.');
        }
        if (nuevaPass !== confirmarPass) {
            throw new Error('Las contraseñas no coinciden. Verifícalas.');
        }
        if (nuevaPass.length < 6) {
            throw new Error('La nueva contraseña debe tener al menos 6 caracteres.');
        }

        const data = await this.model.cambiarPassword(email, codigo, nuevaPass);
        return data;
    }

    logout() {
        this.model.logout();
        this.sessionMessage = '';
        this.isAuthenticated = false;
        this.currentUser = null;
        this.activeAuthView = 'login';
        this.notify();
    }
}

// Exportar al ámbito global para la arquitectura MVVM
window.AuthViewModel = AuthViewModel;

