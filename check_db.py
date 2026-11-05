from app.database import SessionLocal
from app.models import User, Student

db = SessionLocal()
users = db.query(User).all()
students = db.query(Student).all()

print("--- USERS IN DB ---")
for u in users:
    print(f"ID: {u.id}, Identifier: {u.identifier}, Hash: {u.password_hash[:15]}...")

print("--- STUDENTS IN DB ---")
for s in students:
    print(f"ID: {s.id}, AdmNo: {s.admission_number}, Name: {s.full_name}")

db.close()