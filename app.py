"""Vehicle Rental Management System - run with:  streamlit run app.py"""
import sqlite3
from datetime import date, timedelta

import pandas as pd
import plotly.express as px
import streamlit as st

import database as db

st.set_page_config(page_title="DriveDesk | Vehicle Rental", page_icon="🚘", layout="wide")


@st.cache_resource
def setup():
    db.init_db()


if not db.DB_PATH.exists():  # database deleted to reset the demo
    setup.clear()
setup()

COLORS = {"Available": "#10b981", "Rented": "#6366f1", "Maintenance": "#f59e0b"}
METHODS = ["Cash", "Bank Transfer", "Card"]


def header(title, subtitle):
    st.title(title)
    st.caption(subtitle)


def rs(value):
    return f"Rs. {value:,.0f}"


def table(df, empty="No records yet."):
    if df.empty:
        st.info(empty)
        return
    money = {c: st.column_config.NumberColumn(format="Rs. %d")
             for c in ["daily_rate", "late_fee", "total", "paid", "balance", "revenue",
                       "cost", "collected", "running_total", "amount"] if c in df.columns}
    st.dataframe(df, width="stretch", hide_index=True, column_config=money)


def pick(label, df, id_col, text_col, key):
    """Select by primary key, so two identical names can never be mixed up."""
    names = dict(zip(df[id_col].tolist(), df[text_col].tolist()))
    return st.selectbox(label, list(names), format_func=names.get, key=key)


def attempt(action, success):
    """Run a write, show a friendly error, and keep the success message across rerun."""
    try:
        action()
    except (sqlite3.Error, ValueError) as error:
        message = str(error)
        if "UNIQUE constraint" in message:
            message = "A record with this unique value already exists (CNIC or registration number)."
        elif "CHECK constraint" in message:
            message = "Invalid value. Check the format of every field."
        st.error(f"Not saved: {message}")
    else:
        st.session_state.flash = success
        st.rerun()


def dashboard():
    header("Dashboard", f"Live fleet overview · {date.today():%A, %d %B %Y}")
    k = db.query("""
        SELECT (SELECT IFNULL(SUM(amount), 0) FROM Payments) AS collected,
               (SELECT IFNULL(SUM(balance), 0) FROM vw_rentals) AS outstanding,
               (SELECT COUNT(*) FROM Vehicles WHERE status = 'Available') AS available,
               (SELECT COUNT(*) FROM Vehicles) AS fleet,
               (SELECT COUNT(*) FROM vw_rentals WHERE status = 'Active') AS active,
               (SELECT COUNT(*) FROM vw_rentals WHERE is_overdue) AS overdue""").iloc[0]
    a, b = st.columns(2)
    a.metric("Collected", rs(k.collected), border=True)
    b.metric("Outstanding", rs(k.outstanding), border=True)
    c, d, e = st.columns(3)
    c.metric("Available", f"{k.available} / {k.fleet}", border=True)
    d.metric("Active rentals", int(k.active), border=True)
    e.metric("Overdue", int(k.overdue), border=True)

    left, right = st.columns([2, 1])
    with left.container(border=True):
        st.subheader("Monthly collections")
        data = db.query("SELECT * FROM vw_monthly_collections")
        if not data.empty:
            fig = px.bar(data, x="month", y="collected", labels={"month": "", "collected": "Rupees"})
            fig.update_traces(marker_color="#6366f1")
            fig.update_xaxes(type="category")
            fig.update_layout(height=300, margin=dict(l=0, r=0, t=10, b=0))
            st.plotly_chart(fig, width="stretch")
    with right.container(border=True):
        st.subheader("Fleet status")
        data = db.query("SELECT status, COUNT(*) AS vehicles FROM Vehicles GROUP BY status")
        if not data.empty:
            fig = px.pie(data, names="status", values="vehicles", hole=0.65, color="status",
                         color_discrete_map=COLORS)
            fig.update_layout(height=300, margin=dict(l=0, r=0, t=10, b=0), legend=dict(orientation="h"))
            st.plotly_chart(fig, width="stretch")

    st.subheader("Vehicles out now")
    table(db.query("""SELECT rental_id, customer, vehicle, due_date, balance,
                      CASE WHEN is_overdue THEN '🔴 Overdue' ELSE '🟢 On time' END AS state
                      FROM vw_rentals WHERE status = 'Active' ORDER BY due_date"""),
          "No vehicles are out.")


