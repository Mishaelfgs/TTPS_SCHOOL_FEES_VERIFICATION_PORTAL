import os
import sys
import tempfile
from pathlib import Path

# Configure the app BEFORE it is imported: temp DB + temp uploads, known secrets.
_TMP = Path(tempfile.mkdtemp(prefix="ttps-tests-"))
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP / 'test.db'}"
os.environ["JWT_SECRET_KEY"] = "test-secret-key-test-secret-key-1234567890"
os.environ["DEFAULT_ADMIN_PASSWORD"] = "Admin-pass-123"
os.environ["UPLOADS_ROOT"] = str(_TMP / "uploads")
os.environ["MAX_UPLOAD_MB"] = "1"
os.environ["SEED_DEMO_DATA"] = "false"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import io  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import (  # noqa: E402
    AcademicTerm, FeeSchedule, Notification, Payment, PaymentPurposeEnum, SchoolClass, Student, User,
)
from app.security import login_throttle, register_throttle  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def clean_db(client):
    """Fresh students/payments each test; keep the seeded term + admin."""
    login_throttle.clear_all()
    register_throttle.clear_all()
    db = SessionLocal()
    for model in (Notification, Payment, FeeSchedule):
        db.query(model).delete()
    db.query(User).filter(User.role != "ADMIN").delete()
    db.query(Student).delete()
    db.query(SchoolClass).delete()
    db.commit()
    db.close()
    yield


def make_png(color=(255, 255, 255), size=(60, 40)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "PNG")
    return buf.getvalue()


@pytest.fixture
def admin_headers(client):
    r = client.post("/admin/login", json={"username": "admin", "password": "Admin-pass-123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def school(client, admin_headers):
    """Primary 1 fee of 75,000 this term and one student, DEMO/001 (phone 08012345678)."""
    assert client.put("/admin/fees", json={"class_name": "Primary 1", "amount": 75000}, headers=admin_headers).status_code == 200
    r = client.post("/admin/students", headers=admin_headers, json={
        "admission_number": "DEMO/001", "full_name": "Ada Obi", "class_name": "Primary 1", "parent_phone": "08012345678"})
    assert r.status_code == 201, r.text


@pytest.fixture
def parent_headers(client, school):
    r = client.post("/parent/register", json={"admission_number": "DEMO/001", "parent_phone": "+2348012345678", "password": "parent-pass-1"})
    assert r.status_code == 201, r.text
    r = client.post("/parent/login", json={"admission_number": "demo/001", "password": "parent-pass-1"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def upload(client, headers, amount="75000", purpose=None, note=None, ref=None, png=None, filename="r.png"):
    data = {"amount": amount, "proof_type": "BANK_RECEIPT"}
    if purpose: data["purpose"] = purpose
    if note: data["purpose_note"] = note
    if ref: data["bank_reference"] = ref
    files = {"file": (filename, png if png is not None else make_png(), "image/png")}
    return client.post("/parent/upload-receipt", data=data, files=files, headers=headers)
