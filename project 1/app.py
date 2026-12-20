import os
import sqlite3

from flask import Flask, flash, redirect, render_template, request, url_for

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(BASE_DIR, "db.sqlite")

app = Flask(__name__)
app.secret_key = "change-me-in-production"  # needed for flash messages


# ---------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------
def get_db():
    """Open a new connection to the SQLite database."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # access columns by name
    return conn


def init_db():
    """Delete db.sqlite if it exists, then create a fresh one."""
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)

    conn = get_db()
    conn.execute(
        """
        CREATE TABLE students (
            id   INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL
        )
        """
    )
    conn.commit()
    conn.close()
    print("Database created:", DB_PATH)


def valid_name(name):
    """Return an error message, or None if the name is fine."""
    if not name:
        return "Please enter a name."
    if len(name) > 50:
        return "Name must be 50 characters or fewer."
    return None


# ---------------------------------------------------------------
# Routes
# ---------------------------------------------------------------
@app.route("/")
def index():
    conn = get_db()
    students = conn.execute("SELECT id, name FROM students ORDER BY id DESC").fetchall()
    conn.close()
    return render_template("index.html", students=students)


# CREATE
@app.route("/add", methods=["POST"])
def add_student():
    name = request.form.get("name", "").strip()
    error = valid_name(name)

    if error:
        flash(error, "danger")
    else:
        conn = get_db()
        # The ? placeholder is a parameterized query, which prevents SQL injection
        conn.execute("INSERT INTO students (name) VALUES (?)", (name,))
        conn.commit()
        conn.close()
        flash(f"Saved {name}.", "success")

    return redirect(url_for("index"))


# UPDATE
@app.route("/update/<int:student_id>", methods=["POST"])
def update_student(student_id):
    name = request.form.get("name", "").strip()
    error = valid_name(name)

    if error:
        flash(error, "danger")
    else:
        conn = get_db()
        cur = conn.execute("UPDATE students SET name = ? WHERE id = ?", (name, student_id))
        conn.commit()
        conn.close()
        if cur.rowcount:
            flash("Name updated.", "success")
        else:
            flash("Student not found.", "danger")

    return redirect(url_for("index"))


# DELETE
@app.route("/delete/<int:student_id>", methods=["POST"])
def delete_student(student_id):
    conn = get_db()
    cur = conn.execute("DELETE FROM students WHERE id = ?", (student_id,))
    conn.commit()
    conn.close()

    if cur.rowcount:
        flash("Student deleted.", "success")
    else:
        flash("Student not found.", "danger")

    return redirect(url_for("index"))


if __name__ == "__main__":
    init_db()  # runs once per start: delete old db, create a new one
    # use_reloader=False so the database is not recreated on every code change
    app.run(debug=True, use_reloader=False)