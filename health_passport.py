"""
Health Passport module -- v2, per-user.

Every table now has a user_id foreign key, so each logged-in user has their
own private passport, surgery history, vaccination record, and uploaded
reports.

QR CODE DESIGN CHANGE FROM v1:
v1 encoded the passport data as raw text directly in the QR code. That only
works if the scanning device has software that can parse that specific text
format. v2 instead gives each user a random, unguessable share_token and
encodes a URL (e.g. http://yourhost/emergency/<token>) in the QR code. Any
phone camera can scan it and it opens directly in a browser -- no app
needed on the doctor's side. That page is intentionally read-only and shows
only emergency-relevant fields, not the full account or uploaded documents.
"""

import sqlite3
from database import DB_FILE, cursor
import io
import os
import secrets
from datetime import datetime

import qrcode


def init_passport_table():
    with cursor() as execute:
        execute("""
            CREATE TABLE IF NOT EXISTS health_passport (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL UNIQUE,
                full_name TEXT,
                blood_group TEXT,
                date_of_birth TEXT,
                allergies TEXT,
                chronic_conditions TEXT,
                current_medicines TEXT,
                emergency_contact_name TEXT,
                emergency_contact_phone TEXT,
                share_token TEXT,
                updated_at TEXT
            )
        """)

        # Backward-compatible schema upgrade for older databases.
        for column_name in ["user_id", "share_token", "updated_at"]:
            try:
                execute(f"SELECT {column_name} FROM health_passport LIMIT 1")
            except sqlite3.OperationalError:
                if column_name == "user_id":
                    execute("ALTER TABLE health_passport ADD COLUMN user_id INTEGER")
                else:
                    execute(f"ALTER TABLE health_passport ADD COLUMN {column_name} TEXT")

        execute("""
            CREATE TABLE IF NOT EXISTS surgeries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                year TEXT,
                description TEXT,
                created_at TEXT
            )
        """)

        execute("""
            CREATE TABLE IF NOT EXISTS vaccinations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                vaccine_name TEXT,
                month TEXT,
                year TEXT,
                created_at TEXT
            )
        """)

        execute("""
            CREATE TABLE IF NOT EXISTS medical_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                filename TEXT,
                stored_path TEXT,
                content BLOB,
                category TEXT,
                month TEXT,
                year TEXT,
                uploaded_at TEXT
            )
        """)

        execute("CREATE UNIQUE INDEX IF NOT EXISTS passport_user_idx ON health_passport (user_id)")
        columns = {row[1] for row in execute("PRAGMA table_info(medical_reports)")}
        if "content" not in columns:
            execute("ALTER TABLE medical_reports ADD COLUMN content BLOB")


# ---------------------------------------------------------------------------
# Core passport (personal details)
# ---------------------------------------------------------------------------

def save_passport(user_id: int, data: dict):
    now = datetime.now().isoformat(timespec="seconds")
    with cursor() as execute:
        execute("""
            INSERT INTO health_passport
            (user_id, full_name, blood_group, date_of_birth, allergies, chronic_conditions,
             current_medicines, emergency_contact_name, emergency_contact_phone, share_token, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (user_id) DO UPDATE SET
                full_name = excluded.full_name,
                blood_group = excluded.blood_group,
                date_of_birth = excluded.date_of_birth,
                allergies = excluded.allergies,
                chronic_conditions = excluded.chronic_conditions,
                current_medicines = excluded.current_medicines,
                emergency_contact_name = excluded.emergency_contact_name,
                emergency_contact_phone = excluded.emergency_contact_phone,
                share_token = COALESCE(health_passport.share_token, excluded.share_token),
                updated_at = excluded.updated_at
        """, (
            user_id, data["full_name"], data["blood_group"], data["date_of_birth"],
            data["allergies"], data["chronic_conditions"], data["current_medicines"],
            data["emergency_contact_name"], data["emergency_contact_phone"],
            secrets.token_urlsafe(16), now,
        ))


