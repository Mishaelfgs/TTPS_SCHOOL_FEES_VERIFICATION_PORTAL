import csv
import io

from conftest import make_png, upload
from app.database import SessionLocal
from app.models import AcademicTerm, Payment, Student, User, FeeSchedule, SchoolClass
from import_students import import_students
from reset_database import create_admin, wipe_data


def test_wipe_and_new_admin(client, parent_headers):
    assert upload(client, parent_headers, amount="1000").status_code == 201
    db = SessionLocal()
    try:
        removed = wipe_data(db)                                   # keeps the school setup (classes/fees)
        assert db.query(Payment).count() == db.query(Student).count() == 0
        assert db.query(User).count() == 0                        # old admin and parents are gone
        assert db.query(FeeSchedule).count() == 1 and removed["payments"] == 1
        create_admin(db, "Bursar2", "Brand-new-pass-1")
    finally:
        db.close()
    assert client.post("/admin/login", json={"username": "admin", "password": "Admin-pass-123"}).status_code == 401
    assert client.post("/admin/login", json={"username": "bursar2", "password": "Brand-new-pass-1"}).status_code == 200
    # restore the admin the other tests expect
    db = SessionLocal(); create_admin(db, "admin", "Admin-pass-123"); db.close()


def test_wipe_setup_clears_fees_and_classes(client, school):
    db = SessionLocal()
    try:
        wipe_data(db, wipe_setup=True)
        assert db.query(FeeSchedule).count() == db.query(SchoolClass).count() == db.query(AcademicTerm).count() == 0
        create_admin(db, "admin", "Admin-pass-123")
        # the API re-creates a default term on startup; do the same here so later tests have one
        db.add(AcademicTerm(term_name="First Term", session_year="2026/2027", is_active=True))
        db.commit()
    finally:
        db.close()


CSV = ("admission_number,full_name,class_name,parent_phone,parent_email\n"
       "N/1,Tola Ade,Primary 3,+2348011112222,\n"
       "N/1,Duplicate,Primary 3,08011112222,\n"
       "N/2,,Primary 3,08033334444,\n")


def test_import_with_logins_lets_parents_sign_in(client, admin_headers):
    db = SessionLocal()
    added, skipped, errors, logins = import_students(db, csv.DictReader(io.StringIO(CSV)), create_accounts=True)
    db.close()
    assert (added, skipped, len(errors), len(logins)) == (1, 1, 1, 1)
    adm, _name, pw = logins[0]
    assert client.post("/parent/login", json={"admission_number": adm, "password": pw}).status_code == 200


def test_import_without_accounts_lets_parents_register(client):
    db = SessionLocal()
    added, *_ = import_students(db, csv.DictReader(io.StringIO(CSV)), create_accounts=False)
    db.close()
    assert added == 1
    assert client.post("/parent/register", json={"admission_number": "N/1", "parent_phone": "08011112222", "password": "long-enough-1"}).status_code == 201
