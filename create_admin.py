"""Create a staff account.   Usage:  python create_admin.py
The password is typed hidden and stored only as a hash (never in plain text)."""
from getpass import getpass

from werkzeug.security import generate_password_hash

import db
from app import app

with app.app_context():
    username = input("Username: ").strip()
    role = input("Role (admin / staff) [admin]: ").strip() or "admin"
    department = None
    if role == "staff":
        options = sorted(set(db.DEPARTMENTS.values()))
        for i, name in enumerate(options, 1):
            print(f"  {i}. {name}")
        department = options[int(input("Department number: ")) - 1]
    password = getpass("Password (min 8 characters): ")
    if len(password) < 8 or not username:
        raise SystemExit("Username required and password must be at least 8 characters.")
    conn = db.get_db()
    conn.execute("INSERT OR REPLACE INTO users (username, password_hash, role, department) VALUES (?,?,?,?)",
                 (username, generate_password_hash(password), role, department))
    conn.commit()
    print(f"Created {role} account '{username}'.")
