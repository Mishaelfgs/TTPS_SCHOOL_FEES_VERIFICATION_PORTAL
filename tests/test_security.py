import pytest

ADMIN_ROUTES = [
    ("get", "/admin/payments/pending"), ("get", "/admin/payments/history"),
    ("get", "/admin/payments/1/proof"), ("post", "/admin/payments/1/verify"),
    ("post", "/admin/payments/1/reject"), ("get", "/admin/students"), ("post", "/admin/students"),
    ("post", "/admin/students/bulk"), ("get", "/admin/terms"), ("post", "/admin/terms"),
    ("get", "/admin/fees"), ("put", "/admin/fees"), ("delete", "/admin/fees/1"),
    ("get", "/admin/classes"), ("post", "/admin/classes"), ("post", "/admin/terms/1/activate"),
]


@pytest.mark.parametrize("method,path", ADMIN_ROUTES)
def test_admin_routes_reject_anonymous(client, method, path):
    assert getattr(client, method)(path).status_code == 401


@pytest.mark.parametrize("method,path", ADMIN_ROUTES)
def test_admin_routes_reject_parent_token(client, parent_headers, method, path):
    assert getattr(client, method)(path, headers=parent_headers).status_code == 403


def test_garbage_and_forged_tokens_rejected(client):
    assert client.get("/admin/payments/pending", headers={"Authorization": "Bearer abc.def.ghi"}).status_code == 401


def test_parent_routes_reject_admin_token(client, admin_headers):
    assert client.get("/parent/balance", headers=admin_headers).status_code == 403


def test_uploads_are_not_publicly_served(client):
    assert client.get("/uploads/receipts/anything.png").status_code == 404


def test_register_never_overwrites_existing_account(client, school):
    body = {"admission_number": "DEMO/001", "parent_phone": "08012345678", "password": "first-password"}
    assert client.post("/parent/register", json=body).status_code == 201
    r = client.post("/parent/register", json={**body, "password": "attacker-password"})
    assert r.status_code == 409
    assert client.post("/parent/login", json={"admission_number": "DEMO/001", "password": "first-password"}).status_code == 200
    assert client.post("/parent/login", json={"admission_number": "DEMO/001", "password": "attacker-password"}).status_code == 401


def test_register_needs_matching_phone_and_known_student(client, school):
    wrong_phone = client.post("/parent/register", json={"admission_number": "DEMO/001", "parent_phone": "08099999999", "password": "long-enough-1"})
    unknown = client.post("/parent/register", json={"admission_number": "NOPE/9", "parent_phone": "08012345678", "password": "long-enough-1"})
    assert wrong_phone.status_code == unknown.status_code == 400
    assert wrong_phone.json()["detail"] == unknown.json()["detail"]  # no way to tell which was wrong


def test_register_requires_8_char_password(client, school):
    r = client.post("/parent/register", json={"admission_number": "DEMO/001", "parent_phone": "08012345678", "password": "short"})
    assert r.status_code == 422


def test_login_is_throttled(client, parent_headers):
    for _ in range(5):
        assert client.post("/parent/login", json={"admission_number": "DEMO/001", "password": "wrong-pass"}).status_code == 401
    assert client.post("/parent/login", json={"admission_number": "DEMO/001", "password": "parent-pass-1"}).status_code == 429


def test_admin_login_is_throttled(client):
    for _ in range(5):
        assert client.post("/admin/login", json={"username": "admin", "password": "nope"}).status_code == 401
    assert client.post("/admin/login", json={"username": "admin", "password": "Admin-pass-123"}).status_code == 429


def test_legacy_and_plaintext_hashes(client):
    from app.routers.auth import verify_password, needs_rehash, get_password_hash
    import hashlib
    legacy = "abc123$" + hashlib.pbkdf2_hmac("sha256", b"pw", b"abc123", 100000).hex()
    assert verify_password("pw", legacy) and needs_rehash(legacy)
    assert not verify_password("plain", "plain")          # plaintext fallback is gone
    assert not needs_rehash(get_password_hash("pw"))
