import sqlite3
from contextlib import closing
from threading import RLock
from time import perf_counter_ns

COLUMNS = ("correlation_id", "order_id", "customer_email", "amount_minor", "currency", "status", "upi_uri")


class Orders:
    def __init__(self, data_dir, volatile, commit_capture=None):
        data_dir.mkdir(parents=True, exist_ok=True)
        self.path = data_dir / "orders.db"
        self.memory = {} if volatile else None
        self.lock = RLock()
        self.commit_capture = commit_capture
        # The fixture declares a SQLite mapping in every mode. In volatile mode
        # the table exists, but accepted orders are kept only in memory.
        with closing(self.connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS orders (
                correlation_id TEXT PRIMARY KEY, order_id TEXT NOT NULL,
                customer_email TEXT NOT NULL, amount_minor INTEGER NOT NULL,
                currency TEXT NOT NULL, status TEXT NOT NULL, upi_uri TEXT NOT NULL
            )""")

    def connect(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA synchronous=FULL")
        return db

    def find(self, correlation):
        with self.lock:
            if self.memory is not None:
                record = self.memory.get(correlation)
                return [record.copy()] if record else []
            with closing(self.connect()) as db:
                return [dict(row) for row in db.execute("SELECT * FROM orders WHERE correlation_id=?", (correlation,))]

    def insert(self, record):
        identifier = record["correlation_id"]
        with self.lock:
            if self.memory is not None:
                if identifier in self.memory:
                    return False
                self.memory[identifier] = record.copy()
                return True
            with closing(self.connect()) as db:
                try:
                    db.execute("INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?, ?)", tuple(record[key] for key in COLUMNS))
                except sqlite3.IntegrityError:
                    return False
                lo = perf_counter_ns()
                db.commit()
                hi = perf_counter_ns()
            if self.commit_capture:
                self.commit_capture(identifier, lo, hi)
            return True

    def confirm(self, correlation):
        with self.lock:
            if self.memory is not None:
                self.memory[correlation]["status"] = "CONFIRMED"
            else:
                with closing(self.connect()) as db, db:
                    db.execute("UPDATE orders SET status='CONFIRMED' WHERE correlation_id=?", (correlation,))
