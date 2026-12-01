"""Reset the admin/bursar password.

Run from the project folder (with the venv active):   python reset_password.py
Then restart the API (this also clears any "too many attempts" lock).
"""
import getpass
import sys

from app.database import SessionLocal
from app.models import RoleEnum, User
from app.routers.auth import get_password_hash


def reset(username: str, new_password: str) -> bool:
    db = SessionLocal()
    try:
        user = (
            db.query(User)
            .filter(User.identifier == username.strip().lower(), User.role.in_([RoleEnum.ADMIN, RoleEnum.BURSAR]))
            .first()
        )
        if not user:
            return False
        user.password_hash = get_password_hash(new_password)
        db.commit()
        return True
    finally:
        db.close()


if __name__ == "__main__":
    db = SessionLocal()
    names = [u.identifier for u in db.query(User).filter(User.role.in_([RoleEnum.ADMIN, RoleEnum.BURSAR]))]
    db.close()
    print("Admin accounts:", ", ".join(names) or "(none)")
    username = input("Which account? [admin]: ").strip() or "admin"
    password = getpass.getpass("New password (at least 8 characters, typed hidden): ").strip()
    if len(password) < 8:
        sys.exit("Password must be at least 8 characters. Nothing was changed.")
    if password != getpass.getpass("Type it again: ").strip():
        sys.exit("The two passwords did not match. Nothing was changed.")
    print("Password updated. Restart the API, then sign in." if reset(username, password)
          else f"No admin account called '{username}'. Nothing was changed.")
