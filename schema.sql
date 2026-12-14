-- Vehicle Rental Management System (SQLite). Money is stored as whole rupees.
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS Categories (
    category_id     INTEGER PRIMARY KEY,
    name            TEXT NOT NULL UNIQUE,
    late_multiplier REAL NOT NULL CHECK (late_multiplier >= 1)
);

CREATE TABLE IF NOT EXISTS Vehicles (
    vehicle_id      INTEGER PRIMARY KEY,
    registration_no TEXT NOT NULL UNIQUE CHECK (length(trim(registration_no)) > 0),
    brand           TEXT NOT NULL CHECK (length(trim(brand)) > 0),
    model           TEXT NOT NULL CHECK (length(trim(model)) > 0),
    category_id     INTEGER NOT NULL REFERENCES Categories(category_id),
    daily_rate      INTEGER NOT NULL CHECK (daily_rate > 0),
    status          TEXT NOT NULL DEFAULT 'Available'
                    CHECK (status IN ('Available', 'Rented', 'Maintenance'))
);

CREATE TABLE IF NOT EXISTS Customers (
    customer_id INTEGER PRIMARY KEY,
    full_name   TEXT NOT NULL CHECK (length(trim(full_name)) >= 3),
    cnic        TEXT NOT NULL UNIQUE
                CHECK (cnic GLOB '[0-9][0-9][0-9][0-9][0-9]-[0-9][0-9][0-9][0-9][0-9][0-9][0-9]-[0-9]'),
    phone       TEXT NOT NULL
                CHECK (phone GLOB '03[0-9][0-9]-[0-9][0-9][0-9][0-9][0-9][0-9][0-9]')
);

