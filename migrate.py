"""Run once after updating the code:  python migrate.py

Safe to run repeatedly. It also runs automatically when the API starts.
"""
from app.database import SessionLocal, engine
from app.migrations import run_migrations
from app.models import Student

if __name__ == "__main__":
    actions = run_migrations(engine)
    print("\n".join(f"  - {a}" for a in actions) if actions else "  Database already up to date.")

    db = SessionLocal()
    try:
        students = db.query(Student).order_by(Student.full_name).all()
        if students:
            print("\nParents now sign in with the ADMISSION NUMBER (not the child's name):")
            for s in students:
                state = "account created" if s.user else "no account yet"
                print(f"  {s.admission_number:<18} {s.full_name:<30} {state}")
    finally:
        db.close()
