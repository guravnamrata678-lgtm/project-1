import os
import sqlite3

from flask import Flask, flash, redirect, render_template, request, url_for

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(BASE_DIR, "db.sqlite")

app = Flask(__name__)
app.secret_key = "change-me-in-production"  # needed for flash messages

DEPARTMENTS = ["HR", "Engineering", "Sales", "Marketing", "Finance"]
PER_PAGE = 5

# Salary bands used by the dashboard chart (band number -> label)
BAND_LABELS = ["Under 50K", "50K - 60K", "60K - 70K", "70K - 80K", "80K+"]


# ---------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------
def get_db():
    """Open a connection to the SQLite database."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # access columns by name
    return conn


def init_db():
    """Delete db.sqlite if it exists, then create a fresh one with sample data."""
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)

    conn = get_db()
    conn.execute(
        """
        CREATE TABLE employees (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            name       TEXT NOT NULL,
            email      TEXT NOT NULL UNIQUE,
            department TEXT NOT NULL,
            salary     INTEGER NOT NULL
        )
        """
    )
    conn.executemany(
        "INSERT INTO employees (name, email, department, salary) VALUES (?, ?, ?, ?)",
        [
            ("Akshu Patil", "akshu@example.com", "Engineering", 85000),
            ("Rahul Mehta", "rahul@example.com", "Sales", 62000),
            ("Anita Rao", "anita@example.com", "HR", 58000),
            ("Sara Khan", "sara@example.com", "Marketing", 64000),
            ("Vikram Singh", "vikram@example.com", "Finance", 72000),
            ("Neha Joshi", "neha@example.com", "Engineering", 91000),
            ("Arjun Nair", "arjun@example.com", "Sales", 59000),
            ("Priya Desai", "priya@example.com", "HR", 55000),
            ("Karan Shah", "karan@example.com", "Engineering", 78000),
            ("Meera Iyer", "meera@example.com", "Finance", 67000),
            ("Rohan Gupta", "rohan@example.com", "Marketing", 48000),
            ("Divya Menon", "divya@example.com", "Sales", 74000),
        ],
    )
    conn.commit()
    conn.close()
    print("Database created:", DB_PATH)


def read_form():
    """Read and validate the employee form. Returns (data, error)."""
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    department = request.form.get("department", "")

    try:
        salary = int(request.form.get("salary", ""))
    except ValueError:
        salary = -1

    if not name or len(name) > 50:
        return None, "Enter a name (up to 50 characters)."
    if "@" not in email or len(email) > 80:
        return None, "Enter a valid email address."
    if department not in DEPARTMENTS:
        return None, "Select a department."
    if not 0 <= salary <= 10_000_000:
        return None, "Enter a valid salary."
    return (name, email, department, salary), None


def back_to_list():
    """Redirect to the list, keeping the current search, filter and page."""
    args = {k: request.form.get(k, "") for k in ("q", "dept", "page")}
    return redirect(url_for("index", **{k: v for k, v in args.items() if v}))


# ---------------------------------------------------------------
# Routes: employee list (search, filter, pagination)
# ---------------------------------------------------------------
@app.route("/")
def index():
    q = request.args.get("q", "").strip()
    dept = request.args.get("dept", "")
    page = request.args.get("page", 1, type=int)
    if page < 1:
        page = 1

    # Build the WHERE clause for search + filter
    where, params = [], []
    if q:
        where.append("(name LIKE ? OR email LIKE ?)")
        params += [f"%{q}%", f"%{q}%"]
    if dept in DEPARTMENTS:
        where.append("department = ?")
        params.append(dept)
    clause = ("WHERE " + " AND ".join(where)) if where else ""

    conn = get_db()
    total = conn.execute(f"SELECT COUNT(*) FROM employees {clause}", params).fetchone()[0]

    pages = max(1, -(-total // PER_PAGE))  # ceiling division
    page = min(page, pages)

    employees = conn.execute(
        f"SELECT * FROM employees {clause} ORDER BY id DESC LIMIT ? OFFSET ?",
        params + [PER_PAGE, (page - 1) * PER_PAGE],
    ).fetchall()
    conn.close()

    return render_template(
        "index.html",
        employees=employees,
        departments=DEPARTMENTS,
        q=q,
        dept=dept if dept in DEPARTMENTS else "",
        page=page,
        pages=pages,
        total=total,
    )


# ---------------------------------------------------------------
# Route: analytics dashboard
# ---------------------------------------------------------------
@app.route("/dashboard")
def dashboard():
    conn = get_db()

    # Overall numbers for the summary cards
    stats = conn.execute(
        """
        SELECT COUNT(*)                   AS total,
               COALESCE(AVG(salary), 0)   AS avg_salary,
               COALESCE(SUM(salary), 0)   AS payroll,
               COALESCE(MAX(salary), 0)   AS highest
        FROM employees
        """
    ).fetchone()

    # Headcount and average salary per department
    dept_rows = conn.execute(
        """
        SELECT department, COUNT(*) AS cnt, AVG(salary) AS avg_salary
        FROM employees
        GROUP BY department
        """
    ).fetchall()

    # Number of employees in each salary band
    band_rows = conn.execute(
        """
        SELECT CASE WHEN salary < 50000 THEN 0
                    WHEN salary < 60000 THEN 1
                    WHEN salary < 70000 THEN 2
                    WHEN salary < 80000 THEN 3
                    ELSE 4 END AS band,
               COUNT(*) AS cnt
        FROM employees
        GROUP BY band
        """
    ).fetchall()

    top_earners = conn.execute(
        "SELECT name, department, salary FROM employees ORDER BY salary DESC, id LIMIT 5"
    ).fetchall()
    conn.close()

    # Turn the rows into plain lists that Chart.js can use.
    # Departments (or bands) with no employees are filled in with 0.
    by_dept = {r["department"]: r for r in dept_rows}
    by_band = {r["band"]: r["cnt"] for r in band_rows}

    chart = {
        "dept_labels": DEPARTMENTS,
        "dept_counts": [by_dept[d]["cnt"] if d in by_dept else 0 for d in DEPARTMENTS],
        "dept_avg": [round(by_dept[d]["avg_salary"]) if d in by_dept else 0 for d in DEPARTMENTS],
        "band_labels": BAND_LABELS,
        "band_counts": [by_band.get(i, 0) for i in range(len(BAND_LABELS))],
    }

    return render_template("dashboard.html", stats=stats, top_earners=top_earners, chart=chart)


# ---------------------------------------------------------------
# Routes: create, update, delete
# ---------------------------------------------------------------
# CREATE
@app.route("/add", methods=["POST"])
def add_employee():
    data, error = read_form()
    if error:
        flash(error, "danger")
    else:
        conn = get_db()
        try:
            # The ? placeholders are parameterized queries, which prevent SQL injection
            conn.execute(
                "INSERT INTO employees (name, email, department, salary) VALUES (?, ?, ?, ?)",
                data,
            )
            conn.commit()
            flash(f"Employee {data[0]} added.", "success")
        except sqlite3.IntegrityError:
            flash("That email is already in use.", "danger")
        finally:
            conn.close()
    return back_to_list()


# UPDATE
@app.route("/update/<int:emp_id>", methods=["POST"])
def update_employee(emp_id):
    data, error = read_form()
    if error:
        flash(error, "danger")
    else:
        conn = get_db()
        try:
            cur = conn.execute(
                "UPDATE employees SET name = ?, email = ?, department = ?, salary = ? WHERE id = ?",
                data + (emp_id,),
            )
            conn.commit()
            flash("Employee updated." if cur.rowcount else "Employee not found.",
                  "success" if cur.rowcount else "danger")
        except sqlite3.IntegrityError:
            flash("That email is already in use.", "danger")
        finally:
            conn.close()
    return back_to_list()


# DELETE
@app.route("/delete/<int:emp_id>", methods=["POST"])
def delete_employee(emp_id):
    conn = get_db()
    cur = conn.execute("DELETE FROM employees WHERE id = ?", (emp_id,))
    conn.commit()
    conn.close()
    flash("Employee deleted." if cur.rowcount else "Employee not found.",
          "success" if cur.rowcount else "danger")
    return back_to_list()


if __name__ == "__main__":
    init_db()  # delete the old db and create a new one on every start
    # use_reloader=False so the database is not recreated on every code change
    app.run(debug=True, use_reloader=False)