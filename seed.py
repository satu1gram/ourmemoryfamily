"""Create demo accounts. Run once: `python seed.py`."""
from werkzeug.security import generate_password_hash

from app import app
import db


DEMO = [
    ("lead@example.com",   "Team Lead",   "demo", "lead"),
    ("member@example.com", "Team Member", "demo", "member"),
]


def main() -> None:
    with app.app_context():
        conn = db.get_db()
        for email, name, password, role in DEMO:
            existing = conn.execute(
                "SELECT id FROM users WHERE email = ?", (email,)
            ).fetchone()
            if existing:
                print(f"  exists: {email}")
                continue
            conn.execute(
                "INSERT INTO users (email, display_name, password_hash, role) "
                "VALUES (?, ?, ?, ?)",
                (email, name, generate_password_hash(password), role),
            )
            print(f"  created: {email} (role={role}, password={password})")
        conn.commit()


if __name__ == "__main__":
    main()
