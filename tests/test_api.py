"""
Pruebas automáticas de la API de Equigrup (no requieren el servidor encendido ni Ollama).

Uso (desde la carpeta del proyecto):
    .venv\\Scripts\\python.exe tests\\test_api.py

Trabajan sobre una base PostgreSQL de PRUEBAS, separada de la real: por defecto la
misma base configurada en el .env con el sufijo "_test" (por ejemplo equigrup_test),
o la indicada en TEST_DATABASE_URL. Se crea si no existe y se vacía en cada ejecución;
por seguridad, su nombre debe terminar en "_test". La base real no se modifica.
Los archivos de prueba que se suben a data/uploads se eliminan al terminar.
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

for _flujo in (sys.stdout, sys.stderr):  # la consola de Windows no siempre usa UTF-8
    try:
        _flujo.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.chdir(BASE_DIR)

_tmp = Path(tempfile.mkdtemp(prefix="equigrup_test_"))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(BASE_DIR / ".env")
from sqlalchemy.engine import make_url  # noqa: E402

from app.database.config import construir_database_url  # noqa: E402


def _preparar_base_de_pruebas() -> str:
    url = make_url(construir_database_url(os.getenv("TEST_DATABASE_URL")) if os.getenv("TEST_DATABASE_URL")
                   else construir_database_url())
    if not os.getenv("TEST_DATABASE_URL"):
        url = url.set(database=f"{url.database}_test")
    if not url.database.endswith("_test"):
        sys.exit("Por seguridad, la base de pruebas debe llamarse '<algo>_test'.")
    import psycopg
    admin = url.set(database="postgres").render_as_string(hide_password=False).replace("+psycopg", "")
    try:
        with psycopg.connect(admin, autocommit=True) as conn:
            if not conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (url.database,)).fetchone():
                conn.execute(f'CREATE DATABASE "{url.database}"')
    except psycopg.Error as e:
        print(f"Aviso: no se pudo verificar/crear la base de pruebas ({e}). Se intentará usarla directamente.")
    return url.render_as_string(hide_password=False)


os.environ["DATABASE_URL"] = _preparar_base_de_pruebas()
from app.database.db import Base, engine as _engine_pruebas, init_db as _init_db  # noqa: E402
from app.database import models as _models  # noqa: E402,F401

if not (_engine_pruebas.url.database or "").endswith("_test"):  # nunca borrar la base real
    sys.exit(f"ABORTADO: el motor apunta a '{_engine_pruebas.url.database}', no a una base de pruebas.")
Base.metadata.drop_all(bind=_engine_pruebas)  # base de pruebas limpia en cada ejecución
_init_db()

from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402
from app.agent import agent  # noqa: E402
from app.auth import security  # noqa: E402
from app.database import crud  # noqa: E402
from app.database.db import SessionLocal  # noqa: E402
from app.database.models import CodigoRecuperacion, Usuario  # noqa: E402

USUARIO, CLAVE = "qa_equigrup", "ClaveQA2026"
aprobadas = 0
subidos: list[str] = []


def check(condicion, descripcion):
    global aprobadas
    if not condicion:
        raise AssertionError(f"FALLÓ: {descripcion}")
    aprobadas += 1
    print(f"  ✔ {descripcion}")


def preparar_usuario():
    db = SessionLocal()
    db.add(Usuario(username=USUARIO, email="qa@equigrup.test", password_hash=crud.hash_password(CLAVE),
                   nombre_completo="Usuario QA", rol="admin", activo=1))
    db.commit()
    db.close()


def ultimo_codigo(email):
    db = SessionLocal()
    fila = db.query(CodigoRecuperacion).filter(CodigoRecuperacion.email == email,
                                               CodigoRecuperacion.usado == 0).order_by(CodigoRecuperacion.id.desc()).first()
    db.close()
    return fila.codigo


def main_test():
    preparar_usuario()
    agent.obtener_cliente_ollama = lambda: None  # las pruebas usan el modo sin IA (determinista)
    # Durante las pruebas no se envían correos reales
    main.enviar_codigo_verificacion_email = lambda destinatario, codigo: {"enviado": True, "modo": "prueba"}
    c = TestClient(main.app)

    print("\n[1] Sitio público")
    check(c.get("/").status_code == 200, "el portal institucional carga")
    check(c.get("/admin").status_code == 200, "el panel administrativo carga")
    check(isinstance(c.get("/api/blog").json(), list), "el blog público responde una lista")
    total_inicial = len(c.get("/api/proyectos").json())
    check(total_inicial >= 0, f"el catálogo público responde ({total_inicial} proyectos)")

    print("\n[2] Rutas protegidas sin sesión")
    for metodo, ruta in [("post", "/api/proyectos"), ("put", "/api/proyectos/1"), ("delete", "/api/proyectos/1"),
                         ("post", "/api/upload"), ("post", "/api/blog/publicar"), ("delete", "/api/blog/1"),
                         ("post", "/chat"), ("get", "/api/auth/verificar-sesion"),
                         ("get", "/api/contratos"), ("post", "/api/contratos"), ("get", "/api/herramientas"),
                         ("post", "/api/herramientas"), ("get", "/api/inventario"), ("post", "/api/inventario"),
                         ("post", "/api/inventario/1/movimientos"), ("get", "/api/proyectos/1/recursos")]:
        extra = {"json": {"titulo": "x y z", "mensaje": "hola"}} if metodo in ("post", "put") else {}
        check(getattr(c, metodo)(ruta, **extra).status_code == 401, f"{metodo.upper()} {ruta} exige iniciar sesión")
    check(c.get("/api/documentos/cualquier.pdf").status_code == 401, "los documentos técnicos exigen sesión")

    print("\n[3] Inicio de sesión")
    check(c.post("/api/auth/login", json={"username": USUARIO, "password": "incorrecta"}).status_code == 401,
          "rechaza una contraseña incorrecta")
    r = c.post("/api/auth/login", json={"username": USUARIO.upper(), "password": CLAVE})
    check(r.status_code == 200 and r.json()["token"], "acepta credenciales válidas (sin distinguir mayúsculas)")
    check(c.get("/api/auth/verificar-sesion").json()["usuario"]["username"] == USUARIO, "la sesión queda activa")
    falso = TestClient(main.app)
    check(falso.get("/api/auth/verificar-sesion", headers={"Authorization": "Bearer token_inventado"}).status_code == 401,
          "rechaza tokens falsificados")

    print("\n[4] Documentos y seguridad de archivos")
    for intento in ["../../.env", "..%2F..%2Fmain.py", "../equigrup.db"]:
        r = c.get("/api/documentos/" + intento)
        check(r.status_code == 404, f"bloquea el acceso a archivos fuera de documents/ ({intento})")
    r = c.get("/api/documentos/<script>alert(1)</script>.pdf")
    check("<script>alert" not in r.text, "la página de 'documento no encontrado' escapa el nombre")

    print("\n[5] Proyectos (CRUD)")
    check(c.post("/api/proyectos", json={"titulo": "  "}).status_code == 422, "no permite proyectos sin título")
    r = c.post("/api/proyectos", json={"titulo": " Proyecto QA automático ", "cliente": "UTS", "estado": "completado"})
    proyecto = r.json()["proyecto"]
    pid = proyecto["id"]
    check(proyecto["titulo"] == "Proyecto QA automático" and proyecto["estado"] == "Completado",
          "crea el proyecto, limpia espacios y normaliza el estado")
    r = c.put(f"/api/proyectos/{pid}", json={"estado": "En ejecución", "id": 99999, "cliente": "Ecopetrol"})
    check(r.json()["proyecto"]["id"] == pid and r.json()["proyecto"]["cliente"] == "Ecopetrol",
          "actualiza solo los campos permitidos (el id no se puede alterar)")
    check(c.put("/api/proyectos/999999", json={"estado": "Completado"}).status_code == 404, "404 si el proyecto no existe")

    print("\n[6] Subida de archivos")
    r = c.post("/api/upload", files={"archivo": ("pagina.html", b"<script>", "text/html")})
    check(r.status_code == 400, "rechaza tipos de archivo peligrosos (.html)")
    r = c.post("/api/upload", files={"archivo": ("../../foto qa equigrup.PNG", b"\x89PNG-qa", "image/png")},
               data={"titulo": "Foto QA", "proyecto_id": str(pid)})
    url = r.json()["url"]
    subidos.append(url)
    check(r.status_code == 200 and url.startswith("/uploads/foto_qa_equigrup") and ".." not in url,
          "guarda el archivo con un nombre seguro dentro de data/uploads")
    check(c.get(url).content == b"\x89PNG-qa", "el archivo subido se puede abrir")
    check(c.get(f"/api/proyectos/{pid}").json()["imagen_url"] == url, "la primera imagen queda como foto del proyecto")

    print("\n[7] Blog y banner")
    r = c.post("/api/blog/publicar", data={"titulo": "Publicación QA", "contenido": "Contenido", "es_banner": "true",
                                           "proyecto_id": str(pid)})
    pub = r.json()["publicacion"]
    check(r.status_code == 200 and pub["es_banner"] and pub["multimedia_url"] == url,
          "publica en el blog y hereda la imagen del proyecto vinculado")
    r = c.put(f"/api/blog/{pub['id']}", json={"titulo": "Publicación QA editada", "es_banner": False})
    check(r.json()["publicacion"]["titulo"] == "Publicación QA editada" and not r.json()["publicacion"]["es_banner"],
          "edita la publicación")
    check(c.post(f"/api/blog/{pub['id']}/toggle-banner").json()["es_banner"] is True, "alterna el banner")

    print("\n[8] Asistente Equi (modo sin IA)")
    casos = {
        "¿Qué proyectos están en ejecución?": "proyectos",
        "¿Cuál es el proceso de curado del grout epóxico?": "tecnico",
        "¿Cómo se prepara el grout Chockfast Red?": "tecnico",
        f"Dime información sobre el proyecto #{pid}": "proyectos",
    }
    for pregunta, esperado in casos.items():
        check(agent.clasificar_consulta(pregunta) == esperado, f"clasifica como '{esperado}': {pregunta}")
    r = c.post("/chat", json={"mensaje": f"Dime información sobre el proyecto #{pid}"})
    check(r.status_code == 200 and "Proyecto QA automático" in r.json()["respuesta"],
          "responde con los datos reales del proyecto aunque Ollama esté apagado")
    r = c.post("/chat", json={"mensaje": f"Cambia el estado del proyecto #{pid} a Completado"})
    check("actualizado exitosamente" in r.json()["respuesta"]
          and c.get(f"/api/proyectos/{pid}").json()["estado"] == "Completado",
          "ejecuta el cambio de estado pedido por chat")

    print("\n[8b] Gestión empresarial: contratos, herramientas e inventario")
    r = c.post("/api/contratos", json={"numero": "OC QA-001", "cliente": "Cliente QA", "valor": 1500000,
                                        "fecha_inicio": "2026-01-10", "fecha_fin": "2026-03-10", "proyectos_ids": [pid]})
    contrato = r.json().get("contrato", {})
    check(r.status_code == 201 and contrato.get("total_proyectos") == 1, "registra un contrato y lo vincula a un proyecto")
    check(c.get(f"/api/proyectos/{pid}").json()["contrato_numero"] == "OC QA-001", "el proyecto muestra su contrato")
    check(c.post("/api/contratos", json={"numero": "OC QA-001", "cliente": "Otro"}).status_code == 409,
          "no permite números de contrato duplicados")
    check(c.post("/api/contratos", json={"numero": "OC QA-002", "cliente": "X", "fecha_inicio": "2026-05-01",
                                          "fecha_fin": "2026-01-01"}).status_code == 400,
          "rechaza una fecha de terminación anterior a la de inicio")
    check(c.post("/api/contratos", json={"numero": "OC QA-003", "cliente": "X", "estado": "Inventado"}).status_code == 400,
          "valida el estado del contrato")
    check(c.put(f"/api/proyectos/{pid}", json={"contrato_id": 999999}).status_code == 400,
          "no permite vincular un proyecto a un contrato inexistente")

    r = c.post("/api/herramientas", json={"nombre": "Alineador QA", "categoria": "Alineación láser", "marca": "SKF",
                                           "proxima_calibracion": "2099-12-31"})
    herr = r.json().get("herramienta", {})
    check(r.status_code == 201 and herr.get("codigo", "").startswith("HER-") and herr["estado"] == "Disponible",
          "registra una herramienta con código automático")
    r = c.post(f"/api/herramientas/{herr['id']}/asignar", json={"proyecto_id": pid, "responsable": "Técnico QA"})
    check(r.status_code == 201 and c.get(f"/api/herramientas/{herr['id']}").json()["estado"] == "Asignada",
          "asigna la herramienta a un proyecto y la marca como asignada")
    check(c.post(f"/api/herramientas/{herr['id']}/asignar", json={"proyecto_id": pid}).status_code == 400,
          "impide asignar dos veces la misma herramienta")
    check(c.delete(f"/api/herramientas/{herr['id']}").status_code == 400, "impide eliminar una herramienta asignada")
    r = c.post(f"/api/herramientas/{herr['id']}/devolver", json={"estado_final": "Disponible"})
    check(r.status_code == 200 and c.get(f"/api/herramientas/{herr['id']}").json()["estado"] == "Disponible",
          "registra la devolución y la herramienta queda disponible")
    vencida = c.post("/api/herramientas", json={"nombre": "Torquímetro QA", "categoria": "Torque",
                                                "fecha_calibracion": "2020-01-01", "proxima_calibracion": "2021-01-01"}).json()["herramienta"]
    check(c.post(f"/api/herramientas/{vencida['id']}/asignar", json={"proyecto_id": pid}).status_code == 400,
          "no asigna herramientas con la calibración vencida")
    check(c.post(f"/api/herramientas/{herr['id']}/asignar", json={"proyecto_id": pid}).status_code == 201,
          "la herramienta devuelta se puede volver a asignar")

    r = c.post("/api/inventario", json={"nombre": "Grout QA", "categoria": "Grout epóxico", "unidad": "kit",
                                         "cantidad": 10, "stock_minimo": 3})
    item = r.json().get("item", {})
    check(r.status_code == 201 and item.get("cantidad") == 10 and item["codigo"].startswith("MAT-"),
          "registra un material con su saldo inicial")
    r = c.post(f"/api/inventario/{item['id']}/movimientos", json={"tipo": "Salida", "cantidad": 8, "proyecto_id": pid})
    check(r.status_code == 201 and r.json()["item"]["cantidad"] == 2 and r.json()["item"]["bajo_stock"],
          "descuenta el consumo del proyecto y alerta el bajo stock")
    check(c.post(f"/api/inventario/{item['id']}/movimientos", json={"tipo": "Salida", "cantidad": 5}).status_code == 400,
          "no permite retirar más de lo que hay en bodega")
    check(c.put(f"/api/inventario/{item['id']}", json={"cantidad": 99}).status_code == 400,
          "la cantidad solo cambia mediante movimientos")
    check([i["id"] for i in c.get("/api/inventario?bajo_stock=true").json()] == [item["id"]],
          "filtra los materiales con bajo stock")
    r = c.post(f"/api/inventario/{item['id']}/movimientos", json={"tipo": "Ajuste", "cantidad": 6})
    check(r.json()["item"]["cantidad"] == 6, "el ajuste fija el stock al conteo físico")

    rec = c.get(f"/api/proyectos/{pid}/recursos").json()
    check(rec["contrato"]["numero"] == "OC QA-001" and rec["herramientas"][0]["herramienta"] == "Alineador QA"
          and rec["materiales_consumidos"][0]["cantidad"] == 8,
          "la vista del proyecto integra su contrato, herramientas y materiales consumidos")
    r = c.post("/chat", json={"mensaje": "¿Cuánto stock hay de Grout QA?"})
    check("Grout QA" in r.json()["respuesta"] and "6" in r.json()["respuesta"], "Equi consulta el inventario real")
    r = c.post("/chat", json={"mensaje": "¿Qué contratos tenemos con Cliente QA?"})
    check("OC QA-001" in r.json()["respuesta"], "Equi consulta los contratos")
    r = c.post("/chat", json={"mensaje": "¿Qué herramientas están asignadas?"})
    check("Alineador QA" in r.json()["respuesta"], "Equi informa qué herramientas están asignadas")
    check(agent.clasificar_consulta("¿Qué herramientas se necesitan para alinear una bomba?") == "tecnico",
          "las preguntas técnicas sobre herramientas siguen yendo a los manuales")
    resumen = c.get("/api/gestion/resumen").json()
    check(resumen["contratos"]["total"] >= 1 and resumen["inventario"]["bajo_stock"] == 0,
          "el resumen de gestión refleja los datos")

    print("\n[9] Recuperación de contraseña")
    check(c.post("/api/auth/solicitar-codigo", json={"email_o_username": "nadie@otro.com"}).status_code == 404,
          "no genera códigos para cuentas inexistentes")
    r = c.post("/api/auth/solicitar-codigo", json={"email_o_username": USUARIO})
    check(r.status_code == 200 and "*" in r.json()["email"], "genera el código y enmascara el correo")
    codigo = ultimo_codigo("qa@equigrup.test")
    cuerpo = {"email": USUARIO, "codigo": codigo, "nueva_password": "abc"}
    check(c.post("/api/auth/verificar-y-cambiar-password", json=cuerpo).status_code == 400, "exige contraseña de 6+ caracteres")
    cuerpo["nueva_password"] = "NuevaClaveQA1"
    check(c.post("/api/auth/verificar-y-cambiar-password", json=cuerpo).status_code == 200, "cambia la contraseña con el código")
    check(c.post("/api/auth/verificar-y-cambiar-password", json=cuerpo).status_code == 400, "el código no se puede reutilizar")
    check(c.post("/api/auth/login", json={"username": USUARIO, "password": "NuevaClaveQA1"}).status_code == 200,
          "permite ingresar con la nueva contraseña")

    print("\n[10] Limpieza")
    check(c.delete(f"/api/blog/{pub['id']}").status_code == 200, "elimina la publicación de prueba")
    check(c.delete(f"/api/proyectos/{pid}").status_code == 200, "elimina el proyecto de prueba")
    check(c.get(f"/api/herramientas/{herr['id']}").json()["estado"] == "Disponible",
          "al eliminar el proyecto, sus herramientas prestadas vuelven a quedar disponibles")
    check(c.get(f"/api/inventario/{item['id']}").json()["movimientos"][0]["proyecto_id"] is None,
          "el historial de movimientos se conserva aunque se elimine el proyecto")
    check(c.delete(f"/api/contratos/{contrato['id']}").status_code == 200, "elimina el contrato de prueba")
    check(len(c.get("/api/proyectos").json()) == total_inicial, "el catálogo vuelve a su tamaño inicial")
    c.post("/api/auth/logout")
    check(c.get("/api/auth/verificar-sesion").status_code == 401, "cerrar sesión invalida el acceso")


if __name__ == "__main__":
    try:
        main_test()
        print(f"\n✅ {aprobadas} verificaciones aprobadas. El sistema funciona correctamente.")
    finally:
        security.limitador_login._fallos.clear()
        for url in subidos:
            (BASE_DIR / "data" / "uploads" / Path(url).name).unlink(missing_ok=True)
        try:
            from app.database.db import engine
            engine.dispose()
        except Exception:
            pass
        shutil.rmtree(_tmp, ignore_errors=True)