-- daily_rate is copied at booking time so later price changes do not alter old bills.
CREATE TABLE IF NOT EXISTS Rentals (
    rental_id   INTEGER PRIMARY KEY,
    vehicle_id  INTEGER NOT NULL REFERENCES Vehicles(vehicle_id),
    customer_id INTEGER NOT NULL REFERENCES Customers(customer_id),
    start_date  TEXT NOT NULL,
    due_date    TEXT NOT NULL,
    return_date TEXT,
    daily_rate  INTEGER NOT NULL CHECK (daily_rate > 0),
    late_fee    INTEGER NOT NULL DEFAULT 0 CHECK (late_fee >= 0),
    status      TEXT NOT NULL CHECK (status IN ('Reserved', 'Active', 'Completed', 'Cancelled')),
    CHECK (due_date > start_date),
    CHECK (return_date IS NULL OR return_date >= start_date),
    CHECK ((status = 'Completed') = (return_date IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS Payments (
    payment_id INTEGER PRIMARY KEY,
    rental_id  INTEGER NOT NULL REFERENCES Rentals(rental_id),
    amount     INTEGER NOT NULL CHECK (amount > 0),
    method     TEXT NOT NULL CHECK (method IN ('Cash', 'Bank Transfer', 'Card')),
    paid_at    TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS Maintenance (
    maintenance_id INTEGER PRIMARY KEY,
    vehicle_id     INTEGER NOT NULL REFERENCES Vehicles(vehicle_id),
    description    TEXT NOT NULL CHECK (length(trim(description)) > 0),
    cost           INTEGER NOT NULL DEFAULT 0 CHECK (cost >= 0),
    opened_on      TEXT NOT NULL DEFAULT (date('now', 'localtime')),
    closed_on      TEXT
);

CREATE TABLE IF NOT EXISTS Audit_Logs (
    log_id      INTEGER PRIMARY KEY,
    action_type TEXT NOT NULL,
    details     TEXT NOT NULL,
    logged_at   TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- ---------- Indexes ----------
CREATE UNIQUE INDEX IF NOT EXISTS ux_one_active_rental
    ON Rentals(vehicle_id) WHERE status = 'Active';          -- partial unique index
CREATE UNIQUE INDEX IF NOT EXISTS ux_one_open_job
    ON Maintenance(vehicle_id) WHERE closed_on IS NULL;
CREATE INDEX IF NOT EXISTS ix_rental_dates ON Rentals(vehicle_id, start_date, due_date);
CREATE INDEX IF NOT EXISTS ix_payment_rental ON Payments(rental_id);

-- ---------- Triggers: business rules ----------
CREATE TRIGGER IF NOT EXISTS trg_rental_validate
BEFORE INSERT ON Rentals
BEGIN
    SELECT RAISE(ABORT, 'A new rental must be Active or Reserved')
    WHERE NEW.status NOT IN ('Active', 'Reserved');

    SELECT RAISE(ABORT, 'These dates overlap another booking of this vehicle')
    WHERE EXISTS (SELECT 1 FROM Rentals r
                  WHERE r.vehicle_id = NEW.vehicle_id
                    AND r.status IN ('Active', 'Reserved')
                    AND NEW.start_date < r.due_date
                    AND NEW.due_date > r.start_date);

    SELECT RAISE(ABORT, 'Vehicle is not available right now')
    WHERE NEW.status = 'Active'
      AND (SELECT status FROM Vehicles WHERE vehicle_id = NEW.vehicle_id) <> 'Available';
END;

CREATE TRIGGER IF NOT EXISTS trg_rental_status_flow
BEFORE UPDATE OF status ON Rentals
BEGIN
    SELECT RAISE(ABORT, 'This status change is not allowed')
    WHERE NOT ((OLD.status = 'Reserved' AND NEW.status IN ('Active', 'Cancelled'))
            OR (OLD.status = 'Active'   AND NEW.status = 'Completed'));

    SELECT RAISE(ABORT, 'Vehicle is not available for handover')
    WHERE NEW.status = 'Active'
      AND (SELECT status FROM Vehicles WHERE vehicle_id = NEW.vehicle_id) <> 'Available';
END;

CREATE TRIGGER IF NOT EXISTS trg_rental_terms_locked
BEFORE UPDATE OF vehicle_id, customer_id, start_date, due_date, daily_rate ON Rentals
BEGIN
    SELECT RAISE(ABORT, 'Booking terms cannot be changed');
END;

CREATE TRIGGER IF NOT EXISTS trg_rental_no_delete
BEFORE DELETE ON Rentals
BEGIN
    SELECT RAISE(ABORT, 'Rental history cannot be deleted');
END;

CREATE TRIGGER IF NOT EXISTS trg_payment_validate
BEFORE INSERT ON Payments
BEGIN
    SELECT RAISE(ABORT, 'Payments are accepted only for active or completed rentals')
    WHERE (SELECT status FROM Rentals WHERE rental_id = NEW.rental_id)
          NOT IN ('Active', 'Completed');

    SELECT RAISE(ABORT, 'Payment is more than the remaining balance')
    WHERE NEW.amount >
          (SELECT CAST(julianday(due_date) - julianday(start_date) AS INTEGER) * daily_rate + late_fee
             FROM Rentals WHERE rental_id = NEW.rental_id)
        - (SELECT IFNULL(SUM(amount), 0) FROM Payments WHERE rental_id = NEW.rental_id);
END;

CREATE TRIGGER IF NOT EXISTS trg_maintenance_validate
BEFORE INSERT ON Maintenance
BEGIN
    SELECT RAISE(ABORT, 'Only an available vehicle can be sent to maintenance')
    WHERE (SELECT status FROM Vehicles WHERE vehicle_id = NEW.vehicle_id) <> 'Available';
END;

-- ---------- Triggers: automation and audit ----------
CREATE TRIGGER IF NOT EXISTS trg_rental_created
AFTER INSERT ON Rentals
BEGIN
    UPDATE Vehicles SET status = 'Rented'
     WHERE vehicle_id = NEW.vehicle_id AND NEW.status = 'Active';
    INSERT INTO Audit_Logs (action_type, details)
    VALUES ('BOOKING_' || upper(NEW.status),
            'Rental ' || NEW.rental_id || ': vehicle ' || NEW.vehicle_id || ', customer ' || NEW.customer_id);
END;

CREATE TRIGGER IF NOT EXISTS trg_rental_changed
AFTER UPDATE OF status ON Rentals
BEGIN
    UPDATE Vehicles SET status = 'Rented'
     WHERE vehicle_id = NEW.vehicle_id AND NEW.status = 'Active';
    UPDATE Vehicles SET status = 'Available'
     WHERE vehicle_id = NEW.vehicle_id AND NEW.status = 'Completed';
    -- late fee = days late x daily rate x category multiplier
    UPDATE Rentals
       SET late_fee = CAST(ROUND(
               MAX(0, julianday(NEW.return_date) - julianday(NEW.due_date)) * NEW.daily_rate *
               (SELECT c.late_multiplier FROM Vehicles v JOIN Categories c USING (category_id)
                 WHERE v.vehicle_id = NEW.vehicle_id)) AS INTEGER)
     WHERE rental_id = NEW.rental_id AND NEW.status = 'Completed';
    INSERT INTO Audit_Logs (action_type, details)
    VALUES ('RENTAL_' || upper(NEW.status), 'Rental ' || NEW.rental_id || ': ' || OLD.status || ' -> ' || NEW.status);
END;

CREATE TRIGGER IF NOT EXISTS trg_payment_logged
AFTER INSERT ON Payments
BEGIN
    INSERT INTO Audit_Logs (action_type, details)
    VALUES ('PAYMENT', 'Rs. ' || NEW.amount || ' for rental ' || NEW.rental_id);
END;

CREATE TRIGGER IF NOT EXISTS trg_maintenance_open
AFTER INSERT ON Maintenance WHEN NEW.closed_on IS NULL
BEGIN
    UPDATE Vehicles SET status = 'Maintenance' WHERE vehicle_id = NEW.vehicle_id;
    INSERT INTO Audit_Logs (action_type, details)
    VALUES ('MAINTENANCE_OPEN', 'Vehicle ' || NEW.vehicle_id || ': ' || NEW.description);
END;

CREATE TRIGGER IF NOT EXISTS trg_maintenance_close
AFTER UPDATE OF closed_on ON Maintenance WHEN OLD.closed_on IS NULL AND NEW.closed_on IS NOT NULL
BEGIN
    UPDATE Vehicles SET status = 'Available' WHERE vehicle_id = NEW.vehicle_id;
    INSERT INTO Audit_Logs (action_type, details)
    VALUES ('MAINTENANCE_CLOSED', 'Vehicle ' || NEW.vehicle_id);
END;

CREATE TRIGGER IF NOT EXISTS trg_audit_no_update BEFORE UPDATE ON Audit_Logs
BEGIN SELECT RAISE(ABORT, 'Audit log is read-only'); END;
CREATE TRIGGER IF NOT EXISTS trg_audit_no_delete BEFORE DELETE ON Audit_Logs
BEGIN SELECT RAISE(ABORT, 'Audit log is read-only'); END;

-- ---------- Views: joins, CTEs, window functions ----------
CREATE VIEW IF NOT EXISTS vw_rentals AS
WITH paid AS (
    SELECT rental_id, SUM(amount) AS paid FROM Payments GROUP BY rental_id
), base AS (
    SELECT r.*,
           CAST(julianday(due_date) - julianday(start_date) AS INTEGER) AS days
    FROM Rentals r
)
SELECT b.rental_id, c.full_name AS customer, c.cnic,
       v.brand || ' ' || v.model AS vehicle, v.registration_no,
       b.start_date, b.due_date, b.return_date, b.days, b.daily_rate, b.late_fee, b.status,
       CASE WHEN b.status = 'Cancelled' THEN 0 ELSE b.days * b.daily_rate + b.late_fee END AS total,
       IFNULL(p.paid, 0) AS paid,
       CASE WHEN b.status IN ('Active', 'Completed')
            THEN b.days * b.daily_rate + b.late_fee - IFNULL(p.paid, 0) ELSE 0 END AS balance,
       (b.status = 'Active' AND b.due_date < date('now', 'localtime')) AS is_overdue
FROM base b
JOIN Customers c USING (customer_id)
JOIN Vehicles  v USING (vehicle_id)
LEFT JOIN paid p ON p.rental_id = b.rental_id;

CREATE VIEW IF NOT EXISTS vw_vehicle_performance AS
SELECT v.vehicle_id, v.brand || ' ' || v.model AS vehicle, v.registration_no, cat.name AS category,
       COUNT(r.rental_id) AS completed_rentals,
       IFNULL(SUM(CAST(julianday(r.due_date) - julianday(r.start_date) AS INTEGER) * r.daily_rate
                  + r.late_fee), 0) AS revenue,
       RANK() OVER (ORDER BY IFNULL(SUM(CAST(julianday(r.due_date) - julianday(r.start_date) AS INTEGER)
                  * r.daily_rate + r.late_fee), 0) DESC) AS revenue_rank
FROM Vehicles v
JOIN Categories cat USING (category_id)
LEFT JOIN Rentals r ON r.vehicle_id = v.vehicle_id AND r.status = 'Completed'
GROUP BY v.vehicle_id;

CREATE VIEW IF NOT EXISTS vw_monthly_collections AS
SELECT strftime('%Y-%m', paid_at) AS month,
       SUM(amount) AS collected,
       SUM(SUM(amount)) OVER (ORDER BY strftime('%Y-%m', paid_at)) AS running_total
FROM Payments
GROUP BY month;
