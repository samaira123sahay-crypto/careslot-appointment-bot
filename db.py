"""Tiny SQLite store for bookings (a file called appointments.db next to the code)."""
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "appointments.db"


class SlotTaken(Exception):
    pass


def _conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init():
    with _conn() as c:
        c.execute(
            """CREATE TABLE IF NOT EXISTS appointments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                doctor_id TEXT NOT NULL,
                patient_name TEXT NOT NULL,
                patient_age INTEGER,
                symptoms TEXT,
                slot_date TEXT NOT NULL,   -- YYYY-MM-DD
                slot_time TEXT NOT NULL,   -- HH:MM
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (doctor_id, slot_date, slot_time)
            )"""
        )


def add_appointment(doctor_id, name, age, symptoms, slot_date, slot_time):
    init()
    try:
        with _conn() as c:
            cur = c.execute(
                "INSERT INTO appointments (doctor_id, patient_name, patient_age, symptoms, slot_date, slot_time) "
                "VALUES (?,?,?,?,?,?)",
                (doctor_id, name, age, symptoms, slot_date, slot_time),
            )
            return cur.lastrowid
    except sqlite3.IntegrityError:
        raise SlotTaken()


def booked_slots(doctor_id):
    """Set of (date, time) strings already taken for this doctor."""
    init()
    with _conn() as c:
        rows = c.execute(
            "SELECT slot_date, slot_time FROM appointments WHERE doctor_id=?", (doctor_id,)
        ).fetchall()
    return {(r["slot_date"], r["slot_time"]) for r in rows}


def appointments_for(doctor_id):
    init()
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM appointments WHERE doctor_id=? ORDER BY slot_date, slot_time", (doctor_id,)
        ).fetchall()
    return [dict(r) for r in rows]


def clear_all():
    init()
    with _conn() as c:
        c.execute("DELETE FROM appointments")
