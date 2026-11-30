"""
Cálculo reproducible y auditable de la System Usability Scale (SUS; Brooke, 1996).

Entrada: evaluacion/sus/respuestas_sus.csv, una fila por participante, con las
respuestas P1..P10 en escala de 1 (totalmente en desacuerdo) a 5 (totalmente de
acuerdo), tal como quedaron en el formulario físico o digital firmado.

Cálculo por participante:
  - ítems impares (1, 3, 5, 7, 9):  aporte = respuesta − 1
  - ítems pares   (2, 4, 6, 8, 10): aporte = 5 − respuesta
  - puntaje SUS = (suma de aportes) × 2,5   → rango 0 a 100

Resumen: media, desviación estándar, mediana, mínimo, máximo, intervalo de
confianza del 95 % (t de Student) y la escala adjetiva de Bangor, Kortum y
Miller (2009). Un puntaje mayor que 68 se considera por encima del promedio.

Uso:
    python evaluacion/sus/calcular_sus.py
    python evaluacion/sus/calcular_sus.py --archivo otra_ruta.csv

Salidas en evaluacion/sus/resultados/: tabla por participante (CSV), resumen
(JSON) y tabla Markdown lista para el informe. Se valida cada fila: si falta
una respuesta o está fuera de 1-5, se informa y la fila no se calcula.
"""
import argparse
import csv
import json
import math
import statistics
import sys
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
ITEMS = [f"P{i}" for i in range(1, 11)]
PREGUNTAS = [
    "Creo que me gustaría usar este sistema con frecuencia.",
    "Encontré el sistema innecesariamente complejo.",
    "Pensé que el sistema era fácil de usar.",
    "Creo que necesitaría el apoyo de una persona técnica para poder usar este sistema.",
    "Encontré que las diversas funciones del sistema estaban bien integradas.",
    "Pensé que había demasiada inconsistencia en este sistema.",
    "Imagino que la mayoría de las personas aprendería a usar este sistema muy rápidamente.",
    "Encontré el sistema muy engorroso de usar.",
    "Me sentí muy seguro(a) usando el sistema.",
    "Necesité aprender muchas cosas antes de poder empezar a usar este sistema.",
]
# Valor crítico t de Student (dos colas, 95 %) para n − 1 grados de libertad
_T95 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228,
        11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131, 16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093,
        20: 2.086, 25: 2.060, 30: 2.042, 40: 2.021, 60: 2.000, 120: 1.980}


def t95(gl: int) -> float:
    if gl in _T95:
        return _T95[gl]
    mayores = [k for k in _T95 if k >= gl]
    return _T95[min(mayores)] if mayores else 1.960


def puntaje_sus(respuestas: list[int]) -> float:
    if len(respuestas) != 10 or any(r not in (1, 2, 3, 4, 5) for r in respuestas):
        raise ValueError("se requieren 10 respuestas entre 1 y 5")
    aportes = [(r - 1) if i % 2 == 0 else (5 - r) for i, r in enumerate(respuestas)]
    return sum(aportes) * 2.5


def adjetivo(puntaje: float) -> str:
    """Escala adjetiva de Bangor, Kortum y Miller (2009)."""
    if puntaje >= 85.6:
        return "Excelente"
    if puntaje >= 72.6:
        return "Bueno"
    if puntaje >= 52.1:
        return "Aceptable (OK)"
    if puntaje >= 38.0:
        return "Pobre"
    return "Peor imaginable"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--archivo", default=str(AQUI / "respuestas_sus.csv"))
    args = ap.parse_args()

    filas, errores = [], []
    with open(args.archivo, newline="", encoding="utf-8-sig") as f:
        for n, fila in enumerate(csv.DictReader(f), start=2):
            if not any((fila.get(i) or "").strip() for i in ITEMS):
                continue
            try:
                respuestas = [int(str(fila[i]).strip()) for i in ITEMS]
                puntaje = puntaje_sus(respuestas)
            except (ValueError, KeyError, TypeError) as e:
                errores.append(f"Fila {n} ({fila.get('participante', '?')}): {e}")
                continue
            filas.append({"participante": fila.get("participante", "").strip(), "cargo": fila.get("cargo", "").strip(),
                          "fecha": fila.get("fecha", "").strip(), **dict(zip(ITEMS, respuestas)),
                          "puntaje_sus": puntaje, "interpretacion": adjetivo(puntaje)})

    for e in errores:
        print("ERROR:", e)
    if not filas:
        sys.exit("No hay respuestas válidas en el archivo. Registre las respuestas reales de los participantes.")

    puntajes = [f["puntaje_sus"] for f in filas]
    n = len(puntajes)
    media = statistics.mean(puntajes)
    de = statistics.stdev(puntajes) if n > 1 else 0.0
    margen = t95(n - 1) * de / math.sqrt(n) if n > 1 else 0.0
    promedio_items = {i: round(statistics.mean(f[i] for f in filas), 2) for i in ITEMS}
    resumen = {
        "fecha_calculo": datetime.now().isoformat(timespec="seconds"), "archivo": str(Path(args.archivo).name),
        "participantes": n, "filas_con_error": len(errores), "media": round(media, 2),
        "desviacion_estandar": round(de, 2), "mediana": round(statistics.median(puntajes), 2),
        "minimo": min(puntajes), "maximo": max(puntajes),
        "ic95": [round(media - margen, 2), round(media + margen, 2)],
        "interpretacion": adjetivo(media), "sobre_promedio_68": media > 68,
        "promedio_por_item": promedio_items,
    }

    salida = AQUI / "resultados"
    salida.mkdir(exist_ok=True)
    marca = datetime.now().strftime("%Y%m%d_%H%M")
    with open(salida / f"puntajes_{marca}.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0].keys()))
        w.writeheader()
        w.writerows(filas)
    (salida / f"resumen_{marca}.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=2), encoding="utf-8")

    md = [f"Resultados SUS ({n} participantes, calculado el {resumen['fecha_calculo']})", "",
          "| Participante | Cargo | " + " | ".join(ITEMS) + " | SUS | Interpretación |",
          "|---|---|" + "---|" * 10 + "---|---|"]
    for f in filas:
        md.append(f"| {f['participante']} | {f['cargo']} | " + " | ".join(str(f[i]) for i in ITEMS)
                  + f" | {f['puntaje_sus']:.1f} | {f['interpretacion']} |")
    md += ["", f"Media: {media:.1f} · DE: {de:.1f} · Mediana: {resumen['mediana']:.1f} · "
               f"Mín.–Máx.: {resumen['minimo']:.1f}–{resumen['maximo']:.1f} · IC 95 %: {resumen['ic95'][0]:.1f}–{resumen['ic95'][1]:.1f} · "
               f"Interpretación: {resumen['interpretacion']} ({'por encima' if media > 68 else 'por debajo'} del promedio de 68)."]
    (salida / f"tabla_{marca}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))
    print(f"\nResultados guardados en {salida}")


if __name__ == "__main__":
    main()
