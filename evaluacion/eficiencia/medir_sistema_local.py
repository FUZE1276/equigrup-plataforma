"""
Mide en el mismo equipo, sin teclear contraseñas, el tiempo que tarda el sistema nuevo
en resolver las tareas del benchmark que se consultan por el chat de Equi.

Usa el cliente de pruebas de FastAPI contra la aplicación real (PostgreSQL, ChromaDB y
Ollama del equipo). Crea un usuario temporal de medición con una contraseña aleatoria,
mide y lo elimina al terminar. Agrega las filas a mediciones.csv con el método "Nuevo".

Uso:  .venv\\Scripts\\python.exe evaluacion\\eficiencia\\medir_sistema_local.py --repeticiones 5
"""
import argparse, csv, secrets, sys, time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent.parent
sys.path.insert(0, str(RAIZ))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeticiones", type=int, default=5)
    args = ap.parse_args()

    from fastapi.testclient import TestClient
    import main as app_main
    from app.database.db import SessionLocal
    from app.database import models
    from app.auth import security

    usuario, clave = "medicion_temporal", secrets.token_urlsafe(16)
    s = SessionLocal()
    s.query(models.Usuario).filter_by(username=usuario).delete(); s.commit()
    s.add(models.Usuario(username=usuario, email="medicion@equigrup.local",
                         password_hash=security.hash_password(clave), rol="admin", activo=1))
    s.commit()
    try:
        c = TestClient(app_main.app)
        r = c.post("/api/auth/login", json={"username": usuario, "password": clave})
        if r.status_code != 200:
            sys.exit(f"No se pudo iniciar sesión de medición: {r.text}")
        with open(AQUI / "tareas_benchmark.csv", newline="", encoding="utf-8") as f:
            tareas = [t for t in csv.DictReader(f) if t["consulta_automatica"].strip()]
        nuevas = []
        for t in tareas:
            for rep in range(1, args.repeticiones + 1):
                ini = time.perf_counter()
                resp = c.post("/chat", json={"mensaje": t["consulta_automatica"]})
                seg = round(time.perf_counter() - ini, 2)
                ok = 1 if resp.status_code == 200 and resp.json().get("respuesta") else 0
                nuevas.append({"tarea_id": t["id"], "metodo": "Nuevo", "participante": "Medición automática en el equipo",
                               "repeticion": rep, "tiempo_segundos": seg, "pasos": t["pasos_nuevo"], "exito": ok,
                               "observaciones": f"Consulta por chat: {t['consulta_automatica']}"})
                print(f"{t['id']} rep {rep}: {seg:.2f} s {'OK' if ok else 'FALLÓ'}", flush=True)
        with open(AQUI / "mediciones.csv", "a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["tarea_id", "metodo", "participante", "repeticion",
                                              "tiempo_segundos", "pasos", "exito", "observaciones"])
            w.writerows(nuevas)
        print(f"{len(nuevas)} mediciones agregadas a mediciones.csv")
    finally:
        s.query(models.Usuario).filter_by(username=usuario).delete(); s.commit(); s.close()


if __name__ == "__main__":
    main()
