import os
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings
from app.database import engine, SessionLocal
from app.models import Base, User, Student, SchoolClass, AcademicTerm, RoleEnum
from app.routers import admin, parent
from app.routers.auth import get_password_hash

# 1. Create tables immediately on import
Base.metadata.create_all(bind=engine)
os.makedirs("uploads/receipts", exist_ok=True)

# 2. Seed data immediately on startup/import
def seed_database():
    db = SessionLocal()
    try:
        # Seed Active Academic Term
        term = db.query(AcademicTerm).filter(AcademicTerm.is_active == True).first()
        if not term:
            term = AcademicTerm(term_name="First Term", session_year="2026/2027", is_active=True)
            db.add(term)
            db.commit()

        # Seed Default Class
        s_class = db.query(SchoolClass).filter(SchoolClass.name == "Primary 1").first()
        if not s_class:
            s_class = SchoolClass(name="Primary 1", term_fee=75000.00)
            db.add(s_class)
            db.commit()

        # Seed an example student for a fresh local database.
        student = db.query(Student).filter(Student.full_name == "Example Student").first()
        if not student:
            student = Student(
                admission_number="DEMO/001",
                full_name="Example Student",
                class_id=s_class.id,
                parent_phone="0000000000",
                parent_email="parent@example.invalid"
            )
            db.add(student)
            db.commit()

        user = db.query(User).filter(User.identifier == "Example Student").first()
        if not user:
            user = User(
                identifier="Example Student",
                password_hash=get_password_hash(settings.DEFAULT_PARENT_PASSWORD),
                role=RoleEnum.PARENT,
                student_id=student.id
            )
            db.add(user)
            db.commit()
            print(">>> DIRECT SEED SUCCESS: Created example parent user")

        if settings.DEFAULT_ADMIN_PASSWORD:
            admin_user = db.query(User).filter(User.identifier == "admin").first()
            if not admin_user:
                admin_user = User(
                    identifier="admin",
                    password_hash=get_password_hash(settings.DEFAULT_ADMIN_PASSWORD),
                    role=RoleEnum.ADMIN,
                    student_id=None
                )
                db.add(admin_user)
                db.commit()
                print(">>> DIRECT SEED SUCCESS: Created admin/bursar user")

    except Exception as e:
        print(">>> DIRECT SEED ERROR:", e)
    finally:
        db.close()

seed_database()

app = FastAPI(
    title="Tender Treasures Private School - Fee Portal",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)

# Mount uploads directory so payment proofs can be viewed by the bursar
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

app.include_router(admin.router)
app.include_router(parent.router)

@app.get("/")
def root():
    return {"message": "TTPS Fee Portal API is live"}