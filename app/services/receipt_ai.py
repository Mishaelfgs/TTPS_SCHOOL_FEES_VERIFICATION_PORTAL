"""Receipt gate: reads an uploaded image/PDF with OCR and decides accept / flag / block.

How it decides (no trained model is needed, and none is guessed at):
  * OCR turns the image into text.
  * The text is scored for things every payment confirmation has: an amount, a bank
    name, transaction words ("transfer", "successful", "beneficiary"...), a date and
    a reference / session ID.
  * BLOCK only when the text is readable but has none of the strong signals (a selfie,
    a meme, a blank page), or when nothing can be read at all.
  * Everything doubtful is ACCEPTED and FLAGGED for the bursar, never blocked, because
    OCR makes mistakes and a parent who is paying must not be locked out.
  * If the OCR engine is not installed or fails, the upload is accepted and flagged.

The reference typed by the parent is compared to the receipt tolerantly (OCR often turns
"GTB-REF-1092" into "GTB REF-1O92"), so a small misread never causes a block.
"""
import json
import logging
import os
import re
import time
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher
from pathlib import Path
from typing import List, Optional, Tuple

from app.config import settings

log = logging.getLogger("ttps.receipt_ai")

# ----------------------------------------------------------------- vocabulary
BANKS = [
    "gtbank", "gtb", "gtco", "guaranty trust", "zenith", "access bank", "uba", "united bank for africa",
    "first bank", "firstbank", "fbn", "fcmb", "first city monument", "fidelity", "sterling", "stanbic",
    "wema", "alat", "union bank", "polaris", "keystone", "opay", "palmpay", "kuda", "moniepoint",
    "providus", "ecobank", "heritage", "jaiz", "taj bank", "titan trust", "globus", "unity bank",
    "standard chartered", "citibank", "carbon", "fairmoney", "vfd", "paga", "flutterwave", "paystack",
    "nibss", "9psb", "rubies", "mintyn", "eyowo", "parallex", "premium trust", "lotus bank",
]
_BANK_RE = re.compile(r"\b(?:" + "|".join(re.escape(b) for b in BANKS) + r")\b", re.I)

TXN_WORDS = [
    "transfer", "successful", "transaction", "reference", "session", "beneficiary", "sender",
    "recipient", "debit", "credit", "credited", "debited", "narration", "receipt", "payment",
    "account", "status", "completed", "approved", "deposit", "teller", "naira", "amount", "remark",
    "nip", "ussd", "alert", "amt", "trf", "acct", "txn", "trx", "balance", "paid", "sent",
]
_WORD_RES = {w: re.compile(rf"\b{w}\b", re.I) for w in TXN_WORDS}

_AMT = r"\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d{3,}(?:\.\d{1,2})?|\d{1,2}\.\d{2}"
_RE_AMOUNT_CUR = re.compile(rf"(?:₦|#|\bNGN\b|\bN)\s?({_AMT})", re.I)
_RE_AMOUNT_PLAIN = re.compile(r"\b(\d{1,3}(?:,\d{3})+\.\d{2})\b")
_RE_DATE = re.compile(
    r"\b\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}\b|\b\d{4}[/\-.]\d{1,2}[/\-.]\d{1,2}\b"
    r"|\b\d{1,2}(?:st|nd|rd|th)?\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?,?\s+\d{2,4}\b"
    r"|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{2,4}\b",
    re.I,
)
_RE_ACCOUNT = re.compile(r"\b\d{10}\b")
_LABEL = re.compile(
    r"(?:reference(?:\s*(?:no|number|id))?|\bref\b\.?|session\s*id|transaction\s*(?:id|ref(?:erence)?|no\.?|number)"
    r"|\btrx\s*id|\btxn\s*id|\brrn\b|payment\s*ref(?:erence)?)",
    re.I,
)
_RE_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-_/]{4,39}")
_RE_LONG_DIGITS = re.compile(r"\b\d{18,35}\b")
_RE_MIXED = re.compile(r"\b(?=[A-Za-z0-9\-_/]{10,40}\b)(?=[A-Za-z0-9\-_/]*\d{6})(?=[A-Za-z0-9\-_/]*[A-Za-z])[A-Za-z0-9\-_/]+\b")
_RE_DATE_TOKEN = re.compile(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4}")

MESSAGES = {
    "not_receipt": "This doesn't look like a bank receipt or transfer alert. Please upload a clear screenshot or photo of your payment confirmation showing the amount, date and reference.",
    "unreadable": "We couldn't read any text in this image. Please upload a clear, well-lit screenshot or photo of the receipt.",
    "reference_format": "That bank reference doesn't look right. Copy the Session ID or reference exactly as it appears on your receipt.",
    "no_reference": "We couldn't find a reference or Session ID on this receipt. Please type it into the Bank Reference box.",
}


