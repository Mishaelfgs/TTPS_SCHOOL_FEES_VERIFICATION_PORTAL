from pydantic import BaseModel
from decimal import Decimal
from typing import Optional, List
from datetime import datetime

# --- Admin Schemas ---
class AcademicTermCreate(BaseModel):
    session_year: str
    term_name: str
    is_active: bool = True

class ClassFeeCreate(BaseModel):
    name: str
    term_fee: Decimal

class BulkUploadSummary(BaseModel):
    total_rows: int
    successful_inserts: int
    skipped_duplicates: int
    errors: List[str]

# --- Auth Schemas ---
class LoginRequest(BaseModel):
    admission_number: str
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    student_name: str

# --- Payment & Balance Schemas ---
class PaymentHistoryItem(BaseModel):
    id: int
    amount_paid: Decimal
    proof_type: str
    status: str
    bank_reference: Optional[str] = None
    receipt_number: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True

class StudentBalanceSummary(BaseModel):
    admission_number: str
    full_name: str
    class_name: str
    current_term: str
    session_year: str
    total_term_fee: Decimal
    total_verified_paid: Decimal
    outstanding_balance: Decimal
    recent_payments: List[PaymentHistoryItem]