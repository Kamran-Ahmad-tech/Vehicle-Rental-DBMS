"""Checks the database rules on a temporary database:  python test_rules.py"""
import sqlite3
import tempfile
from datetime import date, timedelta
from pathlib import Path

import database as db

db.DB_PATH = Path(tempfile.mkdtemp()) / "test.db"
db.init_db()
today = date.today()


def one(sql):
    return int(db.query(sql).iloc[0, 0])


def blocked(label, action):
    try:
        action()
    except (sqlite3.Error, sqlite3.Warning, ValueError) as error:
        print(f"PASS  blocked: {label}  ({error})")
    else:
        raise SystemExit(f"FAIL  allowed: {label}")


blocked("double booking", lambda: db.book(2, 1, today, 2))
blocked("renting a car in maintenance", lambda: db.book(6, 1, today, 2))
blocked("overlapping reservation", lambda: db.book(1, 2, today + timedelta(4), 2))
before = one("SELECT COUNT(*) FROM Rentals")
blocked("advance larger than bill", lambda: db.book(3, 1, today, 1, advance=999999))
assert one("SELECT COUNT(*) FROM Rentals") == before, "rollback failed"
print("PASS  failed payment rolled back the rental too")

rid, _ = db.book(3, 1, today, 2, advance=1000)
assert one("SELECT COUNT(*) FROM Vehicles WHERE vehicle_id = 3 AND status = 'Rented'") == 1
db.return_vehicle(rid, today)
assert one("SELECT COUNT(*) FROM Vehicles WHERE vehicle_id = 3 AND status = 'Available'") == 1
print("PASS  vehicle status follows the rental")
blocked("returning twice", lambda: db.return_vehicle(rid, today))
blocked("overpayment", lambda: db.pay(rid, 999999, "Cash"))
blocked("deleting history", lambda: db.execute("DELETE FROM Rentals"))
blocked("editing audit log", lambda: db.execute("DELETE FROM Audit_Logs"))
blocked("bad CNIC", lambda: db.execute(
    "INSERT INTO Customers (full_name, cnic, phone) VALUES ('Test User', 'abc', '0300-0000000')"))

# vehicle 4 (SUV, x2.0) is seeded 2 days overdue at Rs. 12,000 a day
late_id = one("SELECT rental_id FROM vw_rentals WHERE is_overdue")
db.return_vehicle(late_id, today)
assert one(f"SELECT late_fee FROM Rentals WHERE rental_id = {late_id}") == 48000
print("PASS  late fee = 2 days x 12000 x 2.0")

for bad in ["DROP TABLE Rentals", "DELETE FROM Payments", "UPDATE Vehicles SET daily_rate = 1",
            "PRAGMA foreign_keys = OFF", "ATTACH DATABASE 'x.db' AS x", "SELECT 1; DROP TABLE Rentals"]:
    blocked(f"console: {bad}", lambda: db.run_readonly(bad))
assert len(db.run_readonly("SELECT * FROM vw_rentals")) > 0
print("\nAll checks passed.")
