"""Idempotent, dependency-free schema migration.

Runs on every startup (and via `python migrate.py`). It:
  * creates any missing tables,
  * adds any missing columns to existing tables (SQLite and Postgres safe),
  * creates any missing indexes,
  * moves the old per-class `term_fee` into the new `fee_schedule` table,
  * links old parent accounts that have no student_id to their student by name.

For SQLite it copies the database file to a timestamped .bak before changing anything.
"""
import shutil
from datetime import datetime
from pathlib import Path
from typing import List

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from app.models import (
    AcademicTerm,
    Base,
    FeeSchedule,
    PaymentPurposeEnum,
    RoleEnum,
    SchoolClass,
    Student,
    User,
)


def _quote(engine: Engine, name: str) -> str:
    return engine.dialect.identifier_preparer.quote(name)


def _add_column_sql(engine: Engine, table, column) -> str:
    col_type = column.type.compile(dialect=engine.dialect)
    sql = f"ALTER TABLE {_quote(engine, table.name)} ADD COLUMN {_quote(engine, column.name)} {col_type}"
    default = column.server_default
    if default is not None:
        arg = getattr(default, "arg", None)
        text_value = getattr(arg, "text", arg)
        sql += " DEFAULT '" + str(text_value).replace("'", "''") + "'"
        if not column.nullable:
            sql += " NOT NULL"
    # A NOT NULL column without a default cannot be added to a table that already
    # has rows, so it is added as nullable (the ORM still enforces it for new rows).
    return sql


def _sqlite_path(engine: Engine):
    if engine.dialect.name != "sqlite":
        return None
    db = engine.url.database
    if not db or db == ":memory:":
        return None
    p = Path(db)
    return p if p.exists() else None


def run_migrations(engine: Engine, backup: bool = True) -> List[str]:
    log: List[str] = []
    insp = inspect(engine)
    existing_tables = set(insp.get_table_names())

    # ---- work out what is pending, so we only back up when something will change
    missing_tables = [t.name for t in Base.metadata.sorted_tables if t.name not in existing_tables]
    missing_cols = []
    for table in Base.metadata.sorted_tables:
        if table.name in existing_tables:
            have = {c["name"] for c in insp.get_columns(table.name)}
            missing_cols += [(table, c) for c in table.columns if c.name not in have]
    legacy_fee_col = "classes" in existing_tables and any(
        c["name"] == "term_fee" for c in insp.get_columns("classes")
    )

    if backup and existing_tables and (missing_tables or missing_cols or legacy_fee_col):
        src = _sqlite_path(engine)
        if src:
            dst = src.with_name(f"{src.name}.bak-{datetime.utcnow():%Y%m%d-%H%M%S}")
            shutil.copy2(src, dst)
            log.append(f"Backed up database to {dst.name}")

    # ---- tables
    Base.metadata.create_all(bind=engine)
    for name in missing_tables:
        if name in existing_tables:
            continue
        log.append(f"Created table {name}")

    # ---- columns
    with engine.begin() as conn:
        for table, column in missing_cols:
            conn.execute(text(_add_column_sql(engine, table, column)))
            log.append(f"Added column {table.name}.{column.name}")

    # ---- indexes on tables that already existed
    insp = inspect(engine)
    for table in Base.metadata.sorted_tables:
        if table.name not in existing_tables:
            continue
        have = {ix["name"] for ix in insp.get_indexes(table.name)}
        for ix in table.indexes:
            if ix.name not in have:
                ix.create(bind=engine)
                log.append(f"Created index {ix.name}")

    # ---- data: old classes.term_fee -> fee_schedule
    if legacy_fee_col:
        from sqlalchemy.orm import Session

        with Session(engine) as db:
            term = db.query(AcademicTerm).filter(AcademicTerm.is_active == True).first()  # noqa: E712
            legacy = db.execute(text("SELECT id, term_fee FROM classes")).all()
            if legacy and term is None:
                log.append("WARNING: classes have a legacy term_fee but no active term exists; "
                           "left the term_fee column in place. Create a term, then re-run migrate.py.")
            else:
                for class_id, fee in legacy:
                    if fee is None:
                        continue
                    exists = db.query(FeeSchedule).filter_by(
                        class_id=class_id, term_id=term.id, purpose=PaymentPurposeEnum.SCHOOL_FEES
                    ).first()
                    if not exists:
                        db.add(FeeSchedule(class_id=class_id, term_id=term.id,
                                           purpose=PaymentPurposeEnum.SCHOOL_FEES, amount=fee))
                        log.append(f"Moved fee {fee} for class id {class_id} into fee_schedule")
                db.commit()
                try:
                    with engine.begin() as conn:
                        conn.execute(text("ALTER TABLE classes DROP COLUMN term_fee"))
                    log.append("Dropped legacy column classes.term_fee")
                except Exception as exc:  # very old SQLite
                    log.append(f"WARNING: could not drop classes.term_fee ({exc}). "
                               "Upgrade SQLite (3.35+) or rebuild the classes table.")

    # ---- data: link old parent accounts (identifier = child's name) to their student
    from sqlalchemy.orm import Session

    with Session(engine) as db:
        orphans = db.query(User).filter(User.role == RoleEnum.PARENT, User.student_id.is_(None)).all()
        for u in orphans:
            matches = db.query(Student).filter(Student.full_name.ilike(u.identifier)).all()
            if len(matches) == 1:
                u.student_id = matches[0].id
                log.append(f"Linked parent account '{u.identifier}' to student {matches[0].admission_number}")
        db.commit()

    return log
