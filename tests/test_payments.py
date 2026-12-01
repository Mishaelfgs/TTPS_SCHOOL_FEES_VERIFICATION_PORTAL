from conftest import make_png, upload


def balance(client, headers):
    r = client.get("/parent/balance", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def test_upload_requires_login(client, school):
    assert client.post("/parent/upload-receipt", data={"amount": "1", "proof_type": "BANK_RECEIPT"},
                       files={"file": ("a.png", make_png(), "image/png")}).status_code == 401


def test_upload_rejects_non_receipt_file_types(client, parent_headers):
    r = client.post("/parent/upload-receipt", headers=parent_headers, data={"amount": "100", "proof_type": "BANK_RECEIPT"},
                    files={"file": ("evil.png", b"<?php echo 1; ?>", "image/png")})
    assert r.status_code == 400


def test_upload_rejects_oversize(client, parent_headers):
    big = make_png() + b"0" * (1024 * 1024 + 10)
    assert upload(client, parent_headers, png=big).status_code == 413


def test_upload_rejects_bad_amount(client, parent_headers):
    assert upload(client, parent_headers, amount="0").status_code == 422
    assert upload(client, parent_headers, amount="-5").status_code == 422


def test_duplicate_receipt_image_blocked(client, parent_headers):
    assert upload(client, parent_headers, amount="1000").status_code == 201
    assert upload(client, parent_headers, amount="1000").status_code == 409


def test_duplicate_reference_blocked_case_insensitive(client, parent_headers):
    assert upload(client, parent_headers, ref="GTB-REF-1", png=make_png((1, 2, 3))).status_code == 201
    assert upload(client, parent_headers, ref="gtb-ref-1", png=make_png((9, 9, 9))).status_code == 409


def test_others_requires_description(client, parent_headers):
    assert upload(client, parent_headers, purpose="OTHERS").status_code == 422
    assert upload(client, parent_headers, purpose="OTHERS", note="Excursion fee").status_code == 201


def test_invalid_purpose_rejected(client, parent_headers):
    assert upload(client, parent_headers, purpose="LOTTERY").status_code == 422


def test_non_fee_payment_does_not_touch_fee_balance(client, parent_headers, admin_headers):
    up = upload(client, parent_headers, amount="10000", purpose="UNIFORM", png=make_png((5, 5, 5)))
    assert up.status_code == 201
    pid = up.json()["payment_id"]
    assert client.post(f"/admin/payments/{pid}/verify", headers=admin_headers).status_code == 200
    b = balance(client, parent_headers)
    assert b["total_verified_paid"] == 0 and b["outstanding_balance"] == 75000
    assert b["recent_payments"][0]["purpose"] == "UNIFORM"


def test_fee_payment_reduces_balance_and_records_audit(client, parent_headers, admin_headers):
    pid = upload(client, parent_headers, amount="30000").json()["payment_id"]
    r = client.post(f"/admin/payments/{pid}/verify", headers=admin_headers)
    assert r.status_code == 200 and r.json()["receipt_number"].startswith("TTPS-RCP-")
    b = balance(client, parent_headers)
    assert b["total_verified_paid"] == 30000 and b["outstanding_balance"] == 45000 and b["fee_configured"]
    hist = client.get("/admin/payments/history", headers=admin_headers).json()
    assert hist[0]["verification_method"] == "MANUAL" and hist[0]["balance_after"] == 45000 and hist[0]["is_cleared"] is False


def test_cannot_verify_twice_or_after_reject(client, parent_headers, admin_headers):
    pid = upload(client, parent_headers, amount="1000").json()["payment_id"]
    assert client.post(f"/admin/payments/{pid}/verify", headers=admin_headers).status_code == 200
    assert client.post(f"/admin/payments/{pid}/verify", headers=admin_headers).status_code == 409
    pid2 = upload(client, parent_headers, amount="1000", png=make_png((7, 7, 7))).json()["payment_id"]
    assert client.post(f"/admin/payments/{pid2}/reject", json={"reason": "Blurry image"}, headers=admin_headers).status_code == 200
    assert client.post(f"/admin/payments/{pid2}/verify", headers=admin_headers).status_code == 409


def test_overpayment_needs_explicit_confirmation(client, parent_headers, admin_headers):
    pid = upload(client, parent_headers, amount="80000").json()["payment_id"]
    r = client.post(f"/admin/payments/{pid}/verify", headers=admin_headers)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "overpayment"
    assert client.post(f"/admin/payments/{pid}/verify?allow_overpayment=true", headers=admin_headers).status_code == 200


def test_reject_uses_json_body_and_shows_reason_to_parent(client, parent_headers, admin_headers):
    pid = upload(client, parent_headers, amount="500").json()["payment_id"]
    assert client.post(f"/admin/payments/{pid}/reject", headers=admin_headers).status_code == 422
    assert client.post(f"/admin/payments/{pid}/reject", json={"reason": "Wrong amount"}, headers=admin_headers).status_code == 200
    p = balance(client, parent_headers)["recent_payments"][0]
    assert p["status"] == "REJECTED" and p["admin_notes"] == "Wrong amount"


def test_pending_queue_shape_and_proof_download(client, parent_headers, admin_headers):
    png = make_png((10, 20, 30))
    upload(client, parent_headers, amount="5000", png=png)
    item = client.get("/admin/payments/pending", headers=admin_headers).json()[0]
    assert item["purpose"] == "SCHOOL_FEES" and item["outstanding_balance"] == 70000 and "admin_notes" in item
    proof = client.get(item["proof_url"], headers=admin_headers)
    assert proof.status_code == 200 and proof.headers["content-type"] == "image/png" and proof.content == png


def test_filters_by_purpose(client, parent_headers, admin_headers):
    upload(client, parent_headers, amount="1000", purpose="BOOKS", png=make_png((1, 1, 1)))
    upload(client, parent_headers, amount="2000", png=make_png((2, 2, 2)))
    assert len(client.get("/admin/payments/pending?purpose=BOOKS", headers=admin_headers).json()) == 1
    assert len(client.get("/admin/payments/history", headers=admin_headers).json()) == 2


def test_missing_fee_is_reported_not_guessed(client, admin_headers):
    client.post("/admin/students", headers=admin_headers, json={"admission_number": "X/1", "full_name": "No Fee", "class_name": "JSS 1", "parent_phone": "08011111111"})
    client.post("/parent/register", json={"admission_number": "X/1", "parent_phone": "08011111111", "password": "long-enough-1"})
    tok = client.post("/parent/login", json={"admission_number": "X/1", "password": "long-enough-1"}).json()["access_token"]
    b = client.get("/parent/balance", headers={"Authorization": f"Bearer {tok}"}).json()
    assert b["fee_configured"] is False and b["total_term_fee"] == 0


def test_new_upload_creates_bursar_notification(client, parent_headers):
    upload(client, parent_headers, amount="1500", purpose="SPORTSWEAR")
    from app.database import SessionLocal
    from app.models import Notification
    db = SessionLocal()
    n = db.query(Notification).one()
    db.close()
    assert n.kind == "NEW_PAYMENT" and "Sportswear" in n.message and not n.is_read


def test_bulk_student_upload(client, admin_headers):
    csv_data = ("admission_number,full_name,class_name,parent_phone,parent_email\n"
                "A/1,Chidera Okonjo,Basic 1,08012345678,p@x.com\n"
                "A/1,Dup Person,Basic 1,08012345678,\n"
                ",Missing Number,Basic 1,0801,\n")
    r = client.post("/admin/students/bulk", headers=admin_headers, files={"file": ("s.csv", csv_data.encode(), "text/csv")})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["successful_inserts"] == 1 and j["skipped_duplicates"] == 1 and len(j["errors"]) == 1
    assert client.post("/admin/students/bulk", headers=admin_headers, files={"file": ("s.csv", b"a,b\n1,2\n", "text/csv")}).status_code == 400


def test_classes_and_fee_management(client, admin_headers):
    assert client.post("/admin/classes", json={"name": "JSS 1"}, headers=admin_headers).status_code == 201
    assert client.post("/admin/classes", json={"name": "jss 1"}, headers=admin_headers).status_code == 409
    client.post("/admin/students", headers=admin_headers, json={"admission_number": "C/1", "full_name": "Kemi Bello", "class_name": "JSS 1", "parent_phone": "08011112222"})
    classes = client.get("/admin/classes", headers=admin_headers).json()
    assert classes == [{"id": classes[0]["id"], "name": "JSS 1", "student_count": 1}]

    assert client.put("/admin/fees", json={"class_name": "JSS 1", "amount": 90000}, headers=admin_headers).status_code == 200
    assert client.put("/admin/fees", json={"class_name": "JSS 1", "amount": 95000}, headers=admin_headers).status_code == 200   # update, not duplicate
    fees = client.get("/admin/fees", headers=admin_headers).json()
    assert len(fees) == 1 and fees[0]["amount"] == 95000 and fees[0]["purpose"] == "SCHOOL_FEES"
    assert client.delete(f"/admin/fees/{fees[0]['id']}", headers=admin_headers).status_code == 200
    assert client.get("/admin/fees", headers=admin_headers).json() == []
    assert client.delete("/admin/fees/99999", headers=admin_headers).status_code == 404


def test_term_switching(client, admin_headers):
    assert client.post("/admin/terms", json={"session_year": "2026/2027", "term_name": "Second Term", "is_active": True}, headers=admin_headers).status_code == 201
    terms = client.get("/admin/terms", headers=admin_headers).json()
    assert [t["term_name"] for t in terms if t["is_active"]] == ["Second Term"]
    first = next(t for t in terms if t["term_name"] == "First Term")
    assert client.post(f"/admin/terms/{first['id']}/activate", headers=admin_headers).status_code == 200
    assert [t["term_name"] for t in client.get("/admin/terms", headers=admin_headers).json() if t["is_active"]] == ["First Term"]
    assert client.post("/admin/terms", json={"session_year": "2026/2027", "term_name": "Second Term"}, headers=admin_headers).status_code == 409
