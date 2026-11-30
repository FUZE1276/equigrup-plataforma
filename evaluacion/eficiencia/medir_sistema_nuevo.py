"""
Mide automáticamente el tiempo que tarda el sistema nuevo en resolver las tareas
del benchmark que se pueden consultar por el chat de Equi (columna
consulta_automatica de tareas_benchmark.csv) y agrega las mediciones a
mediciones.csv con el método "Nuevo".

Requisitos: el servidor encendido (y Ollama, si se quiere medir con IA) y un
usuario administrador.

Uso:
    python evaluacion/eficiencia/medir_sistema_nuevo.py --usuario freddy --repeticiones 5
    python evaluacion/eficiencia/medir_sistema_nuevo.py --url http://127.0.0.1:8080 --usuario freddy

La contraseña se pide por consola (no se guarda). Las tareas del proceso
anterior no se pueden automatizar: se cronometran a mano con el mismo
procedimiento y se registran en mediciones.csv (método "Anterior").
"""
import argparse
import csv
import getpass
import sys
import time
from pathlib import Path

import requests

AQUI = Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default="http://127.0.0.1:8080")
    ap.add_argument("--usuario", required=True)
    ap.add_argument("--repeticiones", type=int, default=5)
    ap.add_argument("--participante", default="Medición automática")
    args = ap.parse_args()

    sesion = requests.Session()
    r = sesion.post(f"{args.url}/api/auth/login",
                    json={"username": args.usuario, "password": getpass.getpass("Contraseña: "), "recordar": False})
    if r.status_code != 200:
        sys.exit(f"No se pudo iniciar sesión: {r.text}")

    with open(AQUI / "tareas_benchmark.csv", newline="", encoding="utf-8") as f:
        tareas = [t for t in csv.DictReader(f) if t["consulta_automatica"].strip()]

    nuevas = []
    for t in tareas:
        for rep in range(1, args.repeticiones + 1):
            inicio = time.perf_counter()
            resp = sesion.post(f"{args.url}/chat", json={"mensaje": t["consulta_automatica"]}, timeout=600)
            segundos = round(time.perf_counter() - inicio, 2)
            exito = 1 if resp.status_code == 200 and resp.json().get("respuesta") else 0
            nuevas.append({"tarea_id": t["id"], "metodo": "Nuevo", "participante": args.participante,
                           "repeticion": rep, "tiempo_segundos": segundos, "pasos": t["pasos_nuevo"], "exito": exito,
                           "observaciones": f"Consulta por chat: {t['consulta_automatica']}"})
            print(f"{t['id']} rep {rep}: {segundos:.2f} s  {'OK' if exito else 'FALLÓ'}")

    destino = AQUI / "mediciones.csv"
    with open(destino, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["tarea_id", "metodo", "participante", "repeticion", "tiempo_segundos",
                                          "pasos", "exito", "observaciones"])
        w.writerows(nuevas)
    print(f"\n{len(nuevas)} mediciones agregadas a {destino}")


if __name__ == "__main__":
    main()
