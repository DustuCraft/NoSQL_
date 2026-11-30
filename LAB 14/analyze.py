# ===== PyCharm: Run -> Edit Configurations -> Parameters: "metrics_noindex.csv metrics_index.csv" =====
# ===== Запускать ВТОРЫМ (после monitor.py): считает P50/P95/P99 и строит графики в charts/ =====
"""Расчёт SLI и 3 графика. Запуск: python analyze.py metrics_noindex.csv [metrics_index.csv]"""
import csv, sys
import matplotlib.pyplot as plt
from pathlib import Path

def pct(v, q):
    return v[min(len(v) - 1, max(0, int((len(v) - 1) * q + 0.5)))] if v else None

files = sys.argv[1:] or ["metrics.csv"]
Path("charts").mkdir(exist_ok=True)
data = {}
for fn in files:
    with open(fn, encoding="utf-8") as f:
        data[fn] = list(csv.DictReader(f))
    with open(fn.replace(".csv", "_runs.csv"), encoding="utf-8") as f:
        data[fn + "#runs"] = {r["run"]: r for r in csv.DictReader(f)}

print(f"{'файл':22}{'run':>4}{'n':>5}{'err%':>6}{'P50':>8}{'P95':>8}{'P99':>8}{'rps':>8}")
for fn in files:
    runs = sorted({r["run"] for r in data[fn]})
    for run in runs:
        rr = [r for r in data[fn] if r["run"] == run]
        lat = sorted(float(r["latency_ms"]) for r in rr if r["success"] == "1")
        err = sum(r["success"] != "1" for r in rr)
        rps = data[fn + "#runs"][run]["throughput_rps"]
        print(f"{fn:22}{run:>4}{len(rr):>5}{err / len(rr) * 100:>6.1f}"
              f"{pct(lat, .5):>8.3f}{pct(lat, .95):>8.3f}{pct(lat, .99):>8.3f}{rps:>8}")

# График 1: задержка по номеру запроса
plt.figure(figsize=(8, 4))
for fn in files:
    lat = [float(r["latency_ms"]) for r in data[fn] if r["success"] == "1"]
    plt.plot(range(1, len(lat) + 1), lat, label=fn, linewidth=.8)
plt.xlabel("Номер запроса"); plt.ylabel("Latency, мс"); plt.title("Задержка успешных запросов")
plt.legend(); plt.tight_layout(); plt.savefig("charts/latency.png", dpi=160); plt.close()

# График 2: гистограмма
plt.figure(figsize=(8, 4))
for fn in files:
    plt.hist([float(r["latency_ms"]) for r in data[fn] if r["success"] == "1"],
             bins=25, alpha=.6, label=fn)
plt.xlabel("Latency, мс"); plt.ylabel("Число запросов"); plt.title("Распределение задержек")
plt.legend(); plt.tight_layout(); plt.savefig("charts/histogram.png", dpi=160); plt.close()

# График 3: успех / ошибка
tot = [r for fn in files for r in data[fn]]
err = sum(r["success"] != "1" for r in tot)
plt.figure(figsize=(6, 4)); plt.bar(["Успех", "Ошибка"], [len(tot) - err, err])
plt.ylabel("Запросы"); plt.tight_layout(); plt.savefig("charts/results.png", dpi=160); plt.close()
