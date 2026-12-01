"""Add students from a CSV, and optionally create their parents' logins.

    python import_students.py students.csv                    parents then sign up themselves
    python import_students.py students.csv --create-accounts  also creates logins, saved to parent_logins.csv

CSV columns: admission_number, full_name, class_name, parent_phone, parent_email (optional)
See students_template.csv. Existing admission numbers are skipped.
"""
import argparse
import csv
import secrets
import sys

from sqlalchemy import func

from app.database import SessionLocal, engine
from app.migrations import run_migrations
from app.models import RoleEnum, SchoolClass, Student, User
from app.routers.auth import get_password_hash
from app.utils import normalize_phone

REQUIRED = ("admission_number", "full_name", "class_name", "parent_phone")


def import_students(db, rows, create_accounts: bool = False):
    """Returns (added, skipped, errors, logins) where logins = [(admission_number, full_name, password)]."""
    added = skipped = 0
    errors, logins = [], []
    existing = {a.lower() for (a,) in db.query(Student.admission_number).all()}
    for line_no, raw in enumerate(rows, start=2):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw.items()}
        missing = [c for c in REQUIRED if not row.get(c)]
        if missing:
            errors.append(f"Line {line_no}: missing {', '.join(missing)}")
            continue
        if row["admission_number"].lower() in existing:
            skipped += 1
            continue
        s_class = db.query(SchoolClass).filter(func.lower(SchoolClass.name) == row["class_name"].lower()).first()
        if not s_class:
            s_class = SchoolClass(name=row["class_name"])
            db.add(s_class)
            db.flush()
        student = Student(admission_number=row["admission_number"], full_name=row["full_name"], class_id=s_class.id,
                          parent_phone=normalize_phone(row["parent_phone"]), parent_email=row.get("parent_email") or None)
        db.add(student)
        db.flush()
        existing.add(row["admission_number"].lower())
        added += 1
        if create_accounts:
            password = secrets.token_urlsafe(6)  # 8 random characters
            db.add(User(identifier=student.admission_number, password_hash=get_password_hash(password),
                        role=RoleEnum.PARENT, student_id=student.id))
            logins.append((student.admission_number, student.full_name, password))
    db.commit()
    return added, skipped, errors, logins


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv_file")
    ap.add_argument("--create-accounts", action="store_true")
    args = ap.parse_args()

    run_migrations(engine, backup=False)
    try:
        fh = open(args.csv_file, newline="", encoding="utf-8-sig")
    except OSError as exc:
        sys.exit(f"Could not open {args.csv_file}: {exc}")
    with fh:
        reader = csv.DictReader(fh)
        have = {(h or "").strip().lower() for h in (reader.fieldnames or [])}
        if not set(REQUIRED) <= have:
            sys.exit(f"The CSV needs these columns: {', '.join(REQUIRED)}")
        db = SessionLocal()
        added, skipped, errors, logins = import_students(db, reader, args.create_accounts)
        db.close()

    print(f"Added {added} students, skipped {skipped} that already exist.")
    for e in errors:
        print("  !", e)
    if logins:
        with open("parent_logins.csv", "w", newline="", encoding="utf-8") as out:
            w = csv.writer(out)
            w.writerow(["admission_number", "full_name", "temporary_password"])
            w.writerows(logins)
        print(f"Created {len(logins)} parent logins -> parent_logins.csv (hand these out, then delete the file).")
    elif added:
        print("Parents can now press 'Create account' and register with the admission number and the phone number you entered.")


if __name__ == "__main__":
    main()