def get_passport(user_id: int) -> dict | None:
    with cursor(named=True) as execute:
        row = execute("SELECT * FROM health_passport WHERE user_id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


def get_passport_by_token(share_token: str) -> dict | None:
    """Used by the public /emergency/<token> view -- no auth required."""
    with cursor(named=True) as execute:
        row = execute("SELECT * FROM health_passport WHERE share_token = ?", (share_token,)).fetchone()
    return dict(row) if row else None


# ---------------------------------------------------------------------------
# Surgeries
# ---------------------------------------------------------------------------

def add_surgery(user_id: int, year: str, description: str):
    with cursor() as execute:
        execute(
            "INSERT INTO surgeries (user_id, year, description, created_at) VALUES (?, ?, ?, ?)",
            (user_id, year, description, datetime.now().isoformat(timespec="seconds")),
        )


def get_surgeries(user_id: int) -> list[dict]:
    with cursor(named=True) as execute:
        rows = [dict(row) for row in execute("SELECT * FROM surgeries WHERE user_id = ? ORDER BY year DESC", (user_id,)).fetchall()]
    return rows


def delete_surgery(user_id: int, surgery_id: int):
    with cursor() as execute:
        execute("DELETE FROM surgeries WHERE id = ? AND user_id = ?", (surgery_id, user_id))


# ---------------------------------------------------------------------------
# Vaccinations
# ---------------------------------------------------------------------------

def add_vaccination(user_id: int, vaccine_name: str, month: str, year: str):
    with cursor() as execute:
        execute(
            "INSERT INTO vaccinations (user_id, vaccine_name, month, year, created_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, vaccine_name, month, year, datetime.now().isoformat(timespec="seconds")),
        )


def get_vaccinations(user_id: int) -> list[dict]:
    with cursor(named=True) as execute:
        rows = [dict(row) for row in execute("SELECT * FROM vaccinations WHERE user_id = ? ORDER BY year DESC", (user_id,)).fetchall()]
    return rows


def delete_vaccination(user_id: int, vaccination_id: int):
    with cursor() as execute:
        execute("DELETE FROM vaccinations WHERE id = ? AND user_id = ?", (vaccination_id, user_id))


# ---------------------------------------------------------------------------
# Medical report uploads
# ---------------------------------------------------------------------------

def save_report_file(user_id: int, file_storage, category: str, month: str, year: str) -> dict:
    """Store report contents and metadata in the same transaction."""
    with cursor() as execute:
        report_id = execute("""
            INSERT INTO medical_reports (user_id, filename, content, category, month, year, uploaded_at)
            VALUES (?, ?, ?, ?, ?, ?, ?) RETURNING id
        """, (
            user_id, file_storage.filename, file_storage.read(), category, month, year,
            datetime.now().isoformat(timespec="seconds"),
        )).fetchone()[0]
    return {"id": report_id, "filename": file_storage.filename, "category": category,
            "month": month, "year": year}


def get_reports(user_id: int) -> list[dict]:
    with cursor(named=True) as execute:
        rows = [dict(row) for row in execute(
            "SELECT id, user_id, filename, category, month, year, uploaded_at FROM medical_reports WHERE user_id = ? ORDER BY year DESC, month DESC",
            (user_id,),
        ).fetchall()]
    return rows


def get_report_by_id(user_id: int, report_id: int) -> dict | None:
    with cursor(named=True) as execute:
        row = execute("SELECT * FROM medical_reports WHERE id = ? AND user_id = ?", (report_id, user_id)).fetchone()
    return dict(row) if row else None


def delete_report(user_id: int, report_id: int):
    # Legacy local reports may still have a file on disk.
    report = get_report_by_id(user_id, report_id)
    if report and report["stored_path"] and os.path.exists(report["stored_path"]):
        os.remove(report["stored_path"])

    with cursor() as execute:
        execute("DELETE FROM medical_reports WHERE id = ? AND user_id = ?", (report_id, user_id))


# ---------------------------------------------------------------------------
# QR code -- now encodes a URL to the public emergency view, not raw text
# ---------------------------------------------------------------------------

def generate_qr_code(share_token: str, base_url: str) -> bytes:
    """
    base_url: e.g. "http://localhost:5000" -- passed in from app.py using
    request.host_url so it works correctly whether running locally or deployed.
    """
    emergency_url = f"{base_url.rstrip('/')}/emergency/{share_token}"

    qr = qrcode.QRCode(version=None, box_size=8, border=3)
    qr.add_data(emergency_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0F6FFF", back_color="white")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


if __name__ == "__main__":
    # Quick manual test -- run: python health_passport.py
    import os as _os
    if _os.path.exists(DB_FILE):
        _os.remove(DB_FILE)

    init_passport_table()

    save_passport(1, {
        "full_name": "Jane Doe", "blood_group": "O+", "date_of_birth": "01-01-1995",
        "allergies": "Penicillin", "chronic_conditions": "Asthma",
        "current_medicines": "Ventolin inhaler", "emergency_contact_name": "John Doe",
        "emergency_contact_phone": "+91-9999999999",
    })
    passport = get_passport(1)
    print(f"Saved passport for: {passport['full_name']}, share_token={passport['share_token']}")

    add_surgery(1, "2019", "Appendectomy")
    add_vaccination(1, "COVID-19 Booster", "March", "2024")
    print(f"Surgeries: {get_surgeries(1)}")
    print(f"Vaccinations: {get_vaccinations(1)}")

    by_token = get_passport_by_token(passport["share_token"])
    print(f"Fetched via public token: {by_token['full_name']}")

    qr_bytes = generate_qr_code(passport["share_token"], "http://localhost:5000")
    print(f"QR code generated: {len(qr_bytes)} bytes")
