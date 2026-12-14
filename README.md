# DriveDesk: Vehicle Rental Management System
Advanced Database semester project (Python, SQLite, Streamlit).

## Run in VS Code
Open this folder, then in the terminal:

    pip install -r requirements.txt
    streamlit run app.py

A new database, `rental_system_v2.db`, is created with fictional demo data. Your old
`rental_system.db` is not touched, and its records are not copied over.
`python test_rules.py` checks the database rules.

## Bugs found in the first version
| # | Problem | Fix |
|---|---------|-----|
| 1 | SQL console could run `DROP TABLE`; it showed an error but the table was still deleted | Read-only connection plus SQLite authorizer |
| 2 | Database allowed the same car to be rented twice, or rented while in maintenance | Partial unique index and triggers |
| 3 | No customers meant a crash on the booking screen | Checked before drawing the form |
| 4 | Two cars with the same name and rate: the first was always booked | Selection by primary key |
| 5 | Empty name, CNIC or phone was accepted | CHECK constraints |
| 6 | Success messages vanished because of `st.rerun()` | Message kept in session state |
| 7 | `use_container_width` is deprecated in Streamlit | `width="stretch"` |
| 8 | Relative database path: running from another folder created a second database | Path based on the script's folder |
| 9 | Connection stayed open when the script stopped early | Closed in `finally` |

## Database concepts to explain in the viva
| Concept | Where |
|---|---|
| Normalization (3NF) | `Categories` is separate from `Vehicles`; customer and vehicle data are not repeated in `Rentals`. `daily_rate` in `Rentals` is deliberate: it is the price agreed on the booking day. `Vehicles.status` and `late_fee` are stored derived values kept correct by triggers (controlled denormalization). |
| Constraints | PK, FK, UNIQUE, CHECK, NOT NULL in `schema.sql` |
| Triggers | Overlap prevention, status flow, late fee, payment limit, audit log |
| Transactions (ACID) | `transaction()` in `database.py`; booking and advance commit or roll back together |
| Concurrency | `BEGIN IMMEDIATE` takes the write lock before reading |
| Indexes | Partial unique indexes and a composite date index |
| Views, CTE, window functions | `vw_rentals`, `vw_vehicle_performance`, `vw_monthly_collections` |

## Likely viva questions
**Why no stored procedures?** SQLite does not support them. Rules live in triggers, and multi-step
operations live in Python functions inside one transaction.

**How do you detect overlapping bookings?** Two ranges overlap when `new_start < old_due AND new_due > old_start`.
The return day can be the next booking's start day.

**How would you scale this?** Move to PostgreSQL: row-level locks, exclusion constraints for date ranges,
stored procedures and user roles.

## Limitations
No login or user roles. Anyone who can open the app can use every page.
