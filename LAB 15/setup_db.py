"""Создаёт индексы (и пользователей, если задан MONGO_ADMIN_USER). Запуск: python setup_db.py"""
import os
import time

from dotenv import load_dotenv
from pymongo import ASCENDING, DESCENDING, MongoClient

load_dotenv()
DB = "lab15_demo"
host, port = os.environ.get("MONGO_HOST", "127.0.0.1"), int(os.environ.get("MONGO_PORT", 27017))
adm_user = os.environ.get("MONGO_ADMIN_USER")
kw = {"username": adm_user, "password": os.environ.get("MONGO_ADMIN_PASS", ""),
      "authSource": "admin"} if adm_user else {}

for i in range(30):
    try:
        admin = MongoClient(host, port, serverSelectionTimeoutMS=3000, **kw)
        admin.admin.command("ping")
        break
    except Exception as e:
        print(f"ожидание MongoDB ({i + 1}/30): {type(e).__name__}")
        time.sleep(3)
else:
    raise SystemExit("MongoDB недоступна")

db = admin[DB]
if adm_user:  # режим с паролем (docker-compose.auth.yml)
    for user, pwd, role in ((os.environ["MONGO_USER"], os.environ["MONGO_PASS"], "readWrite"),
                            (os.environ["MONGO_RO_USER"], os.environ["MONGO_RO_PASS"], "read")):
        try:
            db.command("dropUser", user)
        except Exception:
            pass
        db.command("createUser", user, pwd=pwd, roles=[{"role": role, "db": DB}])
    print("пользователи созданы")

# _id = movement_id: уникальность обеспечивает встроенный уникальный индекс (E11000)
db.movements.create_index([("sku", ASCENDING), ("ts", DESCENDING)], name="sku_ts")
db.movements.create_index([("warehouse_id", ASCENDING), ("ts", DESCENDING)], name="wh_ts")
print("OK: индексы созданы")
admin.close()
