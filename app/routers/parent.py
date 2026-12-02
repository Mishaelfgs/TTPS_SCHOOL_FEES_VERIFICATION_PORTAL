import hashlib
import json
import logging
import uuid
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import (
    Payment,
    PaymentPurposeEnum,
    PaymentStatusEnum,
    ProofTypeEnum,
    RoleEnum,
    Student,
    User,
)
from app.routers.auth import check_login, create_access_token, get_password_hash, require_parent
from app.schemas import ParentLoginRequest, ParentRegisterRequest
from app.security import client_ip, login_throttle, register_throttle
from app.services import receipt_ai
from app.services.ledger import fee_summary, get_active_term, money, notify
from app.utils import EXTENSIONS, normalize_phone, sniff_mime, stored_path

router = APIRouter(prefix="/parent", tags=["Parent Portal"])
log = logging.getLogger("ttps.upload")

CHUNK = 1024 * 1024


def _find_student(db: Session, admission_number: str) -> Optional[Student]:
    return db.query(Student).filter(func.lower(Student.admission_number) == admission_number.strip().lower()).first()


@router.post("/login")
def parent_login(credentials: ParentLoginRequest, request: Request, db: Session = Depends(get_db)):
    key = f"parent:{client_ip(request)}:{credentials.admission_number.strip().lower()}"
    login_throttle.check(key)

    student = _find_student(db, credentials.admission_number)
    user = student.user if student else None
    if user is not None and user.role != RoleEnum.PARENT:
        user = None

    if not check_login(user, credentials.password, db):
        login_throttle.fail(key)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid admission number or password.")

    login_throttle.reset(key)
    return {
        "access_token": create_access_token(user),
        "token_type": "bearer",
        "role": "parent",
        "student_name": student.full_name,
    }


