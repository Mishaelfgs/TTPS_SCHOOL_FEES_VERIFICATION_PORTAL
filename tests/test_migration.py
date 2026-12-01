"""Build a database the way the OLD code did, then migrate it."""
import sqlite3

from sqlalchemy import create_engine, inspect, text

from app.migrations import run_migrations

OLD_SCHEMA = """
CREATE TABLE academic_terms (id INTEGER PRIMARY KEY, session_year VARCHAR(20) NOT NULL, term_name VARCHAR(20) NOT NULL, is_active BOOLEAN, created_at DATETIME, UNIQUE(session_year, term_name));
CREATE TABLE classes (id INTEGER PRIMARY KEY, name VARCHAR(50) NOT NULL UNIQUE, term_fee NUMERIC(12,2) NOT NULL, created_at DATETIME);
CREATE TABLE students (id INTEGER PRIMARY KEY, admission_number VARCHAR(50) NOT NULL UNIQUE, full_name VARCHAR(100) NOT NULL, class_id INTEGER NOT NULL REFERENCES classes(id), parent_phone VARCHAR(20) NOT NULL, parent_email VARCHAR(100), created_at DATETIME);
CREATE TABLE users (id INTEGER PRIMARY KEY, identifier VARCHAR(100) NOT NULL UNIQUE, password_hash VARCHAR(255) NOT NULL, role VARCHAR(7) NOT NULL, student_id INTEGER REFERENCES students(id), created_at DATETIME);
CREATE TABLE payments (id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES students(id), term_id INTEGER NOT NULL REFERENCES academic_terms(id), amount_paid NUMERIC(12,2) NOT NULL, proof_file_url VARCHAR(500) NOT NULL, proof_type VARCHAR(14), status VARCHAR(8), bank_reference VARCHAR(100) UNIQUE, receipt_number VARCHAR(50) UNIQUE, receipt_pdf_url VARCHAR(500), admin_notes VARCHAR(255), created_at DATETIME, verified_at DATETIME);
INSERT INTO academic_terms VALUES (1,'2026/2027','First Term',1,'2026-09-01');
INSERT INTO classes VALUES (1,'Primary 1',75000,'2026-09-01');
INSERT INTO students VALUES (1,'123456','Old Student',1,'08012345678',NULL,'2026-09-01');
INSERT INTO users VALUES (1,'Old Student','abc$def','PARENT',NULL,'2026-09-01');
INSERT INTO payments VALUES (1,1,1,30000,'uploads/receipts/x.png','BANK_RECEIPT','VERIFIED',NULL,'R-1',NULL,NULL,'2026-10-01','2026-10-02');
"""


def test_migrates_legacy_database(tmp_path):
    db_file = tmp_path / "legacy.db"
    con = sqlite3.connect(db_file)
    con.executescript(OLD_SCHEMA)
    con.commit()
    con.close()

    engine = create_engine(f"sqlite:///{db_file}")
    log = run_migrations(engine)

    insp = inspect(engine)
    pay_cols = {c["name"] for c in insp.get_columns("payments")}
    assert {"purpose", "purpose_note", "verification_method", "reviewed_by_id", "reviewed_at", "file_hash"} <= pay_cols
    assert {"fee_schedule", "bank_alerts", "notifications"} <= set(insp.get_table_names())
    assert "term_fee" not in {c["name"] for c in insp.get_columns("classes")}
    assert any(i["name"] == "ix_payments_purpose" for i in insp.get_indexes("payments"))

    with engine.connect() as c:
        assert c.execute(text("SELECT purpose FROM payments WHERE id=1")).scalar() == "SCHOOL_FEES"   # old rows default to fees
        fee = c.execute(text("SELECT amount, purpose FROM fee_schedule")).one()
        assert float(fee[0]) == 75000 and fee[1] == "SCHOOL_FEES"                                       # fee carried over
        assert c.execute(text("SELECT student_id FROM users WHERE id=1")).scalar() == 1                 # orphan account linked
    assert list(tmp_path.glob("legacy.db.bak-*")), "a backup should be written before changing the file"
    assert any("Backed up" in l for l in log)


def test_migration_is_idempotent(tmp_path):
    db_file = tmp_path / "legacy.db"
    con = sqlite3.connect(db_file)
    con.executescript(OLD_SCHEMA)
    con.commit()
    con.close()
    engine = create_engine(f"sqlite:///{db_file}")
    run_migrations(engine)
    assert run_migrations(engine) == []       # second run changes nothing and makes no backup
    assert len(list(tmp_path.glob("legacy.db.bak-*"))) == 1


def test_fresh_database_needs_no_backup(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'new.db'}")
    run_migrations(engine)
    assert not list(tmp_path.glob("*.bak-*"))
