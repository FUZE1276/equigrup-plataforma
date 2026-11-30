"""
Prueba de extremo a extremo contra el SERVIDOR ENCENDIDO: inicia sesión, publica en el
blog, verifica que aparece en /api/blog y elimina la publicación de prueba.

Uso:
    1. Inicia el servidor (iniciar_servidor.bat).
    2. En otra terminal:  .venv\\Scripts\\python.exe tests\\test_pipeline.py

Credenciales: variables de entorno EQUI_USER y EQUI_PASSWORD (si no existen, se preguntan).
"""
import getpass
import json
import os
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path


def _puerto():
    if os.getenv("PORT"):
        return os.getenv("PORT")
    env = Path(__file__).resolve().parent.parent / ".env"
    if env.exists():
        for linea in env.read_text(encoding="utf-8").splitlines():
            if linea.strip().startswith("PORT="):
                return linea.split("=", 1)[1].strip() or "8080"
    return "8080"


BASE = f"http://127.0.0.1:{_puerto()}"
navegador = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))


def pedir(ruta, metodo="GET", datos=None, headers=None):
    req = urllib.request.Request(BASE + ruta, data=datos, headers=headers or {}, method=metodo)
    with navegador.open(req, timeout=30) as resp:
        return json.loads(resp.read())


def test():
    usuario = os.getenv("EQUI_USER") or input("Usuario administrador: ").strip()
    clave = os.getenv("EQUI_PASSWORD") or getpass.getpass("Contraseña: ")

    # 0. Iniciar sesión (la cookie de sesión queda guardada en 'navegador')
    res = pedir("/api/auth/login", "POST",
                json.dumps({"username": usuario, "password": clave}).encode("utf-8"),
                {"Content-Type": "application/json"})
    print("0. Sesión iniciada:", res.get("mensaje"))

    # 1. Publicar en el blog
    boundary = '----WebKitFormBoundary7MA4YWxkTrZu0gW'
    fields = {
        'titulo': 'Prueba de Publicación en Tiempo Real - Bomba Sulzer Reficar',
        'resumen': 'Validación del sistema autogestionable y reflejo inmediato en el Blog y Banner.',
        'contenido': 'Se realizó el montaje y verificación de soleplates con resina Chockfast Red.',
        'categoria': 'Grout Chockfast & Monolitismo',
        'es_banner': 'true',
        'autor': 'Ing. Fredy Sierra - Equigrup'
    }
    parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n' for k, v in fields.items()]
    parts.append(f'--{boundary}--\r\n')
    res = pedir("/api/blog/publicar", "POST", ''.join(parts).encode('utf-8'),
                {'Content-Type': f'multipart/form-data; boundary={boundary}'})
    print('1. Respuesta de Publicación:', res.get('mensaje'))
    new_id = res['publicacion']['id']
    print(f'   Post ID #{new_id} creado con éxito.')

    # 2. Verificar que se lee en /api/blog
    posts = pedir("/api/blog")
    found = [p for p in posts if p['id'] == new_id]
    print('2. ¿Post encontrado en /api/blog?:', bool(found))
    if found:
        p = found[0]
        print(f'   Título: {p["titulo"]}')
        print(f'   Categoría: {p["categoria"]}')
        print(f'   Es Banner: {p["es_banner"]}')
        print(f'   Autor: {p["autor"]}')

    # 3. Eliminar post de prueba
    print('3. Limpieza:', pedir(f"/api/blog/{new_id}", "DELETE"))


if __name__ == '__main__':
    test()
