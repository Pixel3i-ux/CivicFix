"""SQLite helpers: connection, table creation and demo data."""
import json
import sqlite3
import uuid
from datetime import datetime

from flask import current_app, g

SCHEMA = """
CREATE TABLE IF NOT EXISTS complaints (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id TEXT UNIQUE NOT NULL,
    citizen_name TEXT, citizen_contact TEXT,
    description TEXT NOT NULL,
    category TEXT NOT NULL, category_confidence REAL NOT NULL,
    priority TEXT NOT NULL, priority_reasons TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'Submitted',
    address TEXT, lat REAL, lng REAL,
    image_file TEXT, image_analysis TEXT,
    duplicate_of TEXT, department TEXT, completion_image TEXT,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS status_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id TEXT NOT NULL, status TEXT NOT NULL, note TEXT, at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS resources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL, kind TEXT NOT NULL, department TEXT NOT NULL, available INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS assignments (
    ticket_id TEXT NOT NULL, resource_id INTEGER NOT NULL, PRIMARY KEY (ticket_id, resource_id)
);
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'staff', department TEXT
);
"""


DEPARTMENTS = {"Roads": "Roads & Infrastructure", "Garbage": "Sanitation", "Lighting": "Electrical",
               "Drainage": "Drainage & Sewerage", "Water": "Water Supply", "Other": "General Services"}
STATUSES = ["Submitted", "In Progress", "Resolved"]
DEFAULT_RESOURCES = [
    ("Roads Crew A", "Crew", "Roads & Infrastructure"), ("Pothole Repair Truck", "Vehicle", "Roads & Infrastructure"),
    ("Sanitation Crew A", "Crew", "Sanitation"), ("Garbage Compactor 1", "Vehicle", "Sanitation"),
    ("Electrical Crew A", "Crew", "Electrical"), ("Lift Truck 1", "Vehicle", "Electrical"),
    ("Drainage Crew A", "Crew", "Drainage & Sewerage"), ("Jetting Machine 1", "Vehicle", "Drainage & Sewerage"),
    ("Water Crew A", "Crew", "Water Supply"), ("Water Tanker 1", "Vehicle", "Water Supply"),
    ("General Crew A", "Crew", "General Services"), ("Utility Van 1", "Vehicle", "General Services"),
]


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def make_ticket_id():
    return "CF-" + uuid.uuid4().hex[:8].upper()


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DB_PATH"])
        g.db.row_factory = sqlite3.Row
    return g.db


def close_db(_error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def add_complaint(db, **c):
    ticket = make_ticket_id()
    t = now()
    db.execute(
        """INSERT INTO complaints (ticket_id, citizen_name, citizen_contact, description,
           category, category_confidence, priority, priority_reasons, status, address, lat, lng,
           image_file, image_analysis, duplicate_of, department, created_at, updated_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (ticket, c.get("name"), c.get("contact"), c["description"], c["category"],
         c["confidence"], c["priority"], json.dumps(c.get("reasons", [])),
         c.get("status", "Submitted"), c.get("address"), c.get("lat"), c.get("lng"),
         c.get("image_file"), json.dumps(c["image_analysis"]) if c.get("image_analysis") else None,
         c.get("duplicate_of"), c.get("department") or DEPARTMENTS.get(c["category"], "General Services"), t, t))
    db.execute("INSERT INTO status_history (ticket_id, status, note, at) VALUES (?,?,?,?)",
               (ticket, c.get("status", "Submitted"), "Complaint received", t))
    db.commit()
    return ticket


def init_db(app):
    app.config["DB_PATH"].parent.mkdir(exist_ok=True)
    app.config["UPLOAD_DIR"].mkdir(exist_ok=True)
    con = sqlite3.connect(app.config["DB_PATH"])
    con.executescript(SCHEMA)
    cols = [r[1] for r in con.execute("PRAGMA table_info(complaints)")]
    if "department" not in cols:  # upgrade a Stage 1 database in place
        con.execute("ALTER TABLE complaints ADD COLUMN department TEXT")
    if "completion_image" not in cols:  # upgrade a Stage 2-4 database in place
        con.execute("ALTER TABLE complaints ADD COLUMN completion_image TEXT")
    if con.execute("SELECT COUNT(*) FROM resources").fetchone()[0] == 0:
        con.executemany("INSERT INTO resources (name, kind, department) VALUES (?,?,?)", DEFAULT_RESOURCES)
    for cat, dept in DEPARTMENTS.items():
        con.execute("UPDATE complaints SET department=? WHERE department IS NULL AND category=?", (dept, cat))
    con.commit()
    if con.execute("SELECT COUNT(*) FROM complaints").fetchone()[0] == 0:
        con.close()
        _seed(app)
    else:
        con.close()


def _seed(app):
    """A few demo complaints so the app doesn't look empty on first run."""
    from ai import classifier, priority
    demo = [
        ("Large pothole near the bus stop is causing vehicles to swerve.", "Shivaji Nagar", 18.5308, 73.8475, "In Progress"),
        ("Garbage has been piling up beside the park for three days.", "Kothrud", 18.5074, 73.8077, "Submitted"),
        ("Streetlight near the crossing is not working after sunset.", "Baner Road", 18.5590, 73.7868, "Resolved"),
        ("Drain is blocked and rainwater is flooding the lane.", "Aundh", 18.5580, 73.8075, "Submitted"),
    ]
    with app.app_context():
        db = get_db()
        for text, place, lat, lng, status in demo:
            cat, conf, _ = classifier.predict(text)
            level, reasons = priority.score(text, cat)
            add_complaint(db, description=text, category=cat, confidence=conf, priority=level,
                          reasons=reasons, address=place, lat=lat, lng=lng, status=status, name="Demo")


def ensure_admin(app):
    """Hosting without a shell: create the first admin from ADMIN_USERNAME / ADMIN_PASSWORD settings.
    Only runs when there are no users yet, so it never overwrites an existing account."""
    import os
    from werkzeug.security import generate_password_hash
    username, password = os.getenv("ADMIN_USERNAME", "").strip(), os.getenv("ADMIN_PASSWORD", "")
    if not username or len(password) < 8:
        return
    con = sqlite3.connect(app.config["DB_PATH"])
    if con.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        con.execute("INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'admin')",
                    (username, generate_password_hash(password)))
        con.commit()
    con.close()
