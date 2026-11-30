"""
Demostración de la búsqueda inteligente de proyectos y de la clasificación de consultas
que usa el asistente Equi. Solo lee la base de datos (no modifica nada).

Uso:  .venv\\Scripts\\python.exe tests\\test_smart_search.py
"""
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.database.db import SessionLocal
from app.database.crud import buscar_proyectos_por_texto, contar_proyectos_por_estado, detectar_filtro_estado
from app.agent.agent import clasificar_consulta


def main():
    db = SessionLocal()
    print("Resumen del catálogo:", contar_proyectos_por_estado(db))

    queries = [
        '¿Qué Información técnica y trabajos tenemos registrados sobre "Montaje de Compresores en Planta Reficar"?',
        '¿Qué proyectos tenemos en Reficar?',
        'Dime información sobre el proyecto #1',
        '¿Qué trabajos hay de Veolia en Bquilla?',
        'Obras con bomba booster',
        '¿Qué proyectos están en ejecución?',
        '¿Hay proyectos planificados?',
        # Teóricas: deben ir a los manuales (RAG), no al catálogo de proyectos
        '¿Cómo se prepara el grout Chockfast Red y cuál es su tiempo de curado?',
        '¿Cuál es el proceso de curado del grout epóxico?',
    ]

    for q in queries:
        modo = clasificar_consulta(q)
        print(f"\nConsulta: {q}")
        print(f"  Modo: {modo} | Filtro de estado: {detectar_filtro_estado(q) or 'ninguno'}")
        if modo == "tecnico":
            print("  -> Se responde con los manuales técnicos (RAG).")
            continue
        res = buscar_proyectos_por_texto(db, q)
        print(f"  Resultados: {len(res)}")
        for p in res[:8]:
            print(f"  -> [#{p.id}] {p.titulo} | {p.cliente} | {p.ubicacion} | {p.estado}")

    db.close()


if __name__ == "__main__":
    main()
