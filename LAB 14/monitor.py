# ===== PyCharm: Run -> Edit Configurations -> Parameters: "--out metrics_noindex.csv" или "--index --out metrics_index.csv" =====
# ===== Запускать ПЕРВЫМ (сбор метрик). Нужен запущенный MongoDB. =====
"""Лаба №14, вариант 13: Посещаемость. Ключ: student_id, операция: просмотр посещений.
Запуск:  python monitor.py --out metrics_noindex.csv
         python monitor.py --index --out metrics_index.csv
"""
import os, csv, time, random, argparse
from datetime import datetime, timezone, timedelta
from pymongo import MongoClient

STUDENTS = 19
TYPES = ["lecture", "practice", "lab"]      # лекция, практика, лабораторная
SESSIONS_PER_TYPE = 6                       # 19*3*6 = 342 записи
REQUESTS = 200                              # измерений на один запуск (120-300)
WARMUP = 20
RUNS = 3

ap = argparse.ArgumentParser()
ap.add_argument("--index", action="store_true", help="создать индекс (source, student_id)")
ap.add_argument("--out", default="metrics.csv")
args = ap.parse_args()

client = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017"),
                     serverSelectionTimeoutMS=3000)
client.admin.command("ping")
coll = client.lab14_monitoring.attendance

# Только учебные документы source=lab14 в отдельной базе
coll.delete_many({"source": "lab14"})
coll.drop_indexes()                          # чистое состояние: сначала без индекса
rng = random.Random(14)
start = datetime(2026, 9, 1, tzinfo=timezone.utc)
docs = []
for sid in range(1, STUDENTS + 1):
    for t_i, t in enumerate(TYPES):
        for n in range(1, SESSIONS_PER_TYPE + 1):
            docs.append({"source": "lab14", "student_id": sid, "session_type": t,
                         "session_no": n,
                         "date": start + timedelta(days=7 * (n - 1) + t_i),
                         "status": rng.choices(["present", "late", "absent"], [80, 8, 12])[0]})
coll.insert_many(docs)
if args.index:
    coll.create_index([("source", 1), ("student_id", 1)])

def one_request():
    sid = rng.randint(1, STUDENTS)
    t0 = time.perf_counter()
    ok, n = 1, 0
    try:
        n = len(list(coll.find({"source": "lab14", "student_id": sid})))  # все посещения студента
    except Exception:
        ok = 0
    return sid, (time.perf_counter() - t0) * 1000, ok, n

for _ in range(WARMUP):                      # прогрев, не записывается
    one_request()

summary_path = args.out.replace(".csv", "_runs.csv")
with open(args.out, "w", newline="", encoding="utf-8") as f, \
     open(summary_path, "w", newline="", encoding="utf-8") as s:
    w, sw = csv.writer(f), csv.writer(s)
    w.writerow(["run", "timestamp", "student_id", "latency_ms", "success", "docs_returned"])
    sw.writerow(["run", "requests", "duration_s", "throughput_rps"])
    for run in range(1, RUNS + 1):
        t_start = time.perf_counter()
        for _ in range(REQUESTS):
            sid, ms, ok, n = one_request()
            w.writerow([run, datetime.now(timezone.utc).isoformat(), sid, round(ms, 3), ok, n])
        dur = time.perf_counter() - t_start
        sw.writerow([run, REQUESTS, round(dur, 4), round(REQUESTS / dur, 1)])
client.close()
print("Готово:", args.out, summary_path)
