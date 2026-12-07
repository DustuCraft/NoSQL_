"""
Лаб. №15: «История склада» на MongoDB. ОДИН файл, запускает всё сам.

    python lab15_all.py                  # всё по очереди
    python lab15_all.py --with-failure   # + сценарий отказа (остановка/запуск контейнера)

Что нужно: Python 3.9+ и ЛИБО Docker Desktop (запущен), ЛИБО любая MongoDB
(локальная или Atlas): тогда задайте строку подключения
    Windows PowerShell:  $env:MONGO_URI="mongodb://127.0.0.1:27017"
    Linux/Mac:           export MONGO_URI="mongodb://127.0.0.1:27017"
Пакеты (pymongo, matplotlib) скрипт установит сам. Результаты: папка results/ рядом со скриптом.
"""
import csv
import os
import random
import shutil
import subprocess
import sys
import time
import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from math import ceil
from time import perf_counter

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")
CONTAINER = "mongo_lab15"
URI = os.environ.get("MONGO_URI", "mongodb://127.0.0.1:27017")
DBNAME = "lab15_demo"
WITH_FAILURE = "--with-failure" in sys.argv


def title(t):
    print(f"\n{'=' * 64}\n{t}\n{'=' * 64}", flush=True)


# ---------- 0. зависимости ----------
def ensure_packages():
    missing = []
    for mod, pkg in (("pymongo", "pymongo"), ("matplotlib", "matplotlib")):
        try:
            __import__(mod)
        except ImportError:
            missing.append(pkg)
    if missing:
        print("Устанавливаю пакеты:", ", ".join(missing), flush=True)
        r = subprocess.run([sys.executable, "-m", "pip", "install", *missing])
        if r.returncode != 0:
            sys.exit("Не удалось установить пакеты. Выполните: pip install pymongo matplotlib")


ensure_packages()
import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from pymongo import ASCENDING, DESCENDING, MongoClient  # noqa: E402
from pymongo.errors import DuplicateKeyError, OperationFailure, PyMongoError  # noqa: E402


class InsufficientStock(Exception):
    pass


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def get_client(uri=None, timeout_ms=3000):
    c = MongoClient(uri or URI, serverSelectionTimeoutMS=timeout_ms)
    c.admin.command("ping")
    return c


