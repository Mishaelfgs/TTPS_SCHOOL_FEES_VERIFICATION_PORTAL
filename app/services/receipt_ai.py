"""Receipt inspection (OCR + classifier). Soft warning only for now; the hard upload gate comes later."""
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from app.config import BASE_DIR

log = logging.getLogger("ttps.receipt_ai")
_model = None
_model_loaded = False


def _get_model():
    global _model, _model_loaded
    if not _model_loaded:
        _model_loaded = True
        try:
            import joblib

            _model = joblib.load(BASE_DIR / "receipt_classifier.pkl")
        except Exception as exc:
            log.warning("Receipt classifier unavailable: %s", exc)
    return _model


@dataclass
class Inspection:
    text: str = ""
    warning: Optional[str] = None


def inspect_image(path: Path) -> Inspection:
    """OCR an image and ask the classifier whether it looks like a bank receipt."""
    model = _get_model()
    if model is None:
        return Inspection()
    try:
        import pytesseract
        from PIL import Image

        with Image.open(path) as img:
            text = pytesseract.image_to_string(img)
        prediction = model.predict([text])[0]
        probability = max(model.predict_proba([text])[0])
        warning = None
        if prediction == 0 and probability > 0.55:
            warning = f"⚠️ AI Flagged: Suspicious upload (Confidence: {probability:.2f}). May not be a valid receipt."
        return Inspection(text=text, warning=warning)
    except Exception as exc:
        log.warning("Receipt inspection failed: %s", exc)
        return Inspection()