def bookings():
    header("Bookings", "Rent today or reserve for a future date. Overlapping dates are blocked by the database.")
    cars = db.query("""SELECT vehicle_id, brand || ' ' || model || ' · ' || registration_no || ' · Rs. '
                       || daily_rate || '/day · ' || status AS label, daily_rate, status FROM Vehicles
                       ORDER BY brand, model""")
    people = db.query("SELECT customer_id, full_name || ' (' || cnic || ')' AS label FROM Customers ORDER BY full_name")
    if cars.empty or people.empty:
        st.warning("Add at least one vehicle and one customer first.")
        return
    left, right = st.columns([2, 1])
    with left.container(border=True):
        start = st.date_input("Start date", date.today(), min_value=date.today())
        if start == date.today():
            cars = cars[cars.status == "Available"]
        if cars.empty:
            st.warning("No vehicle is available today. Pick a future date to reserve.")
            return
        car = pick("Vehicle", cars, "vehicle_id", "label", "book_car")
        person = pick("Customer", people, "customer_id", "label", "book_person")
        days = int(st.number_input("Number of days", 1, 30, 2))
    with right.container(border=True):
        total = int(cars.loc[cars.vehicle_id == car, "daily_rate"].iloc[0]) * days
        st.metric("Estimated bill", rs(total))
        st.write(f"Return due: **{start + timedelta(days=days):%d %b %Y}**")
        advance, method = 0, "Cash"
        if start == date.today():
            advance = int(st.number_input("Advance payment (Rs.)", min_value=0, value=0, step=500))
            method = st.selectbox("Method", METHODS)
        if st.button("Confirm booking", type="primary", width="stretch"):
            attempt(lambda: db.book(car, person, start, days, advance, method), "Booking saved.")

    st.subheader("Reservations")
    res = db.query("""SELECT rental_id, customer, vehicle, start_date, due_date, total,
                      rental_id || ' · ' || customer || ' · ' || vehicle AS label
                      FROM vw_rentals WHERE status = 'Reserved' ORDER BY start_date""")
    table(res.drop(columns="label"), "No upcoming reservations.")
    if not res.empty:
        rid = pick("Reservation", res, "rental_id", "label", "res")
        a, b, _ = st.columns([1, 1, 3])
        if a.button("Hand over vehicle", width="stretch"):
            attempt(lambda: db.hand_over(rid), "Vehicle handed over.")
        if b.button("Cancel reservation", width="stretch"):
            attempt(lambda: db.cancel(rid), "Reservation cancelled.")


