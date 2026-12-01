"""Wipe the school data and create a brand-new admin login.

    python reset_database.py                 clears students, parents, payments and the old admin
    python reset_database.py --wipe-setup    ALSO clears terms, classes and fees

Before deleting anything it saves a copy of the database file and moves the old
receipt images into a backup folder. You must type RESET to continue.
"""
import argparse
import getpass
import shutil
import sys
from datetime import datetime

from app.config import settings
from app.database import SessionLocal, engine
from app.migrations import _sqlite_path, run_migrations
from app.models import (
    AcademicTerm, BankAlert, FeeSchedule, Notification, Payment, RoleEnum, SchoolClass, Student, User,
)
from app.routers.auth import get_password_hash


def wipe_data(db, wipe_setup: bool = False) -> dict:
    """Delete rows in dependency order. Returns how many rows were removed per table."""
    models = [Notification, BankAlert, Payment, User, Student]
    if wipe_setup:
        models += [FeeSchedule, SchoolClass, AcademicTerm]
    removed = {}
    for model in models:
        removed[model.__tablename__] = db.query(model).delete()
    db.commit()
    return removed


def create_admin(db, username: str, password: str) -> User:
    user = User(identifier=username.strip().lower(), password_hash=get_password_hash(password),
                role=RoleEnum.ADMIN, student_id=None)
    db.add(user)
    db.commit()
    return user


def backup(stamp: str) -> list:
    notes = []
    src = _sqlite_path(engine)
    if src:
        dst = src.with_name(f"{src.name}.bak-before-reset-{stamp}")
        shutil.copy2(src, dst)
        notes.append(f"Database copy saved as {dst.name}")
    receipts = settings.receipts_dir
    if receipts.exists() and any(receipts.iterdir()):
        dst = settings.uploads_root / f"receipts_backup_{stamp}"
        shutil.move(str(receipts), str(dst))
        receipts.mkdir(parents=True, exist_ok=True)
        notes.append(f"Old receipt images moved to uploads/{dst.name}")
    return notes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wipe-setup", action="store_true", help="also delete terms, classes and fees")
    args = ap.parse_args()

    run_migrations(engine, backup=False)
    db = SessionLocal()
    counts = {m.__tablename__: db.query(m).count() for m in (Student, User, Payment)}
    print("\nThis will DELETE:")
    print(f"  - {counts['students']} students, {counts['users']} user logins (including the old admin), {counts['payments']} payments")
    if args.wipe_setup:
        print("  - all terms, classes and fees")
    else:
        print("  (terms, classes and fees are kept; use --wipe-setup to remove them too)")
    if input("\nType RESET to continue: ").strip() != "RESET":
        sys.exit("Cancelled. Nothing was changed.")

    username = (input("New admin username [admin]: ").strip() or "admin").lower()
    password = getpass.getpass("New admin password (at least 8 characters, hidden): ").strip()
    if len(password) < 8:
        sys.exit("Password must be at least 8 characters. Nothing was changed.")
    if password != getpass.getpass("Type it again: ").strip():
        sys.exit("The passwords did not match. Nothing was changed.")

    for line in backup(datetime.now().strftime("%Y%m%d-%H%M%S")):
        print(" ", line)
    removed = wipe_data(db, args.wipe_setup)
    create_admin(db, username, password)
    db.close()
    print("Deleted:", ", ".join(f"{n} {t}" for t, n in removed.items()))
    print(f"\nDone. New admin login: '{username}' (the password you just typed).")
    print("Next: restart the API, then add students with  python import_students.py students.csv")


if __name__ == "__main__":
    main()
