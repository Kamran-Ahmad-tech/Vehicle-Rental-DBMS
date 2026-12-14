"""All database access. Every write runs inside one transaction."""
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

BASE = Path(__file__).resolve().parent
DB_PATH = BASE / "rental_system_v2.db"


def connect():
    conn = sqlite3.connect(DB_PATH, timeout=10, isolation_level=None)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def transaction():
    """BEGIN IMMEDIATE takes the write lock first; commit all or roll back all."""
    conn = connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.execute("COMMIT")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


def query(sql, params=()):
    conn = connect()
    try:
        return pd.read_sql_query(sql, conn, params=params)
    finally:
        conn.close()


def execute(sql, params=()):
    with transaction() as conn:
        return conn.execute(sql, params).lastrowid


def run_readonly(sql, max_rows=500):
    """SQL console: only reading is permitted."""
    allowed = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ,
               sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}
    conn = sqlite3.connect(f"{DB_PATH.as_uri()}?mode=ro", uri=True)
    try:
        conn.set_authorizer(lambda action, *_: sqlite3.SQLITE_OK if action in allowed else sqlite3.SQLITE_DENY)
        steps = [0]

        def stop_runaway():
            steps[0] += 1
            return steps[0] > 2000

        conn.set_progress_handler(stop_runaway, 1000)
        cur = conn.execute(sql)
        if cur.description is None:
            raise sqlite3.DatabaseError("Write a SELECT query")
        return pd.DataFrame(cur.fetchmany(max_rows), columns=[d[0] for d in cur.description])
    finally:
        conn.close()


def book(vehicle_id, customer_id, start, days, advance=0, method="Cash"):
    """Rental and advance payment succeed together or not at all."""
    today = date.today()
    if start < today:
        raise ValueError("Start date cannot be in the past")
    status = "Active" if start == today else "Reserved"
    if advance and status != "Active":
        raise ValueError("Take payment when the vehicle is handed over, not for a reservation")
    with transaction() as conn:
        rate = conn.execute("SELECT daily_rate FROM Vehicles WHERE vehicle_id = ?", (vehicle_id,)).fetchone()[0]
        rental_id = conn.execute(
            "INSERT INTO Rentals (vehicle_id, customer_id, start_date, due_date, daily_rate, status) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (vehicle_id, customer_id, start.isoformat(), (start + timedelta(days=days)).isoformat(), rate, status),
        ).lastrowid
        if advance:
            conn.execute("INSERT INTO Payments (rental_id, amount, method) VALUES (?, ?, ?)",
                         (rental_id, advance, method))
    return rental_id, status


def hand_over(rental_id):
    with transaction() as conn:
        start, due = conn.execute("SELECT start_date, due_date FROM Rentals WHERE rental_id = ?",
                                  (rental_id,)).fetchone()
        today = date.today().isoformat()
        if today < start:
            raise ValueError(f"Handover is possible from {start}")
        if today >= due:
            raise ValueError("This reservation has expired. Cancel it.")
        conn.execute("UPDATE Rentals SET status = 'Active' WHERE rental_id = ?", (rental_id,))


def cancel(rental_id):
    execute("UPDATE Rentals SET status = 'Cancelled' WHERE rental_id = ?", (rental_id,))


def return_vehicle(rental_id, returned_on):
    execute("UPDATE Rentals SET status = 'Completed', return_date = ? WHERE rental_id = ?",
            (returned_on.isoformat(), rental_id))


def pay(rental_id, amount, method):
    execute("INSERT INTO Payments (rental_id, amount, method) VALUES (?, ?, ?)", (rental_id, amount, method))


def init_db():
    conn = connect()
    try:
        conn.executescript((BASE / "schema.sql").read_text(encoding="utf-8"))
    finally:
        conn.close()
    with transaction() as conn:
        if conn.execute("SELECT COUNT(*) FROM Categories").fetchone()[0] == 0:
            _seed(conn)


def _seed(conn):
    """Fictional demo data, dated relative to today, inserted through the real triggers."""
    conn.executemany("INSERT INTO Categories (name, late_multiplier) VALUES (?, ?)",
                     [("Hatchback", 1.25), ("Sedan", 1.5), ("SUV", 2.0)])
    cars = [("DEMO-101", "Toyota", "Corolla Altis", 2, 6500), ("DEMO-102", "Honda", "Civic RS", 2, 9000),
            ("DEMO-103", "Suzuki", "Alto VXR", 1, 3500), ("DEMO-104", "Kia", "Sportage", 3, 12000),
            ("DEMO-105", "Toyota", "Yaris", 2, 5500), ("DEMO-106", "Suzuki", "Cultus", 1, 4000),
            ("DEMO-107", "Hyundai", "Tucson", 3, 13000), ("DEMO-108", "Honda", "City", 2, 6000)]
    conn.executemany("INSERT INTO Vehicles (registration_no, brand, model, category_id, daily_rate) "
                     "VALUES (?, ?, ?, ?, ?)", cars)
    conn.executemany("INSERT INTO Customers (full_name, cnic, phone) VALUES (?, ?, ?)",
                     [(n, f"00000-000000{i}-{i}", f"0300-000000{i}") for i, n in enumerate(
                         ["Ali Raza", "Usman Tariq", "Sara Khan", "Hina Malik", "Bilal Ahmed"], 1)])
    today = date.today()

    def rent(car, cust, ago, days, status="Active"):
        start = today - timedelta(days=ago)
        return conn.execute(
            "INSERT INTO Rentals (vehicle_id, customer_id, start_date, due_date, daily_rate, status) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (car, cust, start.isoformat(), (start + timedelta(days=days)).isoformat(), cars[car - 1][4], status),
        ).lastrowid

    history = [(1, 1, 170, 4), (2, 2, 150, 3), (4, 3, 128, 5), (3, 4, 110, 2), (7, 5, 92, 4),
               (5, 1, 75, 6), (4, 2, 60, 3), (6, 3, 44, 5), (8, 4, 31, 2), (2, 5, 20, 4), (1, 3, 12, 3)]
    for i, (car, cust, ago, days) in enumerate(history):
        rid = rent(car, cust, ago, days)
        late = 1 if i % 4 == 2 else 0
        returned = today - timedelta(days=ago - days - late)
        conn.execute("UPDATE Rentals SET status = 'Completed', return_date = ? WHERE rental_id = ?",
                     (returned.isoformat(), rid))
        total = conn.execute("SELECT total FROM vw_rentals WHERE rental_id = ?", (rid,)).fetchone()[0]
        conn.execute("INSERT INTO Payments (rental_id, amount, method, paid_at) VALUES (?, ?, 'Cash', ?)",
                     (rid, total, f"{returned.isoformat()} 12:00:00"))

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    for car, cust, ago, days, advance in [(2, 1, 1, 4, 10000), (4, 4, 5, 3, 20000)]:  # second one is overdue
        rid = rent(car, cust, ago, days)
        conn.execute("INSERT INTO Payments (rental_id, amount, method, paid_at) VALUES (?, ?, 'Cash', ?)",
                     (rid, advance, now))
    rent(1, 5, -3, 2, "Reserved")
    conn.execute("INSERT INTO Maintenance (vehicle_id, description, cost) VALUES (6, 'Brake pad replacement', 8500)")
