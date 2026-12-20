import os
import sqlite3

from flask import Flask, flash, redirect, render_template, request, url_for

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(BASE_DIR, "db.sqlite")

app = Flask(__name__)
app.secret_key = "change-me-in-production"  # needed for flash messages

GENDERS = ["Male", "Female", "Other"]


# ---------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------
def get_db():
    """Open a connection to the SQLite database."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # access columns by name
    conn.execute("PRAGMA foreign_keys = ON")  # enforce relationships
    return conn


def init_db():
    """Delete db.sqlite if it exists, then create a fresh one with sample doctors."""
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)

    conn = get_db()
    conn.executescript(
        """
        CREATE TABLE doctors (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            name           TEXT NOT NULL,
            specialization TEXT NOT NULL
        );

        CREATE TABLE patients (
            id     INTEGER PRIMARY KEY AUTOINCREMENT,
            name   TEXT NOT NULL,
            age    INTEGER NOT NULL,
            gender TEXT NOT NULL,
            phone  TEXT NOT NULL
        );

        CREATE TABLE appointments (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id  INTEGER NOT NULL REFERENCES patients(id),
            doctor_id   INTEGER NOT NULL REFERENCES doctors(id),
            appt_time   TEXT NOT NULL,
            reason      TEXT NOT NULL
        );
        """
    )
    conn.executemany(
        "INSERT INTO doctors (name, specialization) VALUES (?, ?)",
        [
            ("Dr. Anita Rao", "Cardiology"),
            ("Dr. Rahul Mehta", "Orthopedics"),
            ("Dr. Sara Khan", "Pediatrics"),
        ],
    )
    conn.commit()
    conn.close()
    print("Database created:", DB_PATH)


def go(tab):
    """Redirect back to the home page and keep the chosen tab open."""
    return redirect(url_for("index", tab=tab))


# ---------------------------------------------------------------
# Routes
# ---------------------------------------------------------------
@app.route("/")
def index():
    tab = request.args.get("tab", "patients")
    if tab not in ("patients", "doctors", "appointments"):
        tab = "patients"

    conn = get_db()
    patients = conn.execute("SELECT * FROM patients ORDER BY id DESC").fetchall()
    doctors = conn.execute("SELECT * FROM doctors ORDER BY id DESC").fetchall()
    appointments = conn.execute(
        """
        SELECT a.id, a.appt_time, a.reason,
               p.name AS patient, d.name AS doctor, d.specialization
        FROM appointments a
        JOIN patients p ON p.id = a.patient_id
        JOIN doctors  d ON d.id = a.doctor_id
        ORDER BY a.appt_time
        """
    ).fetchall()
    conn.close()

    return render_template(
        "index.html",
        tab=tab,
        patients=patients,
        doctors=doctors,
        appointments=appointments,
        genders=GENDERS,
    )


@app.route("/add_patient", methods=["POST"])
def add_patient():
    name = request.form.get("name", "").strip()
    gender = request.form.get("gender", "")
    phone = request.form.get("phone", "").strip()

    try:
        age = int(request.form.get("age", ""))
    except ValueError:
        age = -1

    if not name or len(name) > 50:
        flash("Enter a patient name (up to 50 characters).", "danger")
    elif not 0 <= age <= 120:
        flash("Enter a valid age (0 to 120).", "danger")
    elif gender not in GENDERS:
        flash("Select a gender.", "danger")
    elif not phone or len(phone) > 20:
        flash("Enter a phone number (up to 20 characters).", "danger")
    else:
        conn = get_db()
        # The ? placeholders are parameterized queries, which prevent SQL injection
        conn.execute(
            "INSERT INTO patients (name, age, gender, phone) VALUES (?, ?, ?, ?)",
            (name, age, gender, phone),
        )
        conn.commit()
        conn.close()
        flash(f"Patient {name} registered.", "success")

    return go("patients")


@app.route("/add_doctor", methods=["POST"])
def add_doctor():
    name = request.form.get("name", "").strip()
    specialization = request.form.get("specialization", "").strip()

    if not name or len(name) > 50 or not specialization or len(specialization) > 50:
        flash("Enter the doctor's name and specialization (up to 50 characters each).", "danger")
    else:
        conn = get_db()
        conn.execute(
            "INSERT INTO doctors (name, specialization) VALUES (?, ?)",
            (name, specialization),
        )
        conn.commit()
        conn.close()
        flash(f"Doctor {name} added.", "success")

    return go("doctors")


@app.route("/add_appointment", methods=["POST"])
def add_appointment():
    patient_id = request.form.get("patient_id", type=int)
    doctor_id = request.form.get("doctor_id", type=int)
    appt_time = request.form.get("appt_time", "").strip()
    reason = request.form.get("reason", "").strip()

    if not patient_id or not doctor_id:
        flash("Select a patient and a doctor.", "danger")
    elif not appt_time:
        flash("Select a date and time.", "danger")
    elif not reason or len(reason) > 100:
        flash("Enter a reason (up to 100 characters).", "danger")
    else:
        conn = get_db()
        try:
            conn.execute(
                "INSERT INTO appointments (patient_id, doctor_id, appt_time, reason) VALUES (?, ?, ?, ?)",
                (patient_id, doctor_id, appt_time, reason),
            )
            conn.commit()
            flash("Appointment booked.", "success")
        except sqlite3.IntegrityError:
            flash("That patient or doctor does not exist.", "danger")
        finally:
            conn.close()

    return go("appointments")


if __name__ == "__main__":
    init_db()  # delete the old db and create a new one on every start
    # use_reloader=False so the database is not recreated on every code change
    app.run(debug=True, use_reloader=False)