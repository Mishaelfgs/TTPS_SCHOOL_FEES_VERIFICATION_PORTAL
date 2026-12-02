import csv
import io
import json
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.database import get_db
from app.models import (
    AcademicTerm,
    FeeSchedule,
    Payment,
    PaymentPurposeEnum,
    PaymentStatusEnum,
    RoleEnum,
    SchoolClass,
    Student,
    User,
    VerificationMethodEnum,
)
from app.routers.auth import check_login, create_access_token, require_admin
from app.schemas import (
    AcademicTermCreate,
    AdminLoginRequest,
    BulkUploadSummary,
    ClassCreate,
    FeeUpsert,
    RejectRequest,
    StudentCreate,
)
from app.security import client_ip, login_throttle
from app.services import ledger, receipt_ai
from app.services.ledger import FEE_PURPOSE, PaymentError, money
from app.utils import normalize_phone, resolve_upload_path, sniff_mime

# Public: only the login lives here. Everything else is in `protected`.
router = APIRouter(prefix="/admin", tags=["Admin / Bursar"])
protected = APIRouter(dependencies=[Depends(require_admin)])

MAX_BULK_ROWS = 2000


# ---------------------------------------------------------------- auth
@router.post("/login")
def admin_login(credentials: AdminLoginRequest, request: Request, db: Session = Depends(get_db)):
    username = credentials.username.strip().lower()
    key = f"admin:{client_ip(request)}:{username}"
    login_throttle.check(key)

    user = (
        db.query(User)
        .filter(User.identifier == username, User.role.in_([RoleEnum.ADMIN, RoleEnum.BURSAR]))
        .first()
    )
    if not check_login(user, credentials.password, db):
        login_throttle.fail(key)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid admin username or password.")

    login_throttle.reset(key)
    return {"access_token": create_access_token(user), "token_type": "bearer", "role": "admin"}


# ---------------------------------------------------------------- payments
def _payment_query(db: Session):
    return db.query(Payment).options(joinedload(Payment.student).joinedload(Student.school_class))


def _receipt_check(p: Payment):
    """What the automatic receipt check found, or None if it did not run."""
    flags = json.loads(p.ai_flags) if p.ai_flags else []
    if p.receipt_score is None and not flags:
        return None
    return {
        "score": p.receipt_score,
        "flags": flags,
        "ocr_amount": float(p.ocr_amount) if p.ocr_amount is not None else None,
        "ocr_reference": p.ocr_reference,
    }


@protected.get("/system/status")
def system_status():
    ok, message = receipt_ai.ocr_status()
    return {"receipt_gate": settings.RECEIPT_GATE, "ocr_available": ok, "ocr_message": message}


@protected.get("/payments/pending")
def get_pending_payments(purpose: Optional[PaymentPurposeEnum] = None, db: Session = Depends(get_db)):
    q = _payment_query(db).filter(Payment.status == PaymentStatusEnum.PENDING)
    if purpose:
        q = q.filter(Payment.purpose == purpose)
    payments = q.order_by(Payment.created_at.asc()).all()

    fees = ledger.load_fee_map(db)
    totals = ledger.verified_totals_map(db, {p.student_id for p in payments})

    result = []
    for p in payments:
        s = p.student
        is_fee = p.purpose == FEE_PURPOSE
        fee = fees.get((s.class_id, p.term_id, FEE_PURPOSE)) if is_fee else None
        verified = totals.get((p.student_id, p.term_id, FEE_PURPOSE), Decimal("0"))
        outstanding = max(Decimal("0"), fee - (verified + money(p.amount_paid))) if fee is not None else Decimal("0")
        result.append({
            "payment_id": p.id,
            "student_name": s.full_name,
            "admission_number": s.admission_number,
            "class_name": s.school_class.name,
            "purpose": p.purpose.value,
            "purpose_note": p.purpose_note,
            "fee_configured": fee is not None if is_fee else None,
            "term_fee": float(fee) if fee is not None else 0.0,
            "total_verified": float(verified) if is_fee else 0.0,
            "outstanding_balance": float(outstanding),  # balance if this payment is approved
            "amount_paid": float(p.amount_paid),
            "proof_type": p.proof_type.value,
            "bank_reference": p.bank_reference,
            "proof_url": f"/admin/payments/{p.id}/proof",
            "admin_notes": p.admin_notes,
            "receipt_check": _receipt_check(p),
            "created_at": p.created_at.isoformat() if p.created_at else None,
        })
    return result


