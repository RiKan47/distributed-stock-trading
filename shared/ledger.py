"""Durable local inventory and idempotent trade ledger backed by SQLite."""

import json
import os
import sqlite3
from contextlib import contextmanager


_MAX_REQUEST_ID_BYTES = 128
_MAX_SQLITE_INTEGER = (1 << 63) - 1
_REQUEST_ID_TOKEN = frozenset(
    b"!#$%&'*+-.^_`|~"
    b"0123456789"
    b"abcdefghijklmnopqrstuvwxyz"
    b"ABCDEFGHIJKLMNOPQRSTUVWXYZ"
)


def _error(code, message):
    return {"error": {"code": code, "message": message}}


def _valid_request_id(request_id):
    if not isinstance(request_id, str) or not request_id:
        return False
    try:
        encoded = request_id.encode("ascii")
    except UnicodeEncodeError:
        return False
    return len(encoded) <= _MAX_REQUEST_ID_BYTES and all(
        byte in _REQUEST_ID_TOKEN for byte in encoded
    )


def _fingerprint(name, order_type, quantity):
    try:
        body = json.dumps(
            [name, order_type, quantity],
            ensure_ascii=True,
            sort_keys=True,
            separators=(",", ":"),
        )
    except (TypeError, ValueError):
        body = repr((name, order_type, quantity))
    return body


class TradeLedger:
    """Persist stock state and idempotent trade results in one SQLite database."""

    def __init__(self, path, stocks):
        self.path = os.fspath(path)
        if self.path == ":memory:":
            raise ValueError("The durable ledger requires a file-backed database")
        if self.path != ":memory:":
            parent = os.path.dirname(os.path.abspath(self.path))
            os.makedirs(parent, exist_ok=True)
        self._initialize(stocks)

    @contextmanager
    def _connection(self):
        connection = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        try:
            connection.execute("PRAGMA busy_timeout=5000")
            connection.execute("PRAGMA synchronous=FULL")
            yield connection
        finally:
            connection.close()

    def _initialize(self, stocks):
        with self._connection() as connection:
            # WAL mode is persistent in the database, so setting it once avoids
            # competing journal-mode changes when concurrent operations connect.
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute(
                "CREATE TABLE IF NOT EXISTS ledger_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS stocks (
                       name TEXT PRIMARY KEY,
                       price_json TEXT NOT NULL,
                       quantity INTEGER NOT NULL
                   )"""
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS trades (
                       transaction_number INTEGER PRIMARY KEY,
                       request_id TEXT NOT NULL UNIQUE,
                       fingerprint TEXT NOT NULL,
                       response_json TEXT NOT NULL,
                       name TEXT NOT NULL,
                       type TEXT NOT NULL,
                       quantity INTEGER NOT NULL
                   )"""
            )
            connection.execute("BEGIN IMMEDIATE")
            try:
                initialized = connection.execute(
                    "SELECT value FROM ledger_meta WHERE key = 'initialized'"
                ).fetchone()
                if initialized is None:
                    for name, stock in stocks.items():
                        price_json = json.dumps(stock["price"], separators=(",", ":"))
                        quantity = stock["quantity"]
                        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 0:
                            raise ValueError(f"invalid initial quantity for stock {name!r}")
                        connection.execute(
                            "INSERT INTO stocks(name, price_json, quantity) VALUES (?, ?, ?)",
                            (name, price_json, quantity),
                        )
                    connection.execute(
                        "INSERT INTO ledger_meta(key, value) VALUES ('initialized', '1')"
                    )
                connection.commit()
            except BaseException:
                connection.rollback()
                raise

    def lookup(self, name):
        with self._connection() as connection:
            row = connection.execute(
                "SELECT name, price_json, quantity FROM stocks WHERE name = ?",
                (name,),
            ).fetchone()
        if row is None:
            return None
        return {"name": row[0], "price": json.loads(row[1]), "quantity": row[2]}

    def trade(self, request_id, name, order_type, quantity):
        if not _valid_request_id(request_id):
            return _error(400, "Invalid request_id")

        fingerprint = _fingerprint(name, order_type, quantity)
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                previous = connection.execute(
                    "SELECT fingerprint, response_json FROM trades WHERE request_id = ?",
                    (request_id,),
                ).fetchone()
                if previous is not None:
                    if previous[0] != fingerprint:
                        connection.rollback()
                        return _error(409, "request_id was already used for a different trade")
                    response = json.loads(previous[1])
                    connection.commit()
                    return response

                if not isinstance(name, str) or not name:
                    connection.rollback()
                    return _error(400, "Invalid stock name")
                if order_type not in ("buy", "sell"):
                    connection.rollback()
                    return _error(400, "Invalid order type")
                if (
                    isinstance(quantity, bool)
                    or not isinstance(quantity, int)
                    or quantity <= 0
                    or quantity > _MAX_SQLITE_INTEGER
                ):
                    connection.rollback()
                    return _error(422, "Quantity must be a positive integer")

                stock = connection.execute(
                    "SELECT quantity FROM stocks WHERE name = ?", (name,)
                ).fetchone()
                if stock is None:
                    connection.rollback()
                    return _error(404, "Stock not found")

                current_quantity = stock[0]
                if order_type == "buy" and quantity > current_quantity:
                    connection.rollback()
                    return _error(422, "Insufficient stock quantity")
                new_quantity = (
                    current_quantity - quantity
                    if order_type == "buy"
                    else current_quantity + quantity
                )
                if new_quantity > _MAX_SQLITE_INTEGER:
                    connection.rollback()
                    return _error(422, "Stock quantity exceeds supported range")

                transaction_number = connection.execute(
                    "SELECT COALESCE(MAX(transaction_number), -1) + 1 FROM trades"
                ).fetchone()[0]
                response = {
                    "data": {
                        "transaction_number": transaction_number,
                        "request_id": request_id,
                        "name": name,
                        "type": order_type,
                        "quantity": quantity,
                        "new_quantity": new_quantity,
                    }
                }
                connection.execute(
                    "UPDATE stocks SET quantity = ? WHERE name = ?",
                    (new_quantity, name),
                )
                connection.execute(
                    """INSERT INTO trades
                       (transaction_number, request_id, fingerprint, response_json,
                        name, type, quantity)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (
                        transaction_number,
                        request_id,
                        fingerprint,
                        json.dumps(response, separators=(",", ":")),
                        name,
                        order_type,
                        quantity,
                    ),
                )
                connection.commit()
                return response
            except BaseException:
                connection.rollback()
                raise

    def get_order(self, transaction_number):
        if isinstance(transaction_number, bool) or not isinstance(transaction_number, int):
            return None
        with self._connection() as connection:
            row = connection.execute(
                """SELECT transaction_number, name, type, quantity, request_id
                   FROM trades WHERE transaction_number = ?""",
                (transaction_number,),
            ).fetchone()
        if row is None:
            return None
        return {
            "number": row[0],
            "name": row[1],
            "type": row[2],
            "quantity": row[3],
            "request_id": row[4],
        }

    def orders_since(self, after, limit=100):
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ValueError("limit must be an integer from 1 through 100")
        if isinstance(after, bool) or not isinstance(after, int):
            raise ValueError("after must be an integer")
        with self._connection() as connection:
            rows = connection.execute(
                """SELECT transaction_number, name, type, quantity
                   FROM trades WHERE transaction_number > ?
                   ORDER BY transaction_number ASC LIMIT ?""",
                (after, limit),
            ).fetchall()
        return [
            {
                "transaction_number": row[0],
                "name": row[1],
                "type": row[2],
                "quantity": row[3],
            }
            for row in rows
        ]
