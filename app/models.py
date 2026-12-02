from datetime import datetime
from decimal import Decimal
from typing import Optional, List
import enum

from sqlalchemy import (
    Float,
    Text,
    String,
    Numeric,
    Boolean,
    DateTime,
    ForeignKey,
    Enum as SAEnum,
    UniqueConstraint,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    mapped_column,
    relationship,
)


class Base(DeclarativeBase):
    pass


class RoleEnum(str, enum.Enum):
    ADMIN = "ADMIN"
    BURSAR = "BURSAR"
    PARENT = "PARENT"


class PaymentStatusEnum(str, enum.Enum):
    PENDING = "PENDING"
    VERIFIED = "VERIFIED"
    FLAGGED = "FLAGGED"
    REJECTED = "REJECTED"


class ProofTypeEnum(str, enum.Enum):
    BANK_RECEIPT = "BANK_RECEIPT"
    SMS_SCREENSHOT = "SMS_SCREENSHOT"
    UNKNOWN = "UNKNOWN"


class PaymentPurposeEnum(str, enum.Enum):
    SCHOOL_FEES = "SCHOOL_FEES"
    BOOKS = "BOOKS"
    UNIFORM = "UNIFORM"
    SPORTSWEAR = "SPORTSWEAR"
    OTHERS = "OTHERS"


class VerificationMethodEnum(str, enum.Enum):
    MANUAL = "MANUAL"  # approved by a bursar/admin
    GMAIL = "GMAIL"    # matched against a bank alert email


def _enum_col(enum_cls):
    """Portable enum column: stored as VARCHAR on SQLite and Postgres alike."""
    return SAEnum(enum_cls, native_enum=False, length=20)


class AcademicTerm(Base):
    __tablename__ = "academic_terms"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    session_year: Mapped[str] = mapped_column(String(20), nullable=False)
    term_name: Mapped[str] = mapped_column(String(20), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    payments: Mapped[List["Payment"]] = relationship(back_populates="term")

    __table_args__ = (
        UniqueConstraint("session_year", "term_name", name="uq_session_term"),
    )


class SchoolClass(Base):
    __tablename__ = "classes"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    students: Mapped[List["Student"]] = relationship(back_populates="school_class")
    fees: Mapped[List["FeeSchedule"]] = relationship(back_populates="school_class", cascade="all, delete-orphan")


class Student(Base):
    __tablename__ = "students"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    admission_number: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(100), nullable=False)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="RESTRICT"), nullable=False)
    parent_phone: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    parent_email: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    school_class: Mapped["SchoolClass"] = relationship(back_populates="students")
    payments: Mapped[List["Payment"]] = relationship(back_populates="student", cascade="all, delete-orphan")
    user: Mapped[Optional["User"]] = relationship(back_populates="student", uselist=False)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    identifier: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[RoleEnum] = mapped_column(SAEnum(RoleEnum), default=RoleEnum.PARENT, nullable=False)
    student_id: Mapped[Optional[int]] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    student: Mapped[Optional["Student"]] = relationship(back_populates="user")


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), nullable=False)
    term_id: Mapped[int] = mapped_column(ForeignKey("academic_terms.id", ondelete="RESTRICT"), nullable=False)
    amount_paid: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    proof_file_url: Mapped[str] = mapped_column(String(500), nullable=False)
    proof_type: Mapped[ProofTypeEnum] = mapped_column(SAEnum(ProofTypeEnum), default=ProofTypeEnum.UNKNOWN)
    status: Mapped[PaymentStatusEnum] = mapped_column(SAEnum(PaymentStatusEnum), default=PaymentStatusEnum.PENDING, index=True)
    bank_reference: Mapped[Optional[str]] = mapped_column(String(100), unique=True, index=True, nullable=True)
    receipt_number: Mapped[Optional[str]] = mapped_column(String(50), unique=True, index=True, nullable=True)
    receipt_pdf_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    admin_notes: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # What the payment is for (school fees, books, uniform, ...)
    purpose: Mapped[PaymentPurposeEnum] = mapped_column(
        _enum_col(PaymentPurposeEnum),
        default=PaymentPurposeEnum.SCHOOL_FEES,
        server_default=PaymentPurposeEnum.SCHOOL_FEES.value,
        nullable=False,
        index=True,
    )
    purpose_note: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Audit trail: who decided, when and how
    verification_method: Mapped[Optional[VerificationMethodEnum]] = mapped_column(
        _enum_col(VerificationMethodEnum), nullable=True
    )
    reviewed_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # SHA-256 of the uploaded file, used to catch the same receipt being re-submitted
    file_hash: Mapped[Optional[str]] = mapped_column(String(64), index=True, nullable=True)

    # Receipt check (OCR): how receipt-like the upload looked, what was read from it, and why it was flagged
    receipt_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    ocr_amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    ocr_reference: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    reference_key: Mapped[Optional[str]] = mapped_column(String(64), index=True, nullable=True)  # normalised reference
    ai_flags: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON list of plain-English flags

    student: Mapped["Student"] = relationship(back_populates="payments")
    term: Mapped["AcademicTerm"] = relationship(back_populates="payments")


class FeeSchedule(Base):
    """Amount due for one purpose, for one class, in one term (set with the bursar)."""

    __tablename__ = "fee_schedule"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), nullable=False, index=True)
    term_id: Mapped[int] = mapped_column(ForeignKey("academic_terms.id", ondelete="CASCADE"), nullable=False, index=True)
    purpose: Mapped[PaymentPurposeEnum] = mapped_column(_enum_col(PaymentPurposeEnum), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    school_class: Mapped["SchoolClass"] = relationship(back_populates="fees")
    term: Mapped["AcademicTerm"] = relationship()

    __table_args__ = (
        UniqueConstraint("class_id", "term_id", "purpose", name="uq_fee_class_term_purpose"),
    )


class BankAlert(Base):
    """A credit alert parsed from the school's bank emails (used by Gmail reconciliation)."""

    __tablename__ = "bank_alerts"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    gmail_message_id: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    sender: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    reference: Mapped[Optional[str]] = mapped_column(String(100), index=True, nullable=True)
    narration: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    received_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    matched_payment_id: Mapped[Optional[int]] = mapped_column(ForeignKey("payments.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Notification(Base):
    """Events shown to the bursar (new payment, flagged upload, auto-verified, ...)."""

    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    message: Mapped[str] = mapped_column(String(255), nullable=False)
    payment_id: Mapped[Optional[int]] = mapped_column(ForeignKey("payments.id", ondelete="CASCADE"), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)