<div align="center">

# 🚘 DriveDesk

### Vehicle Rental Management System

*Every booking checked, every rupee tracked.*

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-1.52%2B-FF4B4B?logo=streamlit&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-Database-003B57?logo=sqlite&logoColor=white)
![Course](https://img.shields.io/badge/Course-Advanced%20Database-6366F1)

**BS Computer Science · 5th Semester Project**

</div>

---

## 📑 Contents
[Overview](#-overview) · [Features](#-features) · [Screenshots](#-screenshots) · [Getting started](#-getting-started) · [Database design](#-database-design) · [Advanced concepts](#-advanced-database-concepts) · [Testing](#-testing) · [Viva guide](#-viva-guide) · [Team](#-team)

## 📌 Overview
DriveDesk manages a vehicle rental business: fleet, customers, bookings, returns, payments and
maintenance. The important business rules are enforced **inside the database**, so they hold even
if the user interface makes a mistake.

## ✨ Features

| Module | What it does |
|---|---|
| 📊 **Dashboard** | Collections, outstanding balance, fleet status and overdue rentals |
| 📅 **Bookings** | Rent today or reserve a future date; overlapping dates are blocked |
| 💳 **Returns & payments** | Automatic late fees, advance and part payments |
| 🚘 **Fleet** | Add vehicles and manage maintenance jobs |
| 👥 **Customers** | Register and search customers; CNIC and phone formats are checked |
| 🧠 **Reports & SQL** | Vehicle ranking, CSV export and a read-only SQL console |
| 📜 **Audit log** | Bookings, status changes, payments and maintenance recorded by triggers |

## 🖼 Screenshots

### Dashboard
![Dashboard](docs/dashboard.png)

| Bookings | Returns & payments |
|---|---|
| ![Bookings](docs/bookings.png) | ![Returns](docs/returns.png) |

*All names and records shown are fictional demo data.*

## 🚀 Getting started

**Requirements:** Python 3.10 or newer, and VS Code or any terminal.

```bash
# 1. Open the project folder in VS Code, then install the libraries
pip install -r requirements.txt

# 2. Start the app
streamlit run app.py
```

The app opens at `http://localhost:8501`. On first run it creates `rental_system_v2.db` with demo data.

> **Reset the demo data:** delete `rental_system_v2.db` and refresh the page.

## 🗂 Project structure

```text
vehicle_rental/
├── app.py              # Streamlit user interface
├── database.py         # Connections, transactions and write operations
├── schema.sql          # Tables, constraints, indexes, triggers and views
├── test_rules.py       # Database rule checks
├── requirements.txt
├── docs/               # Screenshots
└── .streamlit/
    └── config.toml     # Theme
```

## 🧩 Database design

```mermaid
erDiagram
    Categories ||--o{ Vehicles : groups
    Vehicles   ||--o{ Rentals : "is booked in"
    Customers  ||--o{ Rentals : makes
    Rentals    ||--o{ Payments : receives
    Vehicles   ||--o{ Maintenance : undergoes
```

`Audit_Logs` stands alone and is filled by triggers. The diagram draws automatically on GitHub.

| Table | Stores |
|---|---|
| `Categories` | Vehicle type and late-fee multiplier |
| `Vehicles` | Registration, model, daily rate and status |
| `Customers` | Name, CNIC and phone |
| `Rentals` | Dates, agreed rate, late fee and status |
| `Payments` | Amount, method and time |
| `Maintenance` | Work, cost, opening and closing dates |
| `Audit_Logs` | History of important actions |

### Rental life cycle

```mermaid
stateDiagram-v2
    [*] --> Reserved : future date
    [*] --> Active : starts today
    Reserved --> Active : hand over
    Reserved --> Cancelled : cancel
    Active --> Completed : return
    Completed --> [*]
    Cancelled --> [*]
```

## ⚙ Advanced database concepts

**7 tables · 13 triggers · 4 indexes · 3 views**

| Concept | How it is used |
|---|---|
| **Normalization (3NF)** | Categories, vehicles and customers are stored once and linked by keys |
| **Controlled denormalization** | `Vehicles.status` and `late_fee` are stored and maintained by triggers |
| **Constraints** | Primary key, foreign key, UNIQUE, CHECK and NOT NULL |
| **Triggers** | Overlap prevention, status flow, late fee, payment limit and audit log |
| **Transactions (ACID)** | A booking and its advance are saved together or not at all |
| **Concurrency control** | `BEGIN IMMEDIATE` takes the write lock before the transaction reads |
| **Indexes** | Partial unique indexes and a composite date index |
| **Views, CTE, window functions** | Rental report, vehicle ranking and running collection total |

### Business rules
- A vehicle cannot have two bookings on overlapping dates.
- A vehicle in maintenance cannot be handed over.
- A payment cannot be more than the remaining balance.
- Rental history cannot be deleted, and audit log entries cannot be edited or deleted.
- **Late fee** = late days × daily rate × category multiplier (Hatchback 1.25, Sedan 1.5, SUV 2.0).

## 🧪 Testing

```bash
python test_rules.py
```

Runs on a temporary database, so your data is not affected. It checks double booking, rollback,
overpayment, late fees and that the SQL console refuses to change data.

## 🛠 Improvements over version 1

| Earlier problem | Solution |
|---|---|
| SQL console could delete a table | Read-only connection with SQLite authorizer |
| Database allowed double booking | Partial unique index and triggers |
| Crash when there were no customers | Checked before showing the form |
| Cars with identical labels were confused | Selection by primary key |
| Empty customer details were accepted | CHECK constraints |
| Success messages disappeared | Message kept in session state |
| Deprecated `use_container_width` | `width="stretch"` |
| Database path depended on the current folder | Path based on the project folder |
| Connections could stay open | Closed in `finally` |

## 🎓 Viva guide

<details>
<summary><b>Why are there no stored procedures?</b></summary>

SQLite does not support them. Rules live in triggers, and multi-step operations are Python
functions that run inside one transaction.
</details>

<details>
<summary><b>How are overlapping bookings detected?</b></summary>

Two date ranges overlap when `new_start < old_due AND new_due > old_start`.
A return day can be the next booking's start day.
</details>

<details>
<summary><b>Why is daily_rate stored in Rentals?</b></summary>

It is the price agreed on the booking day. Changing a vehicle's rate later must not change old bills.
</details>

<details>
<summary><b>What happens if the advance payment fails?</b></summary>

The whole transaction rolls back, so the rental is not saved either.
</details>

## 🔭 Limitations and future work
- No login or user roles yet: anyone who can open the app can use every page.
- SQLite suits a demo. A larger system could move to PostgreSQL for row-level locks,
  exclusion constraints and stored procedures.

## 👥 Team

| Name | Roll number | Contribution |
|---|---|---|
| *Your name* | *Roll no.* | *Your part* |
| *Member name* | *Roll no.* | *Their part* |

**Instructor:** *Teacher's name*
