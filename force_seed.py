from app.database import engine, SessionLocal
from app.config import settings
from app.models import Base, User, Student, SchoolClass, AcademicTerm, RoleEnum
from app.routers.auth import get_password_hash

# Ensure tables exist
Base.metadata.create_all(bind=engine)

db = SessionLocal()

# 1. Create Active Term
term = db.query(AcademicTerm).filter(AcademicTerm.is_active == True).first()
if not term:
    term = AcademicTerm(term_name="First Term", session_year="2026/2027", is_active=True)
    db.add(term)
    db.commit()
    db.refresh(term)

# 2. Create Class
s_class = db.query(SchoolClass).filter(SchoolClass.name == "Primary 1").first()
if not s_class:
    s_class = SchoolClass(name="Primary 1", term_fee=75000.00)
    db.add(s_class)
    db.commit()
    db.refresh(s_class)

# 3. Create Student
student = db.query(Student).filter(Student.admission_number == "DEMO/001").first()
if not student:
    student = Student(admission_number="DEMO/001", full_name="Example Student", class_id=s_class.id)
    db.add(student)
    db.commit()
    db.refresh(student)

hashed_pw = get_password_hash(settings.DEFAULT_PARENT_PASSWORD)

# 5. Create or Update User record
user = db.query(User).filter(User.identifier == "Example Student").first()
if not user:
    user = User(
        identifier="Example Student",
        password_hash=hashed_pw,
        role=RoleEnum.PARENT,
        student_id=student.id
    )
    db.add(user)
    db.commit()
    print("SUCCESS: Created example user: Example Student")
else:
    user.password_hash = hashed_pw
    user.student_id = student.id
    db.commit()
    print("SUCCESS: Updated example user: Example Student")

db.close()