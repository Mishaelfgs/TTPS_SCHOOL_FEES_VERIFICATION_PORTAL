"""Fee and payment rules shared by the parent router, admin router and Gmail reconciliation."""
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import (
    AcademicTerm,
    FeeSchedule,
    Notification,
    Payment,
    PaymentPurposeEnum,
    PaymentStatusEnum,
    Student,
    User,
    VerificationMethodEnum,
)

FEE_PURPOSE = PaymentPurposeEnum.SCHOOL_FEES
_CENTS = Decimal("0.01")
Key = Tuple[int, int, PaymentPurposeEnum]


def money(value) -> Decimal:
    return Decimal(str(value if value is not None else 0)).quantize(_CENTS, ROUND_HALF_UP)


class PaymentError(Exception):
    def __init__(self, status_code: int, detail, ):
        self.status_code = status_code
        self.detail = detail
        super().__init__(str(detail))


def get_active_term(db: Session) -> Optional[AcademicTerm]:
    return db.query(AcademicTerm).filter(AcademicTerm.is_active == True).first()  # noqa: E712


def get_fee(db: Session, class_id: int, term_id: int, purpose=FEE_PURPOSE) -> Optional[Decimal]:
    row = db.query(FeeSchedule).filter_by(class_id=class_id, term_id=term_id, purpose=purpose).first()
    return money(row.amount) if row else None


def load_fee_map(db: Session) -> Dict[Key, Decimal]:
    return {(f.class_id, f.term_id, f.purpose): money(f.amount) for f in db.query(FeeSchedule).all()}


def verified_total(db: Session, student_id: int, term_id: int, purpose=FEE_PURPOSE) -> Decimal:
    total = (
        db.query(func.coalesce(func.sum(Payment.amount_paid), 0))
        .filter(
            Payment.student_id == student_id,
            Payment.term_id == term_id,
            Payment.purpose == purpose,
            Payment.status == PaymentStatusEnum.VERIFIED,
        )
        .scalar()
    )
    return money(total)


def verified_totals_map(db: Session, student_ids=None) -> Dict[Key, Decimal]:
    q = db.query(
        Payment.student_id, Payment.term_id, Payment.purpose, func.sum(Payment.amount_paid)
    ).filter(Payment.status == PaymentStatusEnum.VERIFIED)
    if student_ids is not None:
        q = q.filter(Payment.student_id.in_(list(student_ids) or [-1]))
    return {(s, t, p): money(total) for s, t, p, total in q.group_by(Payment.student_id, Payment.term_id, Payment.purpose)}


def fee_summary(db: Session, student: Student, term: Optional[AcademicTerm]) -> dict:
    """School-fee position for one student in one term. Other purposes never affect it."""
    if term is None:
        return {"fee_configured": False, "total_fee": Decimal("0"), "verified_paid": Decimal("0"),
                "outstanding": Decimal("0")}
    fee = get_fee(db, student.class_id, term.id)
    paid = verified_total(db, student.id, term.id)
    return {
        "fee_configured": fee is not None,
        "total_fee": fee if fee is not None else Decimal("0"),
        "verified_paid": paid,
        "outstanding": max(Decimal("0"), fee - paid) if fee is not None else Decimal("0"),
    }


def notify(db: Session, kind: str, message: str, payment_id: Optional[int] = None) -> None:
    """Queue a bursar notification (caller commits)."""
    db.add(Notification(kind=kind, message=message[:255], payment_id=payment_id))


def verify_payment(
    db: Session,
    payment: Payment,
    *,
    admin: Optional[User],
    method: VerificationMethodEnum,
    allow_overpayment: bool = False,
    note: Optional[str] = None,
) -> Payment:
    if payment.status not in (PaymentStatusEnum.PENDING, PaymentStatusEnum.FLAGGED):
        raise PaymentError(409, f"This payment is already {payment.status.value.lower()}.")

    if payment.purpose == FEE_PURPOSE and not allow_overpayment:
        student = db.get(Student, payment.student_id)
        fee = get_fee(db, student.class_id, payment.term_id)
        if fee is not None:
            after = verified_total(db, payment.student_id, payment.term_id) + money(payment.amount_paid)
            if after > fee:
                over = after - fee
                raise PaymentError(409, {
                    "code": "overpayment",
                    "message": f"Approving this payment would exceed the term fee by ₦{over:,.2f}.",
                })

    now = datetime.utcnow()
    payment.status = PaymentStatusEnum.VERIFIED
    payment.verification_method = method
    payment.verified_at = now
    payment.reviewed_at = now
    payment.reviewed_by_id = admin.id if admin else None
    payment.receipt_number = f"TTPS-RCP-{now:%Y%m%d}-{payment.id:04d}"
    if note:
        payment.admin_notes = note[:255]
    db.commit()
    return payment


def reject_payment(db: Session, payment: Payment, *, admin: Optional[User], reason: str) -> Payment:
    if payment.status not in (PaymentStatusEnum.PENDING, PaymentStatusEnum.FLAGGED):
        raise PaymentError(409, f"This payment is already {payment.status.value.lower()}.")
    now = datetime.utcnow()
    payment.status = PaymentStatusEnum.REJECTED
    payment.admin_notes = reason[:255]
    payment.reviewed_at = now
    payment.reviewed_by_id = admin.id if admin else None
    db.commit()
    return payment