@dataclass
class Evaluation:
    verdict: str = "flag"                 # "accept" | "flag" | "block"
    score: Optional[float] = None         # 0..1, None when the image could not be read
    flags: List[str] = field(default_factory=list)
    block_code: Optional[str] = None
    block_message: Optional[str] = None
    amounts: List[Decimal] = field(default_factory=list)
    reference: Optional[str] = None       # best reference found on the receipt
    reference_labelled: bool = False      # found next to a "Reference"/"Session ID" label
    ocr_ok: bool = True

    @property
    def flags_json(self) -> Optional[str]:
        return json.dumps(self.flags) if self.flags else None


# ----------------------------------------------------------------- OCR
_ocr_cache: Tuple[float, bool, str] = (0.0, False, "")


def _configure_tesseract() -> None:
    import pytesseract

    cmd = settings.TESSERACT_CMD
    if not cmd and os.name == "nt":
        for candidate in (r"C:\Program Files\Tesseract-OCR\tesseract.exe",
                          r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"):
            if os.path.exists(candidate):
                cmd = candidate
                break
    if cmd:
        pytesseract.pytesseract.tesseract_cmd = cmd


def ocr_status(max_age: float = 60.0) -> Tuple[bool, str]:
    """(available, human message). Cached briefly so the status endpoint stays cheap."""
    global _ocr_cache
    checked, ok, msg = _ocr_cache
    if checked and time.monotonic() - checked < max_age:
        return ok, msg
    try:
        import pytesseract

        _configure_tesseract()
        version = pytesseract.get_tesseract_version()
        ok, msg = True, f"Tesseract {version} ready"
    except Exception as exc:
        ok, msg = False, ("Tesseract OCR is not installed or not found, so receipts cannot be checked. "
                          f"Install it, or set TESSERACT_CMD in .env. ({type(exc).__name__})")
    _ocr_cache = (time.monotonic(), ok, msg)
    return ok, msg


def _alnum_len(text: str) -> int:
    return sum(ch.isalnum() for ch in text)


def _ocr_image(path: Path) -> str:
    import pytesseract
    from PIL import Image, ImageOps, ImageStat

    _configure_tesseract()
    Image.MAX_IMAGE_PIXELS = 60_000_000
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA", "P"):                       # transparency -> white background
            im = im.convert("RGBA")
            bg = Image.new("RGBA", im.size, "white")
            bg.alpha_composite(im)
            im = bg
        im = im.convert("L")
        longest = max(im.size)
        if longest > 4000:                                       # keep OCR fast on huge photos
            ratio = 4000 / longest
            im = im.resize((int(im.width * ratio), int(im.height * ratio)), Image.LANCZOS)
        elif longest < 1000:                                     # small screenshots read badly
            ratio = min(3.0, 1400 / longest)
            im = im.resize((int(im.width * ratio), int(im.height * ratio)), Image.LANCZOS)
        if ImageStat.Stat(im).mean[0] < 110:                     # dark-mode banking apps
            im = ImageOps.invert(im)
        im = ImageOps.autocontrast(im)
        started = time.monotonic()
        text = pytesseract.image_to_string(im, timeout=15)
        if _alnum_len(text) < 30 and time.monotonic() - started < 6:   # sparse layouts: try another page mode
            alt = pytesseract.image_to_string(im, config="--psm 6", timeout=15)
            if _alnum_len(alt) > _alnum_len(text):
                text = alt
    return text


def _read_pdf(path: Path) -> str:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    return "\n".join((page.extract_text() or "") for page in reader.pages[:3])


def read_text(path: Path, mime: str) -> Tuple[str, bool]:
    """Returns (text, engine_worked)."""
    try:
        if mime == "application/pdf":
            return _read_pdf(path), True
        return _ocr_image(path), True
    except Exception as exc:
        log.warning("Receipt reading failed (%s): %s", type(exc).__name__, exc)
        return "", False


# ----------------------------------------------------------------- signals
def reference_key(value: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (value or "").upper())


def _to_decimal(raw: str) -> Optional[Decimal]:
    try:
        return Decimal(raw.replace(",", ""))
    except InvalidOperation:
        return None


def find_amounts(text: str) -> List[Decimal]:
    found: List[Decimal] = []
    for rx in (_RE_AMOUNT_CUR, _RE_AMOUNT_PLAIN):
        for m in rx.finditer(text):
            d = _to_decimal(m.group(1))
            if d is not None and d > 0 and d not in found:
                found.append(d)
    return found


def _qualifies(token: str) -> bool:
    digits = sum(c.isdigit() for c in token)
    return digits >= 5 and 6 <= len(token) <= 40 and not _RE_DATE_TOKEN.fullmatch(token)


def find_references(text: str) -> List[Tuple[str, bool]]:
    """Reference-like strings on the receipt as (value, labelled), best first."""
    out: List[Tuple[str, bool]] = []

    def add(value: str, labelled: bool) -> None:
        if value and reference_key(value) not in {reference_key(v) for v, _ in out}:
            out.append((value, labelled))

    for m in _LABEL.finditer(text):                              # next to "Reference", "Session ID"...
        for tok in _RE_TOKEN.findall(text[m.end(): m.end() + 90]):
            if _qualifies(tok):
                add(tok, True)
                break
    for m in _RE_LONG_DIGITS.finditer(text):                     # bare session IDs (18+ digits)
        add(m.group(0), False)
    for m in _RE_MIXED.finditer(text):                           # e.g. FT26279ABCDE, GTB-REF-109282910
        if _qualifies(m.group(0)):
            add(m.group(0), False)
    out.sort(key=lambda t: not t[1])
    return out


def reference_matches(typed: str, found: List[Tuple[str, bool]], text: str) -> bool:
    """Tolerant comparison of the typed reference with the receipt text."""
    kt = reference_key(typed)
    if len(kt) < 5:
        return False
    for value, _ in found:
        kc = reference_key(value)
        if kt in kc or (len(kc) >= 6 and kc in kt) or SequenceMatcher(None, kt, kc).ratio() >= 0.85:
            return True
    haystack = reference_key(text)[:4000]
    if kt in haystack:
        return True
    n = len(kt)
    for i in range(0, max(1, len(haystack) - n + 1)):            # sliding window: survives 1-2 misread characters
        if haystack[i] == kt[0] or haystack[min(i + n - 1, len(haystack) - 1)] == kt[-1]:
            if SequenceMatcher(None, kt, haystack[i:i + n]).ratio() >= 0.85:
                return True
    return False


def plausible_reference(value: str) -> bool:
    v = value.strip()
    k = reference_key(v)
    if not (6 <= len(k) <= 40) or len(v) > 60:
        return False
    if sum(c.isdigit() for c in k) < 4:
        return False
    if len(set(k)) <= 2 or k in {"123456", "1234567", "12345678", "123456789", "1234567890"}:
        return False
    return re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9\-_/. ]*[A-Za-z0-9]", v) is not None