@router.post("/register", status_code=status.HTTP_201_CREATED)
def parent_register(data: ParentRegisterRequest, request: Request, db: Session = Depends(get_db)):
    """A parent can only claim a student the school has already added, by proving the phone number on file.

    It never creates students and never changes an existing account's password.
    """
    key = f"register:{client_ip(request)}"
    register_throttle.check(key)

    student = _find_student(db, data.admission_number)
    phone_ok = student is not None and normalize_phone(student.parent_phone) == normalize_phone(data.parent_phone)
    if not phone_ok:
        register_throttle.fail(key)
        # Same message whether the admission number or the phone was wrong, so nobody can probe for valid numbers
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="We could not match those details. Check the admission number and the phone number the school has on file, or contact the bursar.",
        )

    if student.user is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account already exists for this student. Sign in instead, or ask the bursar to reset the password.",
        )

    user = User(
        identifier=student.admission_number,
        password_hash=get_password_hash(data.password),
        role=RoleEnum.PARENT,
        student_id=student.id,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account already exists for this student.")

    register_throttle.reset(key)
    return {"message": "Account created successfully. You can now sign in."}


@router.get("/balance")
def get_parent_balance(db: Session = Depends(get_db), current_user: User = Depends(require_parent)):
    student = db.get(Student, current_user.student_id) if current_user.student_id else None
    if not student:
        raise HTTPException(status_code=404, detail="Student profile not found.")

    term = get_active_term(db)
    summary = fee_summary(db, student, term)

    q = db.query(Payment).filter(Payment.student_id == student.id)
    if term:
        q = q.filter(Payment.term_id == term.id)
    payments = q.order_by(Payment.created_at.desc()).limit(100).all()

    return {
        "full_name": student.full_name,
        "admission_number": student.admission_number,
        "class_name": student.school_class.name,
        "current_term": term.term_name if term else "No active term",
        "session_year": term.session_year if term else "",
        "fee_configured": summary["fee_configured"],
        "total_term_fee": float(summary["total_fee"]),
        "total_verified_paid": float(summary["verified_paid"]),
        "outstanding_balance": float(summary["outstanding"]),
        "recent_payments": [
            {
                "id": p.id,
                "amount_paid": float(p.amount_paid),
                "status": p.status.value,
                "purpose": p.purpose.value,
                "purpose_note": p.purpose_note,
                "bank_reference": p.bank_reference,
                "receipt_number": p.receipt_number,
                "admin_notes": p.admin_notes if p.status == PaymentStatusEnum.REJECTED else None,
                "created_at": p.created_at.isoformat() if p.created_at else None,
            }
            for p in payments
        ],
    }


class _TooLarge(Exception):
    pass


@router.post("/upload-receipt", status_code=status.HTTP_201_CREATED)
def upload_receipt(
    amount: Decimal = Form(..., gt=0, le=Decimal("50000000")),
    proof_type: ProofTypeEnum = Form(...),
    bank_reference: Optional[str] = Form(None, max_length=100),
    purpose: PaymentPurposeEnum = Form(PaymentPurposeEnum.SCHOOL_FEES),
    purpose_note: Optional[str] = Form(None, max_length=255),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_parent),
):
    student = db.get(Student, current_user.student_id) if current_user.student_id else None
    if not student:
        raise HTTPException(status_code=404, detail="Student profile not found.")
    term = get_active_term(db)
    if not term:
        raise HTTPException(status_code=400, detail="No active academic term found.")

    purpose_note = (purpose_note or "").strip() or None
    if purpose == PaymentPurposeEnum.OTHERS and not purpose_note:
        raise HTTPException(status_code=422, detail="Please describe what this payment is for.")
    if purpose != PaymentPurposeEnum.OTHERS:
        purpose_note = None

    reference = (bank_reference or "").strip() or None
    if reference:
        clash = db.query(Payment).filter(func.lower(Payment.bank_reference) == reference.lower()).first()
        if clash:
            raise HTTPException(
                status_code=409,
                detail="This bank reference has already been used for another payment. If you think this is a mistake, contact the bursar.",
            )

    # ---- store the file: identified by content, random name, size-capped
    head = file.file.read(16)
    file.file.seek(0)
    mime = sniff_mime(head)
    if mime is None:
        raise HTTPException(status_code=400, detail="Unsupported file. Upload a JPG, PNG or WEBP image, or a PDF.")

    settings.receipts_dir.mkdir(parents=True, exist_ok=True)
    final_path = settings.receipts_dir / f"{uuid.uuid4().hex}{EXTENSIONS[mime]}"
    digest = hashlib.sha256()
    size = 0
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    try:
        with open(final_path, "wb") as out:
            while chunk := file.file.read(CHUNK):
                size += len(chunk)
                if size > max_bytes:
                    raise _TooLarge()
                digest.update(chunk)
                out.write(chunk)
    except _TooLarge:
        final_path.unlink(missing_ok=True)
        raise HTTPException(status_code=413, detail=f"File is too large. The limit is {settings.MAX_UPLOAD_MB} MB.")
    file_hash = digest.hexdigest()

    def discard(code: int, detail: str):
        final_path.unlink(missing_ok=True)
        raise HTTPException(status_code=code, detail=detail)

    if db.query(Payment.id).filter(
        Payment.file_hash == file_hash,
        Payment.status != PaymentStatusEnum.REJECTED,
    ).first():
        discard(409, "This receipt has already been submitted.")

    # ---- receipt gate: refuse things that are not receipts, flag anything doubtful for the bursar
    evaluation = None
    if settings.RECEIPT_GATE != "off":
        evaluation = receipt_ai.evaluate(final_path, mime, amount=money(amount), typed_reference=reference)
        if evaluation.verdict == "block":
            if settings.RECEIPT_GATE == "block":
                log.info("Upload blocked (%s) for student %s", evaluation.block_code, student.admission_number)
                discard(422, {"code": evaluation.block_code, "message": evaluation.block_message})
            evaluation.flags.append(f"Would have been refused: {evaluation.block_message}")

    detected = evaluation.reference if evaluation else None
    final_reference = reference or detected            # a reference read off the receipt fills in when none was typed
    keys = {k for k in (receipt_ai.reference_key(reference or ""), receipt_ai.reference_key(detected or "")) if k}
    clash = db.query(Payment.id).filter(
        Payment.status != PaymentStatusEnum.REJECTED,
        or_(Payment.reference_key.in_(keys or {"-"}), Payment.ocr_reference == (detected or "-")),
    ).first()
    if not clash and final_reference and not reference:
        clash = db.query(Payment.id).filter(func.lower(Payment.bank_reference) == final_reference.lower()).first()
    if clash:
        discard(409, "This transfer has already been submitted. If you think this is a mistake, contact the bursar.")

    ocr_amount = None
    if evaluation and evaluation.amounts:
        ocr_amount = next((a for a in evaluation.amounts if abs(a - money(amount)) <= Decimal("0.01")), evaluation.amounts[0])

    payment = Payment(
        student_id=student.id,
        term_id=term.id,
        amount_paid=money(amount),
        proof_type=proof_type,
        purpose=purpose,
        purpose_note=purpose_note,
        bank_reference=final_reference,
        reference_key=receipt_ai.reference_key(final_reference or "") or None,
        proof_file_url=stored_path(final_path),
        file_hash=file_hash,
        status=PaymentStatusEnum.PENDING,
        receipt_score=evaluation.score if evaluation else None,
        ocr_amount=ocr_amount,
        ocr_reference=detected,
        ai_flags=evaluation.flags_json if evaluation else None,
    )
    db.add(payment)
    try:
        db.flush()
        label = purpose_note if purpose == PaymentPurposeEnum.OTHERS else purpose.value.replace("_", " ").title()
        needs_look = " (flagged for a closer look)" if evaluation and evaluation.flags else ""
        notify(db, "NEW_PAYMENT", f"{student.full_name} submitted ₦{money(amount):,.2f} for {label}{needs_look}", payment.id)
        db.commit()
    except IntegrityError:
        db.rollback()
        discard(409, "This receipt or bank reference has already been submitted.")

    db.refresh(payment)
    return {"message": "Receipt uploaded successfully.", "payment_id": payment.id, "ai_warning": None}
