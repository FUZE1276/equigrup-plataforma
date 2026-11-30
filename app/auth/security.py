"""
Módulo de Seguridad de Equigrup.

Reúne en un solo lugar:
  1. Hash de contraseñas (PBKDF2-HMAC-SHA256 con sal aleatoria por usuario).
     Los hashes antiguos (SHA-256 con sal fija) se siguen aceptando y se
     actualizan automáticamente al nuevo formato en el siguiente inicio de sesión.
  2. Tokens de sesión firmados (HMAC-SHA256) con fecha de expiración.
  3. Limitador de intentos en memoria (login y códigos de verificación).

Solo usa la biblioteca estándar de Python: no agrega dependencias.
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent
_SECRET_FILE = BASE_DIR / "data" / ".secret_key"

# ------------------------------------------------------------------
# 1. CONTRASEÑAS
# ------------------------------------------------------------------
_PBKDF2_ITERACIONES = 240_000
_PREFIJO = "pbkdf2_sha256"
_SAL_LEGADO = "equigrup_auth_secure_2026_"

PASSWORD_MIN_LEN = 6


def hash_password(password: str) -> str:
    """Genera un hash PBKDF2 con sal aleatoria: pbkdf2_sha256$iter$sal$hash."""
    sal = secrets.token_hex(16)
    derivada = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), sal.encode("utf-8"), _PBKDF2_ITERACIONES
    )
    return f"{_PREFIJO}${_PBKDF2_ITERACIONES}${sal}${derivada.hex()}"


def _hash_legado(password: str) -> str:
    """Formato anterior del sistema (SHA-256 con sal fija). Solo para verificar."""
    return hashlib.sha256((_SAL_LEGADO + password.strip()).encode("utf-8")).hexdigest()


def es_hash_legado(password_hash: str) -> bool:
    return not (password_hash or "").startswith(_PREFIJO + "$")


def verificar_password(password: str, password_hash: str) -> bool:
    """Verifica la contraseña contra un hash nuevo (PBKDF2) o antiguo (SHA-256)."""
    if not password or not password_hash:
        return False
    if es_hash_legado(password_hash):
        return hmac.compare_digest(_hash_legado(password), password_hash)
    try:
        _, iteraciones, sal, esperado = password_hash.split("$", 3)
        derivada = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), sal.encode("utf-8"), int(iteraciones)
        )
        return hmac.compare_digest(derivada.hex(), esperado)
    except (ValueError, TypeError):
        return False


# ------------------------------------------------------------------
# 2. TOKENS DE SESIÓN FIRMADOS
# ------------------------------------------------------------------
SESSION_COOKIE = "equi_session"
SESSION_HORAS = int(os.getenv("SESSION_HOURS", "12"))


def _obtener_clave_secreta() -> bytes:
    """
    Usa SECRET_KEY del .env si existe. Si no, genera una clave aleatoria y la
    guarda en data/.secret_key para que las sesiones sobrevivan a los reinicios.
    """
    clave_env = os.getenv("SECRET_KEY", "").strip()
    if clave_env:
        return clave_env.encode("utf-8")
    try:
        if _SECRET_FILE.exists():
            contenido = _SECRET_FILE.read_text(encoding="utf-8").strip()
            if contenido:
                return contenido.encode("utf-8")
        _SECRET_FILE.parent.mkdir(parents=True, exist_ok=True)
        nueva = secrets.token_hex(32)
        _SECRET_FILE.write_text(nueva, encoding="utf-8")
        return nueva.encode("utf-8")
    except OSError:
        # Sin permisos de escritura: clave válida solo durante esta ejecución.
        return secrets.token_hex(32).encode("utf-8")


_CLAVE = _obtener_clave_secreta()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64_dec(texto: str) -> bytes:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


def crear_token_sesion(usuario_id: int, username: str, horas: int | None = None) -> str:
    """Crea un token firmado con el id del usuario y su fecha de expiración."""
    expira = int(time.time()) + int((horas or SESSION_HORAS) * 3600)
    carga = _b64(json.dumps({"uid": usuario_id, "usr": username, "exp": expira}).encode("utf-8"))
    firma = _b64(hmac.new(_CLAVE, carga.encode("ascii"), hashlib.sha256).digest())
    return f"{carga}.{firma}"


def validar_token_sesion(token: str | None) -> dict | None:
    """Devuelve los datos del token si la firma es válida y no ha expirado."""
    if not token or "." not in token:
        return None
    try:
        carga, firma = token.rsplit(".", 1)
        esperada = _b64(hmac.new(_CLAVE, carga.encode("ascii"), hashlib.sha256).digest())
        if not hmac.compare_digest(firma, esperada):
            return None
        datos = json.loads(_b64_dec(carga))
        if int(datos.get("exp", 0)) < int(time.time()):
            return None
        return datos
    except (ValueError, TypeError, UnicodeError):
        return None


# ------------------------------------------------------------------
# 3. LIMITADOR DE INTENTOS (anti fuerza bruta)
# ------------------------------------------------------------------
class LimitadorIntentos:
    """Bloquea temporalmente una clave (IP + usuario) tras varios intentos fallidos."""

    def __init__(self, max_intentos: int = 5, ventana_seg: int = 600):
        self.max_intentos = max_intentos
        self.ventana_seg = ventana_seg
        self._fallos: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def _vigentes(self, clave: str, ahora: float) -> list[float]:
        vigentes = [t for t in self._fallos.get(clave, []) if ahora - t < self.ventana_seg]
        if vigentes:
            self._fallos[clave] = vigentes
        else:
            self._fallos.pop(clave, None)
        return vigentes

    def segundos_bloqueo(self, clave: str) -> int:
        """0 si puede intentar; en otro caso, los segundos que faltan para desbloquear."""
        ahora = time.time()
        with self._lock:
            vigentes = self._vigentes(clave, ahora)
            if len(vigentes) < self.max_intentos:
                return 0
            return max(1, int(self.ventana_seg - (ahora - vigentes[0])))

    def registrar_fallo(self, clave: str) -> None:
        ahora = time.time()
        with self._lock:
            self._vigentes(clave, ahora)
            self._fallos.setdefault(clave, []).append(ahora)

    def limpiar(self, clave: str) -> None:
        with self._lock:
            self._fallos.pop(clave, None)


limitador_login = LimitadorIntentos(max_intentos=5, ventana_seg=600)
limitador_codigo = LimitadorIntentos(max_intentos=5, ventana_seg=900)


def enmascarar_email(email: str) -> str:
    """usuario@gmail.com -> us*****@gmail.com (para mostrar sin exponer el correo)."""
    if not email or "@" not in email:
        return email or ""
    usuario, dominio = email.split("@", 1)
    visible = usuario[:2] if len(usuario) > 2 else usuario[:1]
    return f"{visible}{'*' * max(3, len(usuario) - len(visible))}@{dominio}"
