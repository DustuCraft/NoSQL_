import os
import uuid
from datetime import datetime

import pytest
from pymongo.errors import DuplicateKeyError, OperationFailure, PyMongoError

from app import (InsufficientStock, add_movement, by_product, by_warehouse_day, connect,
                 delete_movement, get_stock, update_reason)

TS = datetime(2026, 12, 7, 10, 0, 0)
SKU, WH = "T-1", "WT"


@pytest.fixture()
def db():
    client, d = connect()
    yield d
    d.movements.delete_many({"sku": SKU})
    d.stock.delete_many({"_id.sku": SKU})
    client.close()


def test_create_and_read(db):
    mid = add_movement(db, SKU, WH, 5, "test", TS)
    assert [r["_id"] for r in by_product(db, SKU)] == [mid]
    assert [r["_id"] for r in by_warehouse_day(db, WH, TS.date())] == [mid]
    assert get_stock(db, SKU, WH) == 5


def test_duplicate_key_rejected(db):  # E11000
    mid = add_movement(db, SKU, WH, 5, "test", TS)
    assert add_movement(db, SKU, WH, 5, "test", TS, mid) is None
    with pytest.raises(DuplicateKeyError) as e:
        db.movements.insert_one({"_id": mid})
    assert e.value.code == 11000


def test_read_order_desc(db):
    for h in (9, 11, 10):
        add_movement(db, SKU, WH, 1, "order", TS.replace(hour=h))
    ts = [r["ts"] for r in by_warehouse_day(db, WH, TS.date())]
    assert ts == sorted(ts, reverse=True) and len(ts) == 3


def test_update_reason(db):
    mid = add_movement(db, SKU, WH, 5, "test", TS)
    assert update_reason(db, mid, "corrected") == 1
    assert by_product(db, SKU)[0]["reason"] == "corrected"


def test_delete(db):
    mid = add_movement(db, SKU, WH, 5, "test", TS)
    assert delete_movement(db, mid)
    assert by_product(db, SKU) == [] and get_stock(db, SKU, WH) == 0


def test_stock_cannot_go_negative(db):
    add_movement(db, SKU, WH, 5, "in", TS)
    with pytest.raises(InsufficientStock):
        add_movement(db, SKU, WH, -6, "out", TS)
    assert get_stock(db, SKU, WH) == 5
    assert len(by_product(db, SKU)) == 1  # неудачное движение не осталось в истории
    add_movement(db, SKU, WH, -5, "out", TS)
    assert get_stock(db, SKU, WH) == 0


@pytest.mark.skipif(not os.environ.get("MONGO_RO_USER"), reason="нет MONGO_RO_USER")
def test_readonly_user_cannot_write(db):
    client, ro = connect(os.environ["MONGO_RO_USER"], os.environ["MONGO_RO_PASS"])
    try:
        ro.movements.find_one()  # чтение разрешено; пустой результат != отказ
        with pytest.raises(OperationFailure) as e:
            add_movement(ro, SKU, WH, 1, "forbidden", TS)
        assert e.value.code == 13  # Unauthorized
    finally:
        client.close()


def test_db_unavailable_controlled_error():
    with pytest.raises(PyMongoError):  # ServerSelectionTimeoutError
        connect(host="127.0.0.1", port=65000, timeout_ms=1000)
