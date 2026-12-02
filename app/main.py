import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import SessionLocal, engine
from app.migrations import run_migrations
from app.models import (
    AcademicTerm,
    FeeSchedule,
    PaymentPurposeEnum,
    RoleEnum,
    SchoolClass,
    Student,
    User,
)
from app.routers import admin, parent
from app.routers.auth import get_password_hash
from app.services import receipt_ai

log = logging.getLogger("uvicorn.error")   # uvicorn always shows this one in the console


def seed_database() -> None:
    db = SessionLocal()
    try:
        term = db.query(AcademicTerm).filter(AcademicTerm.is_active == True).first()  # noqa: E712
        if not term:
            term = AcademicTerm(term_name="First Term", session_year="2026/2027", is_active=True)
            db.add(term)
            db.commit()

        if settings.DEFAULT_ADMIN_PASSWORD:
            has_admin = db.query(User).filter(User.role == RoleEnum.ADMIN).first()
            if not has_admin:
                db.add(User(identifier="admin", password_hash=get_password_hash(settings.DEFAULT_ADMIN_PASSWORD),
                            role=RoleEnum.ADMIN, student_id=None))
                db.commit()
                log.warning("Created the initial admin user 'admin'. Change its password after first sign-in.")

        if settings.SEED_DEMO_DATA and settings.DEFAULT_PARENT_PASSWORD:
            s_class = db.query(SchoolClass).filter(SchoolClass.name == "Primary 1").first()
            if not s_class:
                s_class = SchoolClass(name="Primary 1")
                db.add(s_class)
                db.flush()
            if not db.query(FeeSchedule).filter_by(class_id=s_class.id, term_id=term.id,
                                                    purpose=PaymentPurposeEnum.SCHOOL_FEES).first():
                db.add(FeeSchedule(class_id=s_class.id, term_id=term.id,
                                   purpose=PaymentPurposeEnum.SCHOOL_FEES, amount=75000))
            student = db.query(Student).filter(Student.admission_number == "DEMO/001").first()
            if not student:
                student = Student(admission_number="DEMO/001", full_name="Example Student", class_id=s_class.id,
                                  parent_phone="08000000000", parent_email=None)
                db.add(student)
                db.flush()
            if not db.query(User).filter(User.student_id == student.id).first():
                db.add(User(identifier=student.admission_number,
                            password_hash=get_password_hash(settings.DEFAULT_PARENT_PASSWORD),
                            role=RoleEnum.PARENT, student_id=student.id))
            db.commit()
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    for line in run_migrations(engine):
        log.info("migration: %s", line)
    settings.receipts_dir.mkdir(parents=True, exist_ok=True)
    seed_database()
    ocr_ok, ocr_msg = receipt_ai.ocr_status(max_age=0)
    if settings.RECEIPT_GATE == "off":
        log.warning("RECEIPT GATE IS OFF (RECEIPT_GATE=off): uploads are not checked.")
    elif not ocr_ok:
        log.warning("RECEIPT GATE INACTIVE: %s", ocr_msg)
    else:
        log.info("Receipt gate: %s (%s)", settings.RECEIPT_GATE, ocr_msg)
    yield


app = FastAPI(title="Tender Treasures Private School - Fee Portal", version="1.1.0", lifespan=lifespan)

# The API uses Bearer tokens (no cookies), so credentials are not needed for CORS.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

# NOTE: uploads are deliberately NOT mounted as static files. Proofs are served by
# GET /admin/payments/{id}/proof, which requires an admin token.
app.include_router(admin.router)
app.include_router(parent.router)


@app.get("/")
def root():
    return {"message": "TTPS Fee Portal API is live"}