# ----------------------------------------------------------------- decision
def evaluate(path: Path, mime: str, *, amount: Decimal, typed_reference: Optional[str]) -> Evaluation:
    """Never raises. Returns what to do with the upload and why."""
    try:
        return _evaluate(path, mime, amount, typed_reference)
    except Exception:  # a bug here must never lock parents out
        log.exception("Receipt evaluation crashed")
        return Evaluation(verdict="flag", flags=["The automatic receipt check could not run, so please check this one by eye."], ocr_ok=False)


def _evaluate(path: Path, mime: str, amount: Decimal, typed_reference: Optional[str]) -> Evaluation:
    ev = Evaluation()

    if typed_reference and not plausible_reference(typed_reference):
        return _block(ev, "reference_format")

    text, ok = read_text(path, mime)
    if not ok:
        ev.ocr_ok = False
        ev.flags.append("The receipt could not be read automatically, so please check it by eye.")
        return ev

    if mime == "application/pdf" and _alnum_len(text) < 12:
        ev.flags.append("This PDF has no readable text (it may be a scan), so please check it by eye.")
        return ev

    if _alnum_len(text) < 12:
        return _block(ev, "unreadable")

    amounts = find_amounts(text)
    refs = find_references(text)
    bank = bool(_BANK_RE.search(text))
    n_words = sum(1 for rx in _WORD_RES.values() if rx.search(text))
    has_date = bool(_RE_DATE.search(text))
    has_account = bool(_RE_ACCOUNT.search(text))

    raw = (2.0 if amounts else 0) + (1.5 if bank else 0) + (2.0 if n_words >= 3 else 1.0 if n_words else 0)
    raw += (1.0 if has_date else 0) + (1.5 if refs else 0) + (0.5 if has_account else 0)
    ev.score = round(min(1.0, raw / 6.0), 2)
    ev.amounts = amounts
    if refs:
        ev.reference, ev.reference_labelled = refs[0]

    no_strong_signal = not amounts and not bank and not refs and n_words <= 1
    if no_strong_signal:
        return _block(ev, "not_receipt")
    if ev.score < 0.5:
        ev.flags.append(f"Only a weak match to a bank receipt ({int(ev.score * 100)}%).")

    # ---- amount
    if amounts and not any(abs(a - amount) <= Decimal("0.01") for a in amounts):
        shown = ", ".join(f"₦{a:,.2f}" for a in amounts[:3])
        ev.flags.append(f"Amount entered (₦{amount:,.2f}) doesn't match the receipt (it shows {shown}).")
    elif not amounts:
        ev.flags.append("No amount could be read from the receipt.")

    # ---- reference
    if typed_reference:
        if refs or ev.score >= 0.5:
            if not reference_matches(typed_reference, refs, text):
                ev.flags.append(f"Reference typed ({typed_reference.strip()}) wasn't found on the receipt.")
        else:
            ev.flags.append("The reference typed couldn't be checked against the receipt.")
    elif refs:
        ev.flags.append(f"No reference typed; used {ev.reference} from the receipt.")
    elif ev.score >= 0.5:
        ev.flags.append("No reference was typed and none was found on the receipt.")
    else:
        return _block(ev, "no_reference")

    ev.verdict = "accept" if not ev.flags else "flag"
    return ev


def _block(ev: Evaluation, code: str) -> Evaluation:
    ev.verdict = "block"
    ev.block_code = code
    ev.block_message = MESSAGES[code]
    return ev