# ---------- 1. запуск MongoDB ----------
def run_quiet(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    except Exception:
        return None


def ensure_mongo():
    title("1. Подключение к MongoDB")
    try:
        c = get_client(timeout_ms=2000)
        print("MongoDB уже доступна:", URI)
        return c
    except PyMongoError:
        pass
    if "MONGO_URI" in os.environ:
        sys.exit(f"MongoDB по MONGO_URI недоступна: {URI}")
    if not shutil.which("docker") or not run_quiet(["docker", "info"]) or run_quiet(["docker", "info"]).returncode:
        sys.exit("MongoDB не найдена, а Docker не запущен/не установлен.\n"
                 "Варианты: 1) запустите Docker Desktop и повторите;\n"
                 "          2) установите MongoDB Community Server и запустите службу mongod;\n"
                 "          3) создайте бесплатный кластер в MongoDB Atlas и задайте MONGO_URI.")
    ps = run_quiet(["docker", "ps", "-a", "--filter", f"name=^{CONTAINER}$", "--format", "{{.Names}}"])
    if ps and CONTAINER in ps.stdout:
        print("Запускаю существующий контейнер", CONTAINER)
        run_quiet(["docker", "start", CONTAINER])
    else:
        print("Создаю контейнер", CONTAINER, "(первый раз скачивается образ mongo:7, подождите)")
        r = run_quiet(["docker", "run", "-d", "--name", CONTAINER, "-p", "127.0.0.1:27017:27017", "mongo:7"])
        if r is None or r.returncode != 0:
            sys.exit("Не удалось запустить контейнер:\n" + (r.stderr if r else "таймаут"))
    for i in range(60):
        try:
            c = get_client(timeout_ms=1000)
            print("MongoDB запущена")
            return c
        except PyMongoError:
            time.sleep(1)
    sys.exit("MongoDB не запустилась за 60 с")


# ---------- 2. операции ----------
def setup_indexes(db):
    db.movements.create_index([("sku", ASCENDING), ("ts", DESCENDING)], name="sku_ts")
    db.movements.create_index([("warehouse_id", ASCENDING), ("ts", DESCENDING)], name="wh_ts")


def add_movement(db, sku, wh, qty, reason, ts=None, mid=None):
    """None - дубль (E11000); InsufficientStock - расход больше остатка (остаток списывается атомарно)."""
    mid = mid or str(uuid.uuid4())
    try:
        db.movements.insert_one({"_id": mid, "sku": sku, "warehouse_id": wh,
                                 "ts": ts or utcnow(), "qty_delta": qty, "reason": reason})
    except DuplicateKeyError:
        return None
    key = {"sku": sku, "warehouse_id": wh}
    if qty < 0:
        res = db.stock.update_one({"_id": key, "qty": {"$gte": -qty}}, {"$inc": {"qty": qty}})
        if res.matched_count == 0:
            db.movements.delete_one({"_id": mid})
            raise InsufficientStock(f"{sku}@{wh}: недостаточно остатка")
    else:
        db.stock.update_one({"_id": key}, {"$inc": {"qty": qty}}, upsert=True)
    return mid


def by_product(db, sku, limit=10):
    return list(db.movements.find({"sku": sku}).sort("ts", -1).limit(limit))


def day_range(d):
    a = datetime(d.year, d.month, d.day)
    return a, a + timedelta(days=1)


def by_warehouse_day(db, wh, d):
    a, b = day_range(d)
    return list(db.movements.find({"warehouse_id": wh, "ts": {"$gte": a, "$lt": b}}).sort("ts", -1))


def get_stock(db, sku, wh):
    x = db.stock.find_one({"_id": {"sku": sku, "warehouse_id": wh}})
    return x["qty"] if x else 0


def update_reason(db, mid, reason):
    return db.movements.update_one({"_id": mid}, {"$set": {"reason": reason}}).modified_count


def delete_movement(db, mid):
    m = db.movements.find_one_and_delete({"_id": mid})
    if m:
        db.stock.update_one({"_id": {"sku": m["sku"], "warehouse_id": m["warehouse_id"]}},
                            {"$inc": {"qty": -m["qty_delta"]}})
    return bool(m)


# ---------- 3. данные ----------
def load_data(db):
    title("2. Загрузка синтетических данных (10 складов x 5 дней x 25 = 1250)")
    random.seed(42)
    base = datetime(2026, 12, 1)
    docs, stock = [], defaultdict(int)
    for w in range(1, 11):
        for d in range(5):
            for _ in range(25):
                sku, q = f"SKU-{random.randint(1, 20)}", random.randint(-30, 50)
                docs.append({"_id": str(uuid.UUID(int=random.getrandbits(128), version=4)),
                             "sku": sku, "warehouse_id": f"W{w}",
                             "ts": base + timedelta(days=d, seconds=random.randint(0, 86399)),
                             "qty_delta": q, "reason": "synthetic"})
                stock[(sku, f"W{w}")] += q
    db.movements.delete_many({"reason": "synthetic"})
    db.movements.insert_many(docs)
    db.stock.delete_many({"_id.sku": {"$regex": "^SKU-"}})
    db.stock.insert_many([{"_id": {"sku": k[0], "warehouse_id": k[1]}, "qty": max(v, 0)}
                          for k, v in stock.items()])
    print("Загружено движений:", db.movements.count_documents({}))


def demo_read(db):
    title("3. Сценарии доступа")
    rows = by_warehouse_day(db, "W1", date(2026, 12, 1))
    print(f"Q2 склад W1, 2026-12-01: {len(rows)} движений (новые первыми)")
    for r in rows[:3]:
        print("   ", r["ts"], r["sku"], r["qty_delta"])
    rows = by_product(db, "SKU-1", 3)
    print("Q1 товар SKU-1, последние 3:")
    for r in rows:
        print("   ", r["ts"], r["warehouse_id"], r["qty_delta"])


# ---------- 4. тесты ----------
def run_tests(db):
    title("4. Протокол функционального тестирования")
    SKU, WH, TS = "T-1", "WT", datetime(2026, 12, 7, 10, 0, 0)

    def clean():
        db.movements.delete_many({"sku": SKU})
        db.stock.delete_many({"_id.sku": SKU})

    def t_create():
        clean()
        m = add_movement(db, SKU, WH, 5, "test", TS)
        assert [r["_id"] for r in by_product(db, SKU)] == [m]
        assert [r["_id"] for r in by_warehouse_day(db, WH, TS.date())] == [m]
        assert get_stock(db, SKU, WH) == 5

    def t_dup():
        clean()
        m = add_movement(db, SKU, WH, 5, "test", TS)
        assert add_movement(db, SKU, WH, 5, "test", TS, m) is None
        try:
            db.movements.insert_one({"_id": m})
            raise AssertionError("дубль принят")
        except DuplicateKeyError as e:
            assert e.code == 11000

    def t_order():
        clean()
        for h in (9, 11, 10):
            add_movement(db, SKU, WH, 1, "order", TS.replace(hour=h))
        ts = [r["ts"] for r in by_warehouse_day(db, WH, TS.date())]
        assert len(ts) == 3 and ts == sorted(ts, reverse=True)

    def t_update():
        clean()
        m = add_movement(db, SKU, WH, 5, "test", TS)
        assert update_reason(db, m, "corrected") == 1
        assert by_product(db, SKU)[0]["reason"] == "corrected"

    def t_delete():
        clean()
        m = add_movement(db, SKU, WH, 5, "test", TS)
        assert delete_movement(db, m)
        assert by_product(db, SKU) == [] and get_stock(db, SKU, WH) == 0

    def t_stock():
        clean()
        add_movement(db, SKU, WH, 5, "in", TS)
        try:
            add_movement(db, SKU, WH, -6, "out", TS)
            raise AssertionError("расход принят")
        except InsufficientStock:
            pass
        assert get_stock(db, SKU, WH) == 5 and len(by_product(db, SKU)) == 1
        add_movement(db, SKU, WH, -5, "out", TS)
        assert get_stock(db, SKU, WH) == 0

    def t_unavailable():
        try:
            MongoClient("127.0.0.1", 65000, serverSelectionTimeoutMS=1000).admin.command("ping")
            raise AssertionError("ошибки нет")
        except PyMongoError:
            pass  # контролируемая ошибка

    def t_readonly():
        # в режиме без пароля проверить нельзя; при включённой авторизации нужны MONGO_RO_URI и права
        ro_uri = os.environ.get("MONGO_RO_URI")
        if not ro_uri:
            return "SKIP"
        c = get_client(ro_uri)
        try:
            c[DBNAME].movements.insert_one({"_id": "ro-test"})
            raise AssertionError("запись разрешена")
        except OperationFailure as e:
            assert e.code == 13
        finally:
            c.close()

    tests = [("Создание записи (Q1, Q2, остаток)", "запись создана", t_create),
             ("Повтор ключа", "E11000", t_dup),
             ("Порядок чтения", "ts по убыванию", t_order),
             ("Изменение reason", "статус изменён", t_update),
             ("Удаление", "записи нет, остаток откачен", t_delete),
             ("Атомарный расход", "остаток не уходит в минус", t_stock),
             ("Запрещённая запись (read-only)", "отказ, код 13", t_readonly),
             ("Недоступность БД", "контролируемая ошибка", t_unavailable)]
    res = []
    for name, exp, fn in tests:
        try:
            r = fn()
            status = "ПРОПУЩЕН" if r == "SKIP" else "PASS"
        except Exception as e:
            status = f"FAIL: {type(e).__name__} {e}"
        res.append((name, exp, status))
        print(f"{status[:4]:<9}{name}")
    clean()
    os.makedirs(RESULTS, exist_ok=True)
    with open(os.path.join(RESULTS, "tests.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Тест", "Ожидаемый результат", "Факт / статус"])
        w.writerows(res)
    print("\nЕсли «Запрещённая запись» пропущена: MongoDB без пароля, права не проверяются.")
    return all(not s.startswith("FAIL") for _, _, s in res)


# ---------- 5. бенчмарк ----------
def benchmark(db):
    title("5. Производительность Q2 «склад + день»: до и после индекса wh_ts")
    REPEATS, OPS, WARMUP = 3, 200, 30
    days = [date(2026, 12, d) for d in range(1, 6)]
    os.makedirs(RESULTS, exist_ok=True)
    coll = db.movements

    def plan():
        a, b = day_range(days[0])
        ex = coll.find({"warehouse_id": "W1", "ts": {"$gte": a, "$lt": b}}).sort("ts", -1).explain()
        return str(ex["queryPlanner"]["winningPlan"])

    def pct(lat, p):
        return lat[ceil(p * len(lat)) - 1] if lat else None

    summary = []
    with open(os.path.join(RESULTS, "raw.csv"), "w", newline="") as raw, \
            open(os.path.join(RESULTS, "summary.csv"), "w", newline="") as sm, \
            open(os.path.join(RESULTS, "explain.txt"), "w") as ex:
        rw, sw = csv.writer(raw), csv.writer(sm)
        rw.writerow(["mode", "repeat", "op", "latency_ms", "ok"])
        sw.writerow(["mode", "repeat", "p50_ms", "p95_ms", "p99_ms", "ops_per_s", "errors"])
        print("Документов:", coll.count_documents({}))
        for mode in ("before", "after"):
            if mode == "before":
                try:
                    coll.drop_index("wh_ts")
                except PyMongoError:
                    pass
            else:
                coll.create_index([("warehouse_id", ASCENDING), ("ts", DESCENDING)], name="wh_ts")
            ex.write(f"{mode}: {plan()}\n")
            for i in range(WARMUP):
                by_warehouse_day(db, f"W{1 + i % 10}", days[i % 5])
            for rep in range(1, REPEATS + 1):
                lat, errors = [], 0
                start = perf_counter()
                for i in range(OPS):
                    t = perf_counter()
                    try:
                        by_warehouse_day(db, f"W{1 + i % 10}", days[i % 5])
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
                summary.append(row)
                print(f"{mode:<7} повтор {rep}: P50={row[2]} P95={row[3]} P99={row[4]} мс, "
                      f"{row[5]} оп/с, ошибок {row[6]}")
    print("План запроса (explain) сохранён в results/explain.txt:")
    print(open(os.path.join(RESULTS, "explain.txt")).read())
    labels = [f"{r[0]}/{r[1]}" for r in summary if r[3]]
    vals = [float(r[3]) for r in summary if r[3]]
    plt.figure(figsize=(7, 4))
    plt.bar(labels, vals, color=["tab:red" if l.startswith("before") else "tab:green" for l in labels])
    plt.ylabel("P95, мс")
    plt.title("Q2 «склад + день»: P95 до и после индекса")
    plt.tight_layout()
    plt.savefig(os.path.join(RESULTS, "p95.png"), dpi=150)
    print("График: results/p95.png")


# ---------- 6. отказ ----------
def failure_demo():
    title("6. Сценарий отказа (останавливаем контейнер " + CONTAINER + ")")
    ps = run_quiet(["docker", "ps", "-a", "--filter", f"name=^{CONTAINER}$", "--format", "{{.Names}}"])
    if not ps or CONTAINER not in ps.stdout:
        print("Контейнер", CONTAINER, "не найден (используется внешняя MongoDB): пропуск.")
        return
    run_quiet(["docker", "stop", CONTAINER])
    try:
        get_client(timeout_ms=1500)
        print("Неожиданно: БД ответила")
    except PyMongoError as e:
        print("Контролируемая ошибка:", type(e).__name__, "— приложение не упало")
    run_quiet(["docker", "start", CONTAINER])
    t0 = perf_counter()
    while perf_counter() - t0 < 120:
        try:
            get_client(timeout_ms=1000).close()
            print(f"Время восстановления до первого успешного запроса: {perf_counter() - t0:.1f} с")
            return
        except PyMongoError:
            time.sleep(1)
    print("Не восстановилась за 120 с")


def main():
    client = ensure_mongo()
    print("Версия MongoDB:", client.server_info().get("version"), "| Python", sys.version.split()[0])
    db = client[DBNAME]
    setup_indexes(db)
    load_data(db)
    demo_read(db)
    ok = run_tests(db)
    benchmark(db)
    if WITH_FAILURE:
        failure_demo()
        client = ensure_mongo()
    title("ГОТОВО")
    print("Результаты:", RESULTS)
    print("Тесты:", "все прошли" if ok else "ЕСТЬ ОШИБКИ, см. выше")
    client.close()


if __name__ == "__main__":
    main()
