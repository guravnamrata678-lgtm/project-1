import re
import sqlite3
from datetime import date, datetime

from flask import Flask, render_template, request, redirect, url_for, flash, g

app = Flask(__name__)
app.secret_key = "change-this-secret-key"

DB = "db.sqlite"
PER_PAGE = 5

# Price per night, by room type
ROOM_RATES = {
    "Single": 1500,
    "Double": 2500,
    "Deluxe": 4000,
    "Suite": 7000,
}
STATUSES = ["Booked", "Checked-in", "Checked-out", "Cancelled"]

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
PHONE_RE = re.compile(r"^[6-9]\d{9}$")  # 10-digit Indian mobile number
NAME_RE = re.compile(r"^[A-Za-z][A-Za-z .'-]{1,59}$")


# ---------- Database ----------
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    with sqlite3.connect(DB) as con:
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guest_name TEXT NOT NULL,
                email TEXT NOT NULL,
                phone TEXT NOT NULL,
                room_type TEXT NOT NULL,
                check_in TEXT NOT NULL,
                check_out TEXT NOT NULL,
                days INTEGER NOT NULL,
                total_cost REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'Booked',
                created_at TEXT NOT NULL
            )
            """
        )


# ---------- Validation ----------
def validate(form, is_edit=False):
    errors = []
    data = {
        "guest_name": form.get("guest_name", "").strip(),
        "email": form.get("email", "").strip().lower(),
        "phone": form.get("phone", "").strip(),
        "room_type": form.get("room_type", "").strip(),
        "check_in": form.get("check_in", "").strip(),
        "check_out": form.get("check_out", "").strip(),
        "status": form.get("status", "Booked").strip(),
    }

    if not NAME_RE.match(data["guest_name"]):
        errors.append("Guest name must be 2-60 characters (letters, spaces, . ' - only).")
    if not EMAIL_RE.match(data["email"]):
        errors.append("Enter a valid email address.")
    if not PHONE_RE.match(data["phone"]):
        errors.append("Phone must be a 10-digit number starting with 6, 7, 8 or 9.")
    if data["room_type"] not in ROOM_RATES:
        errors.append("Select a valid room type.")
    if data["status"] not in STATUSES:
        errors.append("Select a valid status.")

    days, total = 0, 0
    try:
        cin = datetime.strptime(data["check_in"], "%Y-%m-%d").date()
        cout = datetime.strptime(data["check_out"], "%Y-%m-%d").date()
        if not is_edit and cin < date.today():
            errors.append("Check-in date cannot be in the past.")
        if cout <= cin:
            errors.append("Check-out must be after check-in.")
        else:
            days = (cout - cin).days
            if days > 90:
                errors.append("Maximum stay is 90 days.")
    except ValueError:
        errors.append("Enter valid check-in and check-out dates.")

    if not errors:
        total = days * ROOM_RATES[data["room_type"]]  # automatic cost calculation
    data["days"] = days
    data["total_cost"] = total
    return errors, data


# ---------- Listing helper (search + filter + pagination) ----------
def render_index(form=None, edit_id=None):
    q = request.args.get("q", "").strip()
    room_type = request.args.get("room_type", "").strip()
    status = request.args.get("status", "").strip()
    page = max(request.args.get("page", 1, type=int), 1)

    where, params = [], []
    if q:
        where.append("(guest_name LIKE ? OR email LIKE ? OR phone LIKE ?)")
        params += [f"%{q}%"] * 3
    if room_type in ROOM_RATES:
        where.append("room_type = ?")
        params.append(room_type)
    if status in STATUSES:
        where.append("status = ?")
        params.append(status)
    clause = ("WHERE " + " AND ".join(where)) if where else ""

    db = get_db()
    total_rows = db.execute(f"SELECT COUNT(*) FROM bookings {clause}", params).fetchone()[0]
    total_pages = max((total_rows + PER_PAGE - 1) // PER_PAGE, 1)
    page = min(page, total_pages)

    rows = db.execute(
        f"SELECT * FROM bookings {clause} ORDER BY id DESC LIMIT ? OFFSET ?",
        params + [PER_PAGE, (page - 1) * PER_PAGE],
    ).fetchall()

    return render_template(
        "index.html",
        bookings=rows,
        q=q,
        room_type=room_type,
        status=status,
        page=page,
        total_pages=total_pages,
        total_rows=total_rows,
        rates=ROOM_RATES,
        statuses=STATUSES,
        form=form or {},
        edit_id=edit_id,
    )


# ---------- Routes ----------
@app.route("/")
def index():
    return render_index()


@app.route("/add", methods=["POST"])
def add():
    errors, data = validate(request.form)
    if errors:
        for e in errors:
            flash(e, "danger")
        return render_index(form=request.form)

    db = get_db()
    db.execute(
        """INSERT INTO bookings
           (guest_name, email, phone, room_type, check_in, check_out,
            days, total_cost, status, created_at)
           VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (data["guest_name"], data["email"], data["phone"], data["room_type"],
         data["check_in"], data["check_out"], data["days"], data["total_cost"],
         data["status"], datetime.now().isoformat(timespec="seconds")),
    )
    db.commit()
    flash(f"Booking added. Total cost: ₹{data['total_cost']:,.0f} for {data['days']} day(s).", "success")
    return redirect(url_for("index"))