def returns():
    header("Returns & payments", "Late fee = late days × daily rate × category multiplier (set by a trigger).")
    active = db.query("""SELECT rental_id, start_date, due_date,
                         rental_id || ' · ' || customer || ' · ' || vehicle AS label
                         FROM vw_rentals WHERE status = 'Active'""")
    left, right = st.columns(2)
    with left.container(border=True):
        st.subheader("Return a vehicle")
        if active.empty:
            st.info("No active rentals.")
        else:
            rid = pick("Active rental", active, "rental_id", "label", "ret")
            row = active[active.rental_id == rid].iloc[0]
            st.write(f"Due date: **{row.due_date}**")
            first = date.fromisoformat(row.start_date)
            returned = st.date_input("Return date", date.today(), min_value=first, max_value=date.today(),
                                     key=f"ret_date_{rid}")
            if st.button("Mark as returned", type="primary"):
                attempt(lambda: db.return_vehicle(rid, returned), "Vehicle returned.")
    with right.container(border=True):
        st.subheader("Receive a payment")
        due = db.query("""SELECT rental_id, balance, rental_id || ' · ' || customer || ' · balance Rs. '
                          || balance AS label FROM vw_rentals WHERE balance > 0""")
        if due.empty:
            st.success("All bills are paid.")
        else:
            rid = pick("Rental with balance", due, "rental_id", "label", "pay")
            balance = int(due.loc[due.rental_id == rid, "balance"].iloc[0])
            amount = int(st.number_input("Amount (Rs.)", 1, balance, balance, key=f"amt_{rid}_{balance}"))
            method = st.selectbox("Method", METHODS, key="pay_method")
            if st.button("Save payment", type="primary"):
                attempt(lambda: db.pay(rid, amount, method), "Payment recorded.")

    st.subheader("Full rental history")
    table(db.query("""SELECT rental_id, customer, vehicle, start_date, due_date, return_date, status,
                      late_fee, total, paid, balance FROM vw_rentals ORDER BY rental_id DESC"""))


def fleet():
    header("Fleet", "Vehicles, pricing and maintenance.")
    listing, add, service = st.tabs(["All vehicles", "Add vehicle", "Maintenance"])
    with listing:
        table(db.query("""SELECT registration_no, brand, model, c.name AS category, daily_rate, status
                          FROM Vehicles JOIN Categories c USING (category_id) ORDER BY brand, model"""))
    with add:
        cats = db.query("SELECT category_id, name FROM Categories")
        with st.form("add_car"):
            a, b = st.columns(2)
            reg = a.text_input("Registration number")
            brand = b.text_input("Brand")
            model = a.text_input("Model")
            names = dict(zip(cats.category_id.tolist(), cats.name.tolist()))
            cat = b.selectbox("Category", list(names), format_func=names.get)
            rate = int(a.number_input("Daily rate (Rs.)", min_value=1000, value=5000, step=500))
            if st.form_submit_button("Add vehicle", type="primary"):
                attempt(lambda: db.execute(
                    "INSERT INTO Vehicles (registration_no, brand, model, category_id, daily_rate) "
                    "VALUES (?, ?, ?, ?, ?)", (reg.strip().upper(), brand.strip(), model.strip(), cat, rate)),
                    "Vehicle added.")
    with service:
        free = db.query("""SELECT vehicle_id, brand || ' ' || model || ' · ' || registration_no AS label
                           FROM Vehicles WHERE status = 'Available'""")
        if not free.empty:
            with st.form("maint"):
                car = pick("Vehicle", free, "vehicle_id", "label", "m_car")
                what = st.text_input("Work needed")
                cost = int(st.number_input("Cost (Rs.)", min_value=0, value=0, step=500))
                if st.form_submit_button("Send to maintenance"):
                    attempt(lambda: db.execute(
                        "INSERT INTO Maintenance (vehicle_id, description, cost) VALUES (?, ?, ?)",
                        (car, what.strip(), cost)), "Vehicle sent to maintenance.")
        jobs = db.query("""SELECT maintenance_id, brand || ' ' || model AS vehicle, description, cost, opened_on,
                           maintenance_id || ' · ' || brand || ' ' || model || ' · ' || description AS label
                           FROM Maintenance JOIN Vehicles USING (vehicle_id) WHERE closed_on IS NULL""")
        table(jobs.drop(columns="label"), "No open maintenance jobs.")
        if not jobs.empty:
            job = pick("Open job", jobs, "maintenance_id", "label", "job")
            if st.button("Mark job complete"):
                attempt(lambda: db.execute("UPDATE Maintenance SET closed_on = date('now', 'localtime') "
                                           "WHERE maintenance_id = ?", (job,)), "Vehicle is available again.")


