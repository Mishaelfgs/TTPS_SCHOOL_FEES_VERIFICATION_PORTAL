import os
import re
from typing import Dict, Any, Optional
from PIL import Image

try:
    import pytesseract
    default_win_path = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    if os.path.exists(default_win_path):
        pytesseract.pytesseract.tesseract_cmd = default_win_path
    TESSERACT_AVAILABLE = True
except Exception:
    TESSERACT_AVAILABLE = False


def clean_currency_str(val_str: str) -> Optional[float]:
    try:
        cleaned = re.sub(r"[^\d.]", "", val_str)
        return float(cleaned) if cleaned else None
    except ValueError:
        return None


def extract_receipt_data(image_path: str) -> Dict[str, Any]:
    """Compatibility wrapper for admin routes expecting extract_receipt_data."""
    raw_text = ""
    if TESSERACT_AVAILABLE:
        try:
            image = Image.open(image_path)
            raw_text = pytesseract.image_to_string(image)
        except Exception as e:
            raw_text = f"OCR Error: {str(e)}"

    detected_amount = None
    detected_reference = None

    if raw_text:
        amount_match = re.search(r"(?:NGN|₦|N)?\s*([0-9]{1,3}(?:,[0-9]{3})*(?:\.[0-9]{2})?)", raw_text)
        if amount_match:
            try:
                clean_str = amount_match.group(1).replace(",", "")
                val = float(clean_str)
                if val >= 1000:
                    detected_amount = val
            except ValueError:
                pass

        ref_match = re.search(r"(?:Session ID|Ref(?:erence)?|Txn ID)[:\s]*([A-Za-z0-9\-_]{10,35})", raw_text, re.IGNORECASE)
        if ref_match:
            detected_reference = ref_match.group(1).strip()

    return {
        "raw_text": raw_text.strip() if raw_text else "No text extracted",
        "detected_amount": detected_amount,
        "detected_reference": detected_reference
    }


def parse_nigerian_receipt(image_path: str, claimed_amount: float) -> Dict[str, Any]:
    """Detailed heuristic parser for Nigerian bank transaction receipts."""
    raw_text = ""
    if TESSERACT_AVAILABLE:
        try:
            image = Image.open(image_path)
            raw_text = pytesseract.image_to_string(image)
        except Exception as e:
            raw_text = f"OCR Error: {str(e)}"

    detected_amounts = []
    amount_matches = re.findall(
        r"(?:NGN|₦|N)?\s*([0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]{2})?|[0-9]{4,}(?:\.[0-9]{2})?)",
        raw_text
    )
    for m in amount_matches:
        amt = clean_currency_str(m)
        if amt and amt >= 1000:
            detected_amounts.append(amt)

    ref_match = re.search(
        r"(?:Session ID|Txn ID|Transaction ID|Ref(?:erence)?|Reference No\.?)[:\s]*([A-Za-z0-9\-_]{10,35})",
        raw_text,
        re.IGNORECASE
    )
    detected_ref = ref_match.group(1).strip() if ref_match else None

    amount_match = any(abs(amt - claimed_amount) < 1.0 for amt in detected_amounts) if detected_amounts else None

    return {
        "raw_text": raw_text.strip(),
        "detected_amounts": detected_amounts,
        "best_amount_match": claimed_amount if amount_match else (detected_amounts[0] if detected_amounts else None),
        "detected_reference": detected_ref,
        "amount_verified": amount_match,
        "is_ocr_active": bool(TESSERACT_AVAILABLE and raw_text and not raw_text.startswith("OCR Error"))
    }