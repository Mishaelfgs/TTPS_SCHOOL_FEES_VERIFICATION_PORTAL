import os
import shutil
import joblib
import pytesseract
from PIL import Image
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User, Payment, Student, SchoolClass, AcademicTerm, PaymentStatusEnum, RoleEnum
from app.routers.auth import get_current_user, verify_password, create_access_token, get_password_hash

router = APIRouter(prefix="/parent", tags=["Parent Portal"])

# Load the trained machine learning model on startup (fallback gracefully if not yet trained)
try:
    ml_model = joblib.load("receipt_classifier.pkl")
except Exception:
    ml_model = None

class ParentLoginRequest(BaseModel):
    child_name: str
    password: str

class ParentRegisterRequest(BaseModel):
    child_name: str
    parent_phone: str
    class_name: str
    term_name: str  # Added term dropdown selection support
    password: str

@router.post("/login")
def parent_login(credentials: ParentLoginRequest, db: Session = Depends(get_db)):
    clean_name = credentials.child_name.strip()
    user = db.query(User).filter(User.identifier.ilike(clean_name), User.role == RoleEnum.PARENT).first()
    
    if not user or not verify_password(credentials.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid child name or password."
        )

    token = create_access_token(data={"sub": user.identifier, "role": "parent"})
    return {"access_token": token, "token_type": "bearer"}

@router.post("/register")
def parent_register(data: ParentRegisterRequest, db: Session = Depends(get_db)):
    clean_name = data.child_name.strip()
    
    student = db.query(Student).filter(Student.full_name.ilike(clean_name)).first()
    
    # Verify or create school class
    s_class = db.query(SchoolClass).filter(SchoolClass.name.ilike(data.class_name.strip())).first()
    if not s_class:
        s_class = SchoolClass(name=data.class_name.strip(), term_fee=75000.00)
        db.add(s_class)
        db.commit()
        db.refresh(s_class)

    # Verify or find the selected academic term (falls back to active term if mismatch)
    term = db.query(AcademicTerm).filter(AcademicTerm.term_name.ilike(data.term_name.strip())).first()
    if not term:
        term = db.query(AcademicTerm).filter(AcademicTerm.is_active == True).first()

    if not student:
        student = Student(
            admission_number=f"TTPS/2026/{int(datetime.utcnow().timestamp())}"[-6:],
            full_name=clean_name,
            class_id=s_class.id,
            parent_phone=data.parent_phone.strip()
        )
        db.add(student)
        db.commit()
        db.refresh(student)
    else:
        # Update class if student already existed
        student.class_id = s_class.id
        db.commit()

    user = db.query(User).filter(User.identifier.ilike(clean_name)).first()
    hashed_pw = get_password_hash(data.password)

    if user:
        user.password_hash = hashed_pw
        user.student_id = student.id
        db.commit()
    else:
        user = User(
            identifier=clean_name,
            password_hash=hashed_pw,
            role=RoleEnum.PARENT,
            student_id=student.id
        )
        db.add(user)
        db.commit()

    return {"message": "Account registered/updated successfully."}

@router.get("/balance")
def get_parent_balance(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    student = db.query(Student).filter(Student.id == current_user.student_id).first()
    if not student:
        student = db.query(Student).filter(Student.full_name.ilike(current_user.identifier)).first()

    if not student:
        raise HTTPException(status_code=404, detail="Student profile not found.")

    term = db.query(AcademicTerm).filter(AcademicTerm.is_active == True).first()
    term_name = term.term_name if term else "First Term"
    session_year = term.session_year if term else "2026/2027"

    s_class = db.query(SchoolClass).filter(SchoolClass.id == student.class_id).first()
    total_term_fee = float(s_class.term_fee) if s_class and s_class.term_fee else 75000.00

    payments = db.query(Payment).filter(Payment.student_id == student.id).order_by(Payment.created_at.desc()).all()
    total_verified_paid = sum(float(p.amount_paid) for p in payments if p.status == PaymentStatusEnum.VERIFIED)
    outstanding_balance = max(0.0, total_term_fee - total_verified_paid)

    recent_payments = [{
        "id": p.id,
        "amount_paid": float(p.amount_paid),
        "status": p.status.value if hasattr(p.status, "value") else str(p.status),
        "bank_reference": p.bank_reference,
        "receipt_number": p.receipt_number,
        "admin_notes": p.admin_notes,
        "created_at": p.created_at.isoformat() if p.created_at else None
    } for p in payments]

    return {
        "full_name": student.full_name,
        "admission_number": student.admission_number,
        "class_name": s_class.name if s_class else "Primary 1",
        "current_term": term_name,
        "session_year": session_year,
        "total_term_fee": total_term_fee,
        "total_verified_paid": total_verified_paid,
        "outstanding_balance": outstanding_balance,
        "recent_payments": recent_payments
    }

@router.post("/upload-receipt")
def upload_receipt(
    amount: float = Form(...),
    proof_type: str = Form(...),
    bank_reference: Optional[str] = Form(None),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    student = db.query(Student).filter(Student.id == current_user.student_id).first()
    if not student:
        student = db.query(Student).filter(Student.full_name.ilike(current_user.identifier)).first()

    if not student:
        raise HTTPException(status_code=404, detail="Student profile not found.")

    term = db.query(AcademicTerm).filter(AcademicTerm.is_active == True).first()
    if not term:
        raise HTTPException(status_code=400, detail="No active academic term found.")

    os.makedirs("uploads/receipts", exist_ok=True)
    file_path = f"uploads/receipts/{datetime.utcnow().timestamp()}_{file.filename}"
    
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    # --- MACHINE LEARNING & OCR RECEIPT INSPECTION ---
    ai_warning = None
    if ml_model and file.content_type and file.content_type.startswith("image/"):
        try:
            img = Image.open(file_path)
            extracted_text = pytesseract.image_to_string(img)
            
            prediction = ml_model.predict([extracted_text])[0]
            probability = max(ml_model.predict_proba([extracted_text])[0])

            if prediction == 0 and probability > 0.55:
                ai_warning = f"⚠️ AI Flagged: Suspicious upload (Confidence: {probability:.2f}). May not be a valid receipt."
        except Exception:
            pass
    # ------------------------------------------------

    payment = Payment(
        student_id=student.id,
        term_id=term.id,
        amount_paid=amount,
        proof_type=proof_type,
        bank_reference=bank_reference,
        proof_file_url=file_path,
        status=PaymentStatusEnum.PENDING,
        admin_notes=ai_warning
    )
    db.add(payment)
    db.commit()
    db.refresh(payment)

    return {
        "message": "Receipt uploaded successfully.", 
        "payment_id": payment.id,
        "ai_warning": ai_warning
    }