def customers():
    header("Customers", "The database checks CNIC and phone formats.")
    with st.form("add_cust"):
        a, b, c = st.columns(3)
        name = a.text_input("Full name")
        cnic = b.text_input("CNIC", placeholder="00000-0000000-0")
        phone = c.text_input("Phone", placeholder="0300-0000000")
        if st.form_submit_button("Add customer", type="primary"):
            attempt(lambda: db.execute("INSERT INTO Customers (full_name, cnic, phone) VALUES (?, ?, ?)",
                                       (name.strip(), cnic.strip(), phone.strip())), "Customer registered.")
    search = st.text_input("Search by name or CNIC")
    table(db.query("""
        SELECT c.full_name, c.cnic, c.phone, COUNT(r.rental_id) AS bookings,
               IFNULL(SUM(r.paid), 0) AS paid, IFNULL(SUM(r.balance), 0) AS balance
        FROM Customers c LEFT JOIN vw_rentals r ON r.cnic = c.cnic
        WHERE c.full_name LIKE ? OR c.cnic LIKE ?
        GROUP BY c.customer_id ORDER BY paid DESC""", (f"%{search}%",) * 2), "No matching customer.")


EXAMPLES = {
    "JOIN + GROUP BY + HAVING": """SELECT c.full_name, COUNT(*) AS rentals
FROM Customers c JOIN Rentals r ON r.customer_id = c.customer_id
GROUP BY c.customer_id
HAVING COUNT(*) >= 2
ORDER BY rentals DESC;""",
    "Window function (rank in category)": """SELECT category, vehicle, revenue,
       DENSE_RANK() OVER (PARTITION BY category ORDER BY revenue DESC) AS rank_in_category
FROM vw_vehicle_performance;""",
    "CTE + subquery": """WITH spend AS (
    SELECT customer, SUM(total) AS spent FROM vw_rentals GROUP BY customer
)
SELECT * FROM spend WHERE spent > (SELECT AVG(spent) FROM spend);""",
    "Show all triggers": "SELECT name, tbl_name FROM sqlite_master WHERE type = 'trigger';",
}


def reports():
    header("Reports & SQL", "Views, window functions and a read-only console for your viva.")
    st.subheader("Vehicle performance")
    perf = db.query("SELECT revenue_rank, vehicle, category, completed_rentals, revenue "
                    "FROM vw_vehicle_performance ORDER BY revenue_rank")
    table(perf)
    st.download_button("Download CSV", perf.to_csv(index=False), "vehicle_performance.csv", "text/csv")
    st.subheader("Collections with running total")
    table(db.query("SELECT * FROM vw_monthly_collections"))

    st.subheader("SQL console (read-only)")
    name = st.selectbox("Example query", list(EXAMPLES))
    sql = st.text_area("SQL", EXAMPLES[name], height=170, key=f"sql_{name}")
    if st.button("Run query", type="primary"):
        try:
            table(db.run_readonly(sql), "The query returned no rows.")
        except (sqlite3.Error, sqlite3.Warning) as error:
            st.error(f"SQL error: {error}")


def audit():
    header("Audit log", "Written by triggers. It cannot be edited or deleted.")
    table(db.query("SELECT * FROM Audit_Logs ORDER BY log_id DESC LIMIT 500"))


page = st.navigation([
    st.Page(dashboard, title="Dashboard", icon="📊", default=True),
    st.Page(bookings, title="Bookings", icon="📅"),
    st.Page(returns, title="Returns & payments", icon="💳"),
    st.Page(fleet, title="Fleet", icon="🚘"),
    st.Page(customers, title="Customers", icon="👥"),
    st.Page(reports, title="Reports & SQL", icon="🧠"),
    st.Page(audit, title="Audit log", icon="📜"),
])
st.sidebar.markdown("### DriveDesk\nVehicle Rental DBMS")
if "flash" in st.session_state:
    st.success(st.session_state.pop("flash"))
page.run()
