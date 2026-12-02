"""Checks that receipt checking can work on this computer.   Run:  python check_ocr.py"""
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OK, BAD = "  [OK]   ", "  [PROBLEM] "
problems = 0


def say(ok, text):
    global problems
    problems += 0 if ok else 1
    print((OK if ok else BAD) + text)


def read_env():
    p = HERE / ".env"
    if not p.exists():
        return None, {}
    raw = p.read_bytes()
    utf16 = raw[:2] in (b"\xff\xfe", b"\xfe\xff")
    text = raw.decode("utf-16" if utf16 else "utf-8-sig", errors="ignore")
    vals = {}
    for line in text.splitlines():
        m = re.match(r"\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$", line)
        if m:
            vals[m.group(1)] = m.group(2).strip().strip('"').strip("'")
    return ("utf16" if utf16 else "ok"), vals


print("\n1. Your project files")
main_py = (HERE / "app" / "main.py").read_text(encoding="utf-8", errors="ignore") if (HERE / "app" / "main.py").exists() else ""
gate_py = HERE / "app" / "services" / "receipt_ai.py"
gate_text = gate_py.read_text(encoding="utf-8", errors="ignore") if gate_py.exists() else ""
say("def evaluate" in gate_text, "app/services/receipt_ai.py has the receipt gate" if "def evaluate" in gate_text
    else "app/services/receipt_ai.py is missing or is the OLD version. Copy the newest zip over your project (Replace all).")
say("ocr_status" in main_py, "app/main.py is the new version (prints the 'Receipt gate' line at startup)" if "ocr_status" in main_py
    else "app/main.py is the OLD version, so it can't print the gate status. Copy the newest zip over your project.")

print("\n2. Your .env file")
state, env = read_env()
if state is None:
    say(False, ".env not found next to this script.")
else:
    say(state == "ok", ".env is readable" if state == "ok" else ".env is saved as UTF-16 (PowerShell did this). Re-save it as UTF-8 in Notepad: File > Save As > Encoding: UTF-8.")
    say("JWT_SECRET_KEY" in env, "JWT_SECRET_KEY is set" if "JWT_SECRET_KEY" in env else "JWT_SECRET_KEY is missing")
    cmd = env.get("TESSERACT_CMD")
    if cmd:
        say(Path(cmd).exists(), f"TESSERACT_CMD points to a real file: {cmd}" if Path(cmd).exists()
            else f"TESSERACT_CMD is set to {cmd} but that file does not exist. Fix the path, or delete the line.")

print("\n3. Tesseract OCR program")
try:
    import pytesseract
    from PIL import Image, ImageDraw, ImageFont
except ImportError as exc:
    say(False, f"Python package missing ({exc.name}). Run: pip install -r requirements.txt")
    sys.exit(1)

path = env.get("TESSERACT_CMD") if (env.get("TESSERACT_CMD") and Path(env.get("TESSERACT_CMD")).exists()) else None
if not path and os.name == "nt":
    for c in (r"C:\Program Files\Tesseract-OCR\tesseract.exe", r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"):
        if Path(c).exists():
            path = c
            break
if path:
    pytesseract.pytesseract.tesseract_cmd = path
try:
    version = pytesseract.get_tesseract_version()
    say(True, f"Tesseract {version} found" + (f" at {path}" if path else " on PATH"))
except Exception:
    say(False, "Tesseract is not installed, or not where we looked. Install it from github.com/UB-Mannheim/tesseract/wiki "
               "(keep the default folder), or put its full path in .env as TESSERACT_CMD=...")
    print("\nResult: receipt checking will NOT work yet.")
    sys.exit(1)

print("\n4. Reading a test image")
img = Image.new("RGB", (700, 200), "white")
d = ImageDraw.Draw(img)
try:
    f = ImageFont.truetype("arial.ttf", 32)
except Exception:
    f = ImageFont.load_default(size=32)
d.text((20, 40), "Transfer Successful", fill="black", font=f)
d.text((20, 100), "Amount NGN 30,000.00", fill="black", font=f)
text = pytesseract.image_to_string(img)
say("30,000" in text and "ransfer" in text, f"Read the test image correctly: {text.strip()!r}" if "30,000" in text
    else f"Tesseract ran but misread the test image: {text.strip()!r}")

print("\nResult:", "everything needed for receipt checking is in place." if not problems else f"{problems} problem(s) above to fix.")
