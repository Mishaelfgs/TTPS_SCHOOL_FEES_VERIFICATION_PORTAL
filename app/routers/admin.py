from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from app.database import get_db
from app.models import User, Payment, Student, SchoolClass, PaymentStatusEnum, RoleEnum
from app.routers.auth import create_access_token, verify_password
from datetime import datetime

router = APIRouter(prefix="/admin", tags=["Admin / Bursar"])

class AdminLoginRequest(BaseModel):
    username: str
    password: str

@router.post("/login")
def admin_login(credentials: AdminLoginRequest, db: Session = Depends(get_db)):
    clean_user = credentials.username.strip().lower()
    
    user = db.query(User).filter(User.identifier == clean_user, User.role == RoleEnum.ADMIN).first()
    if not user or not verify_password(credentials.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid admin username or password."
        )

    token = create_access_token(data={"sub": user.identifier, "role": "admin"})
    return {"access_token": token, "token_type": "bearer", "role": "admin"}

@router.get("/payments/pending")
def get_pending_payments(db: Session = Depends(get_db)):
    payments = db.query(Payment).filter(Payment.status == PaymentStatusEnum.PENDING).all()
    
    result = []
    for p in payments:
        student_info = db.query(Student, SchoolClass)\
            .join(SchoolClass, Student.class_id == SchoolClass.id)\
            .filter(Student.id == p.student_id)\
            .first()
            
        student, s_class = student_info if student_info else (None, None)
        
        term_fee = float(s_class.term_fee) if s_class and s_class.term_fee else 75000.00
        
        # Get all prior verified payments + this pending one to simulate balance after
        all_student_payments = db.query(Payment).filter(Payment.student_id == p.student_id).all()
        total_verified = sum(float(pay.amount_paid) for pay in all_student_payments if pay.status == PaymentStatusEnum.VERIFIED)
        
        # Outstanding balance remaining if this current pending payment gets approved
        balance_after = max(0.0, term_fee - (total_verified + float(p.amount_paid)))

        result.append({
            "payment_id": p.id,
            "student_name": student.full_name if student else "Unknown",
            "admission_number": student.admission_number if student else "N/A",
            "class_name": s_class.name if s_class else "Primary 1",
            "term_fee": term_fee,
            "total_verified": total_verified,
            "outstanding_balance": float(balance_after),
            "amount_paid": float(p.amount_paid),
            "proof_type": p.proof_type.value if hasattr(p.proof_type, "value") else str(p.proof_type),
            "bank_reference": p.bank_reference,
            "proof_file_url": f"http://127.0.0.1:8000/{p.proof_file_url}" if p.proof_file_url else "",
            "created_at": p.created_at.isoformat() if p.created_at else None
        })
    return result

@router.get("/payments/history")
def get_all_payments_history(db: Session = Depends(get_db)):
    payments = db.query(Payment).order_by(Payment.created_at.desc()).all()
    
    result = []
    for p in payments:
        student_info = db.query(Student, SchoolClass)\
            .join(SchoolClass, Student.class_id == SchoolClass.id)\
            .filter(Student.id == p.student_id)\
            .first()
            
        student, s_class = student_info if student_info else (None, None)
        term_fee = float(s_class.term_fee) if s_class and s_class.term_fee else 75000.00
        
        # Cumulative verified payments up to this specific transaction instance
        prior_or_equal_payments = db.query(Payment).filter(
            Payment.student_id == p.student_id,
            Payment.created_at <= p.created_at
        ).all()
        
        total_verified_at_time = sum(float(pay.amount_paid) for pay in prior_or_equal_payments if pay.status == PaymentStatusEnum.VERIFIED)
        balance_after_payment = max(0.0, term_fee - total_verified_at_time)
        is_cleared = balance_after_payment <= 0.0

        result.append({
            "payment_id": p.id,
            "student_name": student.full_name if student else "Unknown",
            "admission_number": student.admission_number if student else "N/A",
            "class_name": s_class.name if s_class else "Primary 1",
            "term_fee": term_fee,
            "amount_paid": float(p.amount_paid) if p.amount_paid else 0.0,
            "balance_after": float(balance_after_payment),
            "is_cleared": bool(is_cleared),
            "status": p.status.value if hasattr(p.status, "value") else str(p.status),
            "receipt_number": p.receipt_number,
            "bank_reference": p.bank_reference,
            "created_at": p.created_at.isoformat() if p.created_at else None
        })
    return result

@router.post("/payments/{payment_id}/verify")
def verify_payment(payment_id: int, db: Session = Depends(get_db)):
    payment = db.query(Payment).filter(Payment.id == payment_id).first()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment record not found.")

    if payment.status == PaymentStatusEnum.VERIFIED:
        return {"message": "Payment is already verified."}

    receipt_no = f"TTPS-RCP-{datetime.utcnow().strftime('%Y%m%d')}-{payment.id:04d}"

    payment.status = PaymentStatusEnum.VERIFIED
    payment.receipt_number = receipt_no
    payment.verified_at = datetime.utcnow()
    db.commit()

    return {"message": "Payment verified and approved successfully.", "receipt_number": receipt_no}

@router.post("/payments/{payment_id}/reject")
def reject_property(payment_id: int, reason: str = "Invalid proof provided", db: Session = Depends(get_db)):
    payment = db.query(Payment).filter(Payment.id == payment_id).first()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment record not found.")

    payment.status = PaymentStatusEnum.REJECTED
    payment.admin_notes = reason
    db.commit()

    return {"message": "Payment rejected."}