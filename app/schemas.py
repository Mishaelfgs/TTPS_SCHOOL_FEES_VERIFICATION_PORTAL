from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, Field

from app.models import PaymentPurposeEnum


# --- Auth ---
class AdminLoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=128)


class ParentLoginRequest(BaseModel):
    admission_number: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=128)


class ParentRegisterRequest(BaseModel):
    admission_number: str = Field(min_length=1, max_length=50)
    parent_phone: str = Field(min_length=7, max_length=20)
    password: str = Field(min_length=8, max_length=128)


# --- Admin ---
class RejectRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=255)


class AcademicTermCreate(BaseModel):
    session_year: str = Field(min_length=4, max_length=20)
    term_name: str = Field(min_length=3, max_length=20)
    is_active: bool = True


class StudentCreate(BaseModel):
    admission_number: str = Field(min_length=1, max_length=50)
    full_name: str = Field(min_length=2, max_length=100)
    class_name: str = Field(min_length=1, max_length=50)
    parent_phone: str = Field(min_length=7, max_length=20)
    parent_email: Optional[str] = Field(default=None, max_length=100)


class ClassCreate(BaseModel):
    name: str = Field(min_length=1, max_length=50)


class FeeUpsert(BaseModel):
    class_name: str = Field(min_length=1, max_length=50)
    term_id: Optional[int] = None  # defaults to the active term
    purpose: PaymentPurposeEnum = PaymentPurposeEnum.SCHOOL_FEES
    amount: Decimal = Field(ge=0, le=Decimal("50000000"))


class BulkUploadSummary(BaseModel):
    total_rows: int
    successful_inserts: int
    skipped_duplicates: int
    errors: List[str]
