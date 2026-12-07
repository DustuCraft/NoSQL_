"""График P95 по режимам из results/summary.csv."""
import csv

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

rows = [r for r in csv.DictReader(open("results/summary.csv")) if r["p95_ms"]]
labels = [f"{r['mode']}/{r['repeat']}" for r in rows]
plt.figure(figsize=(7, 4))
plt.bar(labels, [float(r["p95_ms"]) for r in rows],
        color=["tab:red" if l.startswith("before") else "tab:green" for l in labels])
plt.ylabel("P95, мс")
plt.title("Q2 «склад + день»: P95 до и после индекса")
plt.tight_layout()
plt.savefig("results/p95.png", dpi=150)
print("saved results/p95.png")
