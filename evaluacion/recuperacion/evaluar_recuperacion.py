"""
Evaluación de la precisión de recuperación del asistente Equi (componente RAG).

Para cada pregunta del conjunto de referencia (conjunto_referencia.json) consulta
la base vectorial exactamente igual que lo hace Equi (app.rag.buscar_contexto) y
compara los documentos recuperados con los documentos relevantes esperados.

Métricas (k = número de fragmentos recuperados por pregunta, por defecto 4, el
mismo valor que usa Equi):
  - Tasa de acierto (Hit@k): la pregunta recupera al menos un documento relevante.
  - Precisión@k: fragmentos recuperados que pertenecen a un documento relevante / k.
  - Recall@k: documentos relevantes esperados que aparecen entre los recuperados /
    documentos relevantes esperados (cada clave del conjunto cuenta como uno).
  - F1@k: media armónica de Precisión@k y Recall@k.
  - MRR: promedio de 1/posición del primer fragmento relevante.

Uso (desde la carpeta del proyecto, con la base vectorial construida):
    python evaluacion/recuperacion/evaluar_recuperacion.py
    python evaluacion/recuperacion/evaluar_recuperacion.py --k 4 --solo-validados

Resultados: evaluacion/recuperacion/resultados/ (detalle CSV, resumen JSON y
tabla Markdown lista para el informe), con fecha y hora de ejecución.
"""
import argparse
import csv
import json
import statistics
import sys
import time
import unicodedata
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent.parent
sys.path.insert(0, str(RAIZ))


def normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFD", str(texto or ""))
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn").lower()
    for ch in "_-.,()&":
        texto = texto.replace(ch, " ")
    return " ".join(texto.split())


def es_relevante(documento: str, claves: list[str]) -> str | None:
    """Devuelve la clave relevante que coincide con el nombre del documento recuperado."""
    nombre = normalizar(Path(documento).stem)
    for clave in claves:
        if normalizar(clave) in nombre:
            return clave
    return None


def evaluar_item(fragmentos: list[dict], claves: list[str], k: int) -> dict:
    docs = [f.get("documento", "") for f in fragmentos[:k]]
    coincidencias = [es_relevante(d, claves) for d in docs]
    relevantes = sum(1 for c in coincidencias if c)
    claves_halladas = {c for c in coincidencias if c}
    precision = relevantes / k if k else 0.0
    recall = len(claves_halladas) / len(claves) if claves else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    primera = next((i + 1 for i, c in enumerate(coincidencias) if c), None)
    return {
        "hit": 1 if relevantes else 0, "precision": precision, "recall": recall, "f1": f1,
        "rr": 1 / primera if primera else 0.0, "posicion_primer_relevante": primera or "",
        "documentos_recuperados": " | ".join(docs),
    }


def resumir(filas: list[dict]) -> dict:
    def media(campo):
        return round(statistics.mean(f[campo] for f in filas), 4) if filas else 0.0
    return {
        "preguntas": len(filas), "hit_rate": media("hit"), "precision_media": media("precision"),
        "recall_medio": media("recall"), "f1_medio": media("f1"), "mrr": media("rr"),
        "tiempo_medio_s": round(statistics.mean(f["tiempo_s"] for f in filas), 3) if filas else 0.0,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--conjunto", default=str(AQUI / "conjunto_referencia.json"))
    ap.add_argument("--k", type=int, default=4, help="Fragmentos recuperados por pregunta (Equi usa 4)")
    ap.add_argument("--solo-validados", action="store_true", help="Evalúa solo los ítems marcados como validados")
    args = ap.parse_args()

    from app.rag.buscar_documentos import buscar_contexto, contar_fragmentos

    conjunto = json.loads(Path(args.conjunto).read_text(encoding="utf-8"))
    items = [i for i in conjunto["items"] if i.get("validado") or not args.solo_validados]
    total_fragmentos = contar_fragmentos()
    if not total_fragmentos:
        sys.exit("La base vectorial está vacía o no está disponible. Ejecute primero los scripts de app/rag/.")

    filas = []
    for item in items:
        inicio = time.perf_counter()
        fragmentos = buscar_contexto(item["pregunta"], n_resultados=args.k)
        duracion = time.perf_counter() - inicio
        r = evaluar_item(fragmentos, item["documentos_relevantes"], args.k)
        filas.append({"id": item["id"], "categoria": item["categoria"], "pregunta": item["pregunta"],
                      "documentos_relevantes": " | ".join(item["documentos_relevantes"]),
                      "validado": item.get("validado", False), **r, "tiempo_s": round(duracion, 3)})
        print(f"{item['id']}  hit={r['hit']}  P@{args.k}={r['precision']:.2f}  R@{args.k}={r['recall']:.2f}  "
              f"{item['pregunta'][:70]}")

    resumen = {"fecha": datetime.now().isoformat(timespec="seconds"), "k": args.k,
               "fragmentos_indexados": total_fragmentos, "items_validados": sum(1 for f in filas if f["validado"]),
               "general": resumir(filas),
               "por_categoria": {c: resumir([f for f in filas if f["categoria"] == c])
                                 for c in sorted({f["categoria"] for f in filas})}}

    salida = AQUI / "resultados"
    salida.mkdir(exist_ok=True)
    marca = datetime.now().strftime("%Y%m%d_%H%M")
    with open(salida / f"detalle_{marca}.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0].keys()))
        w.writeheader()
        w.writerows(filas)
    (salida / f"resumen_{marca}.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=2), encoding="utf-8")

    g = resumen["general"]
    tabla = [f"Evaluación de recuperación de Equi ({resumen['fecha']}, k = {args.k}, "
             f"{total_fragmentos} fragmentos indexados, {resumen['items_validados']}/{len(filas)} ítems validados)", "",
             "| Categoría | Preguntas | Hit@k | Precisión@k | Recall@k | F1@k | MRR |", "|---|---|---|---|---|---|---|"]
    for nombre, m in list(resumen["por_categoria"].items()) + [("Total", g)]:
        tabla.append(f"| {nombre} | {m['preguntas']} | {m['hit_rate']:.2%} | {m['precision_media']:.2%} | "
                     f"{m['recall_medio']:.2%} | {m['f1_medio']:.2%} | {m['mrr']:.3f} |")
    (salida / f"tabla_{marca}.md").write_text("\n".join(tabla) + "\n", encoding="utf-8")
    print("\n" + "\n".join(tabla))
    print(f"\nResultados guardados en {salida}")


if __name__ == "__main__":
    main()
