"""История склада на MongoDB. Источник истины: коллекция movements; stock - производный остаток."""
import os
import uuid
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError

load_dotenv()
DB = "lab15_demo"


class InsufficientStock(Exception):
    pass


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)  # pymongo хранит UTC


def connect(user=None, password=None, host=None, port=None, timeout_ms=3000):
    """Возвращает (client, db). Без MONGO_USER подключение идёт без пароля (локальный стенд).
    ping сразу выявляет недоступность БД или неверный пароль."""
    user = user if user is not None else os.environ.get("MONGO_USER")
    kw = {}
    if user:
        kw = {"username": user, "password": password or os.environ.get("MONGO_PASS", ""),
              "authSource": DB}
    client = MongoClient(
        host or os.environ.get("MONGO_HOST", "127.0.0.1"),
        int(port or os.environ.get("MONGO_PORT", 27017)),
        serverSelectionTimeoutMS=timeout_ms, **kw)
    client.admin.command("ping")
    return client, client[DB]


def add_movement(db, sku, wh, qty, reason, ts=None, mid=None):
    """Create. Возвращает id; None, если id уже есть (E11000);
    InsufficientStock, если расход больше остатка.
    Остаток меняется атомарно одним update_one (условие qty >= расход внутри запроса).
    Транзакций на standalone-сервере нет, поэтому при отказе движение удаляется вручную."""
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
            raise InsufficientStock(f"{sku}@{wh}: недостаточно остатка для {-qty}")
    else:
        db.stock.update_one({"_id": key}, {"$inc": {"qty": qty}}, upsert=True)
    return mid


def by_product(db, sku, limit=10):
    """Q1: история товара, новые первыми."""
    return list(db.movements.find({"sku": sku}).sort("ts", -1).limit(limit))


def day_range(day):
    start = datetime(day.year, day.month, day.day)
    return start, start + timedelta(days=1)


def by_warehouse_day(db, wh, day):
    """Q2: движения склада за день, новые первыми."""
    a, b = day_range(day)
    return list(db.movements.find({"warehouse_id": wh, "ts": {"$gte": a, "$lt": b}}).sort("ts", -1))


def get_stock(db, sku, wh):
    d = db.stock.find_one({"_id": {"sku": sku, "warehouse_id": wh}})
    return d["qty"] if d else 0


def update_reason(db, mid, reason):
    """История append-only: правится только reason."""
    return db.movements.update_one({"_id": mid}, {"$set": {"reason": reason}}).modified_count


def delete_movement(db, mid):
    """Только для тестовых записей; откатывает остаток."""
    m = db.movements.find_one_and_delete({"_id": mid})
    if m:
        db.stock.update_one({"_id": {"sku": m["sku"], "warehouse_id": m["warehouse_id"]}},
                             {"$inc": {"qty": -m["qty_delta"]}})
    return bool(m)


if __name__ == "__main__":
    from pymongo.errors import PyMongoError
    try:
        client, db = connect()
        rows = by_warehouse_day(db, "W1", datetime(2026, 12, 1).date())
        print(f"W1, 2026-12-01: {len(rows)} движений")
        for r in rows[:5]:
            print(r["ts"], r["sku"], r["qty_delta"], r["reason"])
        client.close()
    except PyMongoError as e:
        print("БД недоступна или отказ доступа:", type(e).__name__)  # контролируемая ошибка