@app.route("/edit/<int:booking_id>", methods=["GET", "POST"])
def edit(booking_id):
    db = get_db()
    booking = db.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
    if booking is None:
        flash("Booking not found.", "danger")
        return redirect(url_for("index"))

    if request.method == "GET":
        return render_index(form=dict(booking), edit_id=booking_id)

    errors, data = validate(request.form, is_edit=True)
    if errors:
        for e in errors:
            flash(e, "danger")
        return render_index(form=request.form, edit_id=booking_id)

    db.execute(
        """UPDATE bookings SET guest_name=?, email=?, phone=?, room_type=?,
           check_in=?, check_out=?, days=?, total_cost=?, status=? WHERE id=?""",
        (data["guest_name"], data["email"], data["phone"], data["room_type"],
         data["check_in"], data["check_out"], data["days"], data["total_cost"],
         data["status"], booking_id),
    )
    db.commit()
    flash(f"Booking updated. New total: ₹{data['total_cost']:,.0f}.", "success")
    return redirect(url_for("index"))


@app.route("/delete/<int:booking_id>", methods=["POST"])
def delete(booking_id):
    db = get_db()
    db.execute("DELETE FROM bookings WHERE id = ?", (booking_id,))
    db.commit()
    flash("Booking deleted.", "warning")
    return redirect(url_for("index"))


@app.route("/dashboard")
def dashboard():
    db = get_db()
    summary = db.execute(
        """SELECT COUNT(*) AS total,
                  COALESCE(SUM(CASE WHEN status != 'Cancelled' THEN total_cost END), 0) AS revenue,
                  COALESCE(AVG(CASE WHEN status != 'Cancelled' THEN total_cost END), 0) AS avg_cost,
                  COALESCE(SUM(CASE WHEN status != 'Cancelled' THEN days END), 0) AS nights
           FROM bookings"""
    ).fetchone()

    by_room = db.execute(
        """SELECT room_type, COUNT(*) AS cnt,
                  COALESCE(SUM(CASE WHEN status != 'Cancelled' THEN total_cost END), 0) AS revenue
           FROM bookings GROUP BY room_type"""
    ).fetchall()
    room_map = {r["room_type"]: r for r in by_room}

    by_status = db.execute(
        "SELECT status, COUNT(*) AS cnt FROM bookings GROUP BY status"
    ).fetchall()
    status_map = {r["status"]: r["cnt"] for r in by_status}

    monthly = db.execute(
        """SELECT substr(check_in, 1, 7) AS month, SUM(total_cost) AS revenue
           FROM bookings WHERE status != 'Cancelled'
           GROUP BY month ORDER BY month"""
    ).fetchall()

    return render_template(
        "dashboard.html",
        summary=summary,
        room_labels=list(ROOM_RATES.keys()),
        room_counts=[room_map[r]["cnt"] if r in room_map else 0 for r in ROOM_RATES],
        room_revenue=[room_map[r]["revenue"] if r in room_map else 0 for r in ROOM_RATES],
        status_labels=STATUSES,
        status_counts=[status_map.get(s, 0) for s in STATUSES],
        month_labels=[m["month"] for m in monthly],
        month_revenue=[m["revenue"] for m in monthly],
    )


init_db()

if __name__ == "__main__":
    app.run(debug=True)