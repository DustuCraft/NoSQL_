"""Микробенчмарк Q2 «склад + день»: до (без индекса wh_ts, COLLSCAN) и после (с индексом).
Последовательный, не конкурентный. Обязательные индексы (_id) не удаляются.
Запуск: python bench.py   (нужны права на индексы: MONGO_ADMIN_* или app_rw)"""
import csv
import os
from datetime import date
from math import ceil
from time import perf_counter

from pymongo import ASCENDING, DESCENDING

from app import by_warehouse_day, connect, day_range

REPEATS, OPS, WARMUP = 3, 200, 30
DAYS = [date(2026, 12, d) for d in range(1, 6)]
client, db = connect()
coll = db.movements


def pct(lat, p):
    return lat[ceil(p * len(lat)) - 1] if lat else None


def plan():
    a, b = day_range(DAYS[0])
    ex = coll.find({"warehouse_id": "W1", "ts": {"$gte": a, "$lt": b}}).sort("ts", -1).explain()
    return str(ex["queryPlanner"]["winningPlan"])


os.makedirs("results", exist_ok=True)
with open("results/raw.csv", "w", newline="") as raw, open("results/summary.csv", "w", newline="") as sm, \
        open("results/explain.txt", "w") as ex:
    rw, sw = csv.writer(raw), csv.writer(sm)
    rw.writerow(["mode", "repeat", "op", "latency_ms", "ok"])
    sw.writerow(["mode", "repeat", "p50_ms", "p95_ms", "p99_ms", "ops_per_s", "errors"])
    print("документов:", coll.count_documents({}))
    for mode in ("before", "after"):
        if mode == "before":
            try:
                coll.drop_index("wh_ts")
            except Exception:
                pass
        else:
            coll.create_index([("warehouse_id", ASCENDING), ("ts", DESCENDING)], name="wh_ts")
        ex.write(f"{mode}: {plan()}\n")
        for i in range(WARMUP):
            by_warehouse_day(db, f"W{1 + i % 10}", DAYS[i % 5])
        for rep in range(1, REPEATS + 1):
            lat, errors = [], 0
            start = perf_counter()
            for i in range(OPS):
                t = perf_counter()
                try:
                    by_warehouse_day(db, f"W{1 + i % 10}", DAYS[i % 5])
                    ms = (perf_counter() - t) * 1000
                    lat.append(ms)
                    rw.writerow([mode, rep, i, f"{ms:.3f}", 1])
                except Exception:
                    errors += 1
                    rw.writerow([mode, rep, i, "", 0])
            el = perf_counter() - start
            lat.sort()
            row = [mode, rep] + [f"{pct(lat, p):.3f}" if lat else "" for p in (0.5, 0.95, 0.99)] \
                  + [f"{len(lat) / el:.1f}", errors]
            sw.writerow(row)
            print(row)
client.close()