@protected.get("/payments/history")
def get_all_payments_history(
    purpose: Optional[PaymentPurposeEnum] = None,
    status_filter: Optional[PaymentStatusEnum] = Query(None, alias="status"),
    limit: int = Query(500, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    q = _payment_query(db)
    if purpose:
        q = q.filter(Payment.purpose == purpose)
    if status_filter:
        q = q.filter(Payment.status == status_filter)
    payments = q.order_by(Payment.created_at.desc(), Payment.id.desc()).offset(offset).limit(limit).all()

    fees = ledger.load_fee_map(db)
    verified_rows = (
        db.query(Payment.student_id, Payment.term_id, Payment.created_at, Payment.id, Payment.amount_paid)
        .filter(
            Payment.status == PaymentStatusEnum.VERIFIED,
            Payment.purpose == FEE_PURPOSE,
            Payment.student_id.in_({p.student_id for p in payments} or {-1}),
        )
        .all()
    )
    by_student_term = defaultdict(list)
    for sid, tid, created, pid, amount in verified_rows:
        by_student_term[(sid, tid)].append(((created or datetime.min, pid), money(amount)))

    result = []
    for p in payments:
        s = p.student
        is_fee = p.purpose == FEE_PURPOSE
        fee = fees.get((s.class_id, p.term_id, FEE_PURPOSE)) if is_fee else None
        balance_after = is_cleared = None
        if is_fee and fee is not None:
            marker = (p.created_at or datetime.min, p.id)
            paid_by_then = sum((amt for m, amt in by_student_term[(p.student_id, p.term_id)] if m <= marker), Decimal("0"))
            balance_after = max(Decimal("0"), fee - paid_by_then)
            is_cleared = balance_after <= 0
        result.append({
            "payment_id": p.id,
            "student_name": s.full_name,
            "admission_number": s.admission_number,
            "class_name": s.school_class.name,
            "purpose": p.purpose.value,
            "purpose_note": p.purpose_note,
            "term_fee": float(fee) if fee is not None else None,
            "amount_paid": float(p.amount_paid),
            "balance_after": float(balance_after) if balance_after is not None else None,
            "is_cleared": is_cleared,
            "status": p.status.value,
            "verification_method": p.verification_method.value if p.verification_method else None,
            "receipt_number": p.receipt_number,
            "bank_reference": p.bank_reference,
            "admin_notes": p.admin_notes,
            "created_at": p.created_at.isoformat() if p.created_at else None,
        })
    return result


@protected.get("/payments/{payment_id}/proof")
def get_payment_proof(payment_id: int, db: Session = Depends(get_db)):
    payment = db.get(Payment, payment_id)
    path = resolve_upload_path(payment.proof_file_url) if payment else None
    if path is None:
        raise HTTPException(status_code=404, detail="Proof file not found.")
    with open(path, "rb") as fh:
        mime = sniff_mime(fh.read(16)) or "application/octet-stream"
    return FileResponse(path, media_type=mime, headers={"Cache-Control": "private, no-store"})


@protected.post("/payments/{payment_id}/verify")
def verify_payment(
    payment_id: int,
    allow_overpayment: bool = False,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    payment = db.get(Payment, payment_id)
    if not payment:
        raise HTTPException(status_code=404, detail="Payment record not found.")
    try:
        ledger.verify_payment(db, payment, admin=admin, method=VerificationMethodEnum.MANUAL,
                              allow_overpayment=allow_overpayment)
    except PaymentError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)
    return {"message": "Payment verified and approved successfully.", "receipt_number": payment.receipt_number}


@protected.post("/payments/{payment_id}/reject")
def reject_payment(
    payment_id: int,
    body: RejectRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    payment = db.get(Payment, payment_id)
    if not payment:
        raise HTTPException(status_code=404, detail="Payment record not found.")
    try:
        ledger.reject_payment(db, payment, admin=admin, reason=body.reason.strip())
    except PaymentError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)
    return {"message": "Payment rejected."}


# ---------------------------------------------------------------- terms & fees
@protected.get("/terms")
def list_terms(db: Session = Depends(get_db)):
    return [
        {"id": t.id, "session_year": t.session_year, "term_name": t.term_name, "is_active": t.is_active}
        for t in db.query(AcademicTerm).order_by(AcademicTerm.session_year.desc(), AcademicTerm.term_name)
    ]


@protected.post("/terms", status_code=status.HTTP_201_CREATED)
def create_term(data: AcademicTermCreate, db: Session = Depends(get_db)):
    exists = db.query(AcademicTerm).filter_by(session_year=data.session_year.strip(), term_name=data.term_name.strip()).first()
    if exists:
        raise HTTPException(status_code=409, detail="That term already exists.")
    if data.is_active:
        db.query(AcademicTerm).update({AcademicTerm.is_active: False})
    term = AcademicTerm(session_year=data.session_year.strip(), term_name=data.term_name.strip(), is_active=data.is_active)
    db.add(term)
    db.commit()
    return {"id": term.id, "message": "Term created."}


@protected.post("/terms/{term_id}/activate")
def activate_term(term_id: int, db: Session = Depends(get_db)):
    term = db.get(AcademicTerm, term_id)
    if not term:
        raise HTTPException(status_code=404, detail="Term not found.")
    db.query(AcademicTerm).update({AcademicTerm.is_active: False})
    term.is_active = True
    db.commit()
    return {"message": f"{term.term_name} {term.session_year} is now the active term."}


@protected.get("/fees")
def list_fees(term_id: Optional[int] = None, db: Session = Depends(get_db)):
    q = db.query(FeeSchedule).options(joinedload(FeeSchedule.school_class), joinedload(FeeSchedule.term))
    if term_id:
        q = q.filter(FeeSchedule.term_id == term_id)
    return [
        {"id": f.id, "class_name": f.school_class.name, "term_id": f.term_id,
         "term": f"{f.term.term_name} {f.term.session_year}", "purpose": f.purpose.value, "amount": float(f.amount)}
        for f in q.order_by(FeeSchedule.term_id, FeeSchedule.class_id, FeeSchedule.purpose)
    ]


@protected.put("/fees")
def set_fee(data: FeeUpsert, db: Session = Depends(get_db)):
    term = db.get(AcademicTerm, data.term_id) if data.term_id else ledger.get_active_term(db)
    if not term:
        raise HTTPException(status_code=400, detail="No such term. Create or activate a term first.")
    s_class = _get_or_create_class(db, data.class_name)
    row = db.query(FeeSchedule).filter_by(class_id=s_class.id, term_id=term.id, purpose=data.purpose).first()
    if row:
        row.amount = money(data.amount)
    else:
        db.add(FeeSchedule(class_id=s_class.id, term_id=term.id, purpose=data.purpose, amount=money(data.amount)))
    db.commit()
    return {"message": f"{data.purpose.value} for {s_class.name} ({term.term_name} {term.session_year}) set to ₦{money(data.amount):,.2f}."}


@protected.delete("/fees/{fee_id}")
def delete_fee(fee_id: int, db: Session = Depends(get_db)):
    row = db.get(FeeSchedule, fee_id)
    if not row:
        raise HTTPException(status_code=404, detail="Fee not found.")
    db.delete(row)
    db.commit()
    return {"message": "Fee cleared. Parents will see 'fee not set' for that class and term."}


# ---------------------------------------------------------------- classes
@protected.get("/classes")
def list_classes(db: Session = Depends(get_db)):
    counts = dict(db.query(Student.class_id, func.count(Student.id)).group_by(Student.class_id).all())
    return [{"id": c.id, "name": c.name, "student_count": counts.get(c.id, 0)}
            for c in db.query(SchoolClass).order_by(SchoolClass.name)]


@protected.post("/classes", status_code=status.HTTP_201_CREATED)
def create_class(data: ClassCreate, db: Session = Depends(get_db)):
    name = data.name.strip()
    if db.query(SchoolClass).filter(func.lower(SchoolClass.name) == name.lower()).first():
        raise HTTPException(status_code=409, detail="That class already exists.")
    s_class = SchoolClass(name=name)
    db.add(s_class)
    db.commit()
    return {"id": s_class.id, "message": "Class added."}


# ---------------------------------------------------------------- students
def _get_or_create_class(db: Session, name: str) -> SchoolClass:
    name = name.strip()
    s_class = db.query(SchoolClass).filter(func.lower(SchoolClass.name) == name.lower()).first()
    if not s_class:
        s_class = SchoolClass(name=name)
        db.add(s_class)
        db.flush()
    return s_class


@protected.get("/students")
def list_students(q: Optional[str] = None, limit: int = Query(200, ge=1, le=1000), db: Session = Depends(get_db)):
    query = db.query(Student).options(joinedload(Student.school_class), joinedload(Student.user))
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(or_(Student.full_name.ilike(like), Student.admission_number.ilike(like)))
    return [
        {"id": s.id, "admission_number": s.admission_number, "full_name": s.full_name,
         "class_name": s.school_class.name, "parent_phone": s.parent_phone, "has_account": s.user is not None}
        for s in query.order_by(Student.full_name).limit(limit)
    ]


@protected.post("/students", status_code=status.HTTP_201_CREATED)
def create_student(data: StudentCreate, db: Session = Depends(get_db)):
    if db.query(Student).filter(func.lower(Student.admission_number) == data.admission_number.strip().lower()).first():
        raise HTTPException(status_code=409, detail="A student with that admission number already exists.")
    s_class = _get_or_create_class(db, data.class_name)
    student = Student(
        admission_number=data.admission_number.strip(),
        full_name=data.full_name.strip(),
        class_id=s_class.id,
        parent_phone=normalize_phone(data.parent_phone),
        parent_email=(data.parent_email or "").strip() or None,
    )
    db.add(student)
    db.commit()
    return {"id": student.id, "message": "Student added."}


@protected.post("/students/bulk", response_model=BulkUploadSummary)
def bulk_upload_students(file: UploadFile = File(...), db: Session = Depends(get_db)):
    """CSV columns: admission_number, full_name, class_name, parent_phone, parent_email (optional)."""
    raw = file.file.read(1024 * 1024 + 1)
    if len(raw) > 1024 * 1024:
        raise HTTPException(status_code=413, detail="CSV is too large (1 MB max).")
    try:
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="Could not read the file. Save it as CSV (UTF-8).")

    required = {"admission_number", "full_name", "class_name", "parent_phone"}
    headers = {(h or "").strip().lower() for h in (reader.fieldnames or [])}
    if not required <= headers:
        raise HTTPException(status_code=400, detail=f"CSV must have the columns: {', '.join(sorted(required))}.")

    total = inserted = skipped = 0
    errors = []
    seen = {a.lower() for (a,) in db.query(Student.admission_number).all()}
    for line_no, row in enumerate(reader, start=2):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        total += 1
        if total > MAX_BULK_ROWS:
            errors.append(f"Stopped at {MAX_BULK_ROWS} rows; split the file and upload the rest separately.")
            break
        missing = [c for c in required if not row.get(c)]
        if missing:
            errors.append(f"Line {line_no}: missing {', '.join(sorted(missing))}.")
            continue
        if row["admission_number"].lower() in seen:
            skipped += 1
            continue
        s_class = _get_or_create_class(db, row["class_name"])
        db.add(Student(
            admission_number=row["admission_number"], full_name=row["full_name"], class_id=s_class.id,
            parent_phone=normalize_phone(row["parent_phone"]), parent_email=row.get("parent_email") or None,
        ))
        seen.add(row["admission_number"].lower())
        inserted += 1
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Upload failed because of a duplicate admission number. Nothing was saved.")
    return BulkUploadSummary(total_rows=total, successful_inserts=inserted, skipped_duplicates=skipped, errors=errors)


router.include_router(protected)
