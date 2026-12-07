"""10 складов x 5 дней x 25 движений = 1250 записей. Повторный запуск пересоздаёт данные."""
import random
import uuid
from collections import defaultdict
from datetime import datetime, timedelta

from app import connect

if __name__ == "__main__":
    client, db = connect()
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
    db.stock.delete_many({})
    db.stock.insert_many([{"_id": {"sku": k[0], "warehouse_id": k[1]}, "qty": max(v, 0)}
                          for k, v in stock.items()])
    print("loaded", len(docs), "movements,", db.stock.count_documents({}), "stock rows")
    client.close()
