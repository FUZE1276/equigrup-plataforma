"""
Compara el proceso anterior con el sistema nuevo a partir de mediciones.csv.

Para cada tarea calcula: tiempo medio y desviación de cada método, reducción
porcentual del tiempo, pasos promedio, reducción de pasos y tasa de éxito.
Si hay al menos 5 mediciones de cada método en una tarea, aplica la prueba U de
Mann-Whitney (unilateral: el sistema nuevo es más rápido) cuando scipy está
instalado.

Uso:  python evaluacion/eficiencia/analizar_eficiencia.py
Salidas en evaluacion/eficiencia/resultados/: resumen JSON y tabla Markdown.
"""
import csv
import json
import statistics
import sys
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent


def _stats(valores):
    if not valores:
        return None
    return {"n": len(valores), "media": round(statistics.mean(valores), 2),
            "de": round(statistics.stdev(valores), 2) if len(valores) > 1 else 0.0}


def main():
    with open(AQUI / "tareas_benchmark.csv", newline="", encoding="utf-8") as f:
        tareas = {t["id"]: t["tarea"] for t in csv.DictReader(f)}
    with open(AQUI / "mediciones.csv", newline="", encoding="utf-8-sig") as f:
        filas = [r for r in csv.DictReader(f) if (r.get("tiempo_segundos") or "").strip()]
    if not filas:
        sys.exit("mediciones.csv no tiene datos. Registre las mediciones reales del proceso anterior y del nuevo.")

    try:
        from scipy.stats import mannwhitneyu
    except ImportError:
        mannwhitneyu = None

    resultados = []
    for tid, nombre in tareas.items():
        grupo = {m: [r for r in filas if r["tarea_id"] == tid and r["metodo"].strip().lower().startswith(m)]
                 for m in ("anterior", "nuevo")}
        t_ant = [float(r["tiempo_segundos"]) for r in grupo["anterior"]]
        t_nue = [float(r["tiempo_segundos"]) for r in grupo["nuevo"]]
        if not t_ant and not t_nue:
            continue
        p_ant = [float(r["pasos"]) for r in grupo["anterior"] if r.get("pasos")]
        p_nue = [float(r["pasos"]) for r in grupo["nuevo"] if r.get("pasos")]
        fila = {"tarea": tid, "nombre": nombre, "tiempo_anterior": _stats(t_ant), "tiempo_nuevo": _stats(t_nue),
                "pasos_anterior": round(statistics.mean(p_ant), 1) if p_ant else None,
                "pasos_nuevo": round(statistics.mean(p_nue), 1) if p_nue else None,
                "exito_nuevo": round(statistics.mean(int(r["exito"]) for r in grupo["nuevo"]), 3) if grupo["nuevo"] else None}
        if t_ant and t_nue:
            fila["reduccion_tiempo_pct"] = round(100 * (1 - statistics.mean(t_nue) / statistics.mean(t_ant)), 1)
            if mannwhitneyu and len(t_ant) >= 5 and len(t_nue) >= 5:
                fila["p_valor_mann_whitney"] = round(float(mannwhitneyu(t_nue, t_ant, alternative="less").pvalue), 4)
        if p_ant and p_nue:
            fila["reduccion_pasos_pct"] = round(100 * (1 - statistics.mean(p_nue) / statistics.mean(p_ant)), 1)
        resultados.append(fila)

    salida = AQUI / "resultados"
    salida.mkdir(exist_ok=True)
    marca = datetime.now().strftime("%Y%m%d_%H%M")
    (salida / f"resumen_{marca}.json").write_text(json.dumps(resultados, ensure_ascii=False, indent=2), encoding="utf-8")

    def f(s):
        return f"{s['media']:.1f} ± {s['de']:.1f} (n={s['n']})" if s else "—"
    md = ["| Tarea | Proceso anterior (s) | Sistema nuevo (s) | Reducción de tiempo | Pasos antes → ahora | p (Mann-Whitney) |",
          "|---|---|---|---|---|---|"]
    for r in resultados:
        md.append(f"| {r['tarea']} {r['nombre']} | {f(r['tiempo_anterior'])} | {f(r['tiempo_nuevo'])} | "
                  f"{str(r.get('reduccion_tiempo_pct', '—')) + ' %' if 'reduccion_tiempo_pct' in r else '—'} | "
                  f"{r['pasos_anterior'] or '—'} → {r['pasos_nuevo'] or '—'} | {r.get('p_valor_mann_whitney', '—')} |")
    (salida / f"tabla_{marca}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))
    print(f"\nResultados guardados en {salida}")


if __name__ == "__main__":
    main()
