"""
DraftSetu — Jantri PDF Upload Authentication & Authorization Test Suite
========================================================================
Comprehensive verification for:
Case 1: Logged-in admin uploads valid PDF -> success (HTTP 200)
Case 2: Unauthenticated user uploads PDF -> HTTP 401 Unauthorized
Case 3: Normal customer (non-admin) uploads PDF -> HTTP 403 Forbidden
Case 4: Expired admin token -> HTTP 401 Unauthorized
Case 5: Admin uploads duplicate PDF -> HTTP 409 Conflict (and force_duplicate bypass)
Case 6: Admin uploads large/multi-page PDF -> correct page count and hash handling
"""

import os
import io
import time
import hashlib
from datetime import timedelta
import pytest
from fastapi.testclient import TestClient
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from backend.main import app
from backend import database, models
from backend.services.auth_service import create_access_token, get_password_hash

client = TestClient(app)

TEST_ADMIN_USER = "test_jantri_admin"
TEST_CUSTOMER_USER = "test_jantri_customer"


def generate_pdf_bytes(num_pages: int = 2, marker: str = "AuthTest") -> bytes:
    """Generates valid PDF in memory with unique content marker."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    for p in range(1, num_pages + 1):
        c.drawString(72, 750, f"DraftSetu Jantri Test PDF - {marker}")
        c.drawString(72, 730, f"Page {p} of {num_pages}")
        c.drawString(72, 710, "જિલ્લો: ગાંધીનગર | તાલુકો: દહેગામ")
        c.drawString(72, 690, f"ગામ: રખિયાલ_{p}")
        c.showPage()
    c.save()
    buf.seek(0)
    return buf.getvalue()


@pytest.fixture(scope="module", autouse=True)
def setup_test_users():
    """Ensure dedicated admin and non-admin test users exist."""
    db = database.SessionLocal()
    try:
        # 1. Admin user
        admin = db.query(models.User).filter_by(username=TEST_ADMIN_USER).first()
        if not admin:
            admin = models.User(
                username=TEST_ADMIN_USER,
                email="admin_jantri@draftsetu.com",
                password_hash=get_password_hash("AdminPass123!"),
                is_admin=True,
                is_active=True
            )
            db.add(admin)
        else:
            admin.is_admin = True
            admin.is_active = True

        # 2. Customer user (non-admin)
        customer = db.query(models.User).filter_by(username=TEST_CUSTOMER_USER).first()
        if not customer:
            customer = models.User(
                username=TEST_CUSTOMER_USER,
                email="customer_jantri@draftsetu.com",
                password_hash=get_password_hash("CustomerPass123!"),
                is_admin=False,
                is_active=True
            )
            db.add(customer)
        else:
            customer.is_admin = False
            customer.is_active = True

        db.commit()
    finally:
        db.close()


class TestJantriUploadAuthentication:

    # ─── CASE 1: LOGGED-IN ADMIN UPLOADS VALID PDF -> HTTP 200 ─────────────
    def test_case_1_admin_upload_valid_pdf_success(self):
        """Case 1: An authenticated admin uploads a valid PDF and receives 200 OK."""
        token = create_access_token(data={"sub": TEST_ADMIN_USER})
        headers = {"Authorization": f"Bearer {token}"}

        pdf_bytes = generate_pdf_bytes(num_pages=3, marker=f"AdminSuccess_{time.time()}")
        files = {
            "file": ("test_gandhinagar_jantri.pdf", pdf_bytes, "application/pdf")
        }
        data = {
            "title": "ગાંધીનગર ખેતી વિષયક જંત્રી",
            "auto_scan": "false"  # avoid triggering long background OCR in synchronous test
        }

        res = client.post("/api/admin/jantri/upload", headers=headers, files=files, data=data)
        assert res.status_code == 200, f"Expected 200, got {res.status_code}: {res.text}"

        body = res.json()
        assert body["total_pages"] == 3
        assert "document_id" in body
        assert body["scan_status"] in ("PENDING", "IN_PROGRESS", "COMPLETED")
        assert body["file_hash"] == hashlib.sha256(pdf_bytes).hexdigest()

    def test_case_1b_admin_upload_via_cookie_fallback(self):
        """Case 1b: Authenticated admin upload via cookie fallback."""
        token = create_access_token(data={"sub": TEST_ADMIN_USER})
        cookies = {"access_token": token}

        pdf_bytes = generate_pdf_bytes(num_pages=2, marker=f"CookieSuccess_{time.time()}")
        files = {
            "file": ("test_cookie_jantri.pdf", pdf_bytes, "application/pdf")
        }
        data = {"title": "કૂકી ટેસ્ટ જંત્રી", "auto_scan": "false"}

        res = client.post("/api/admin/jantri/upload", cookies=cookies, files=files, data=data)
        assert res.status_code == 200, f"Expected 200, got {res.status_code}: {res.text}"
        assert res.json()["total_pages"] == 2

    # ─── CASE 2: UNAUTHENTICATED USER UPLOADS PDF -> HTTP 401 ───────────────
    def test_case_2_unauthenticated_user_upload_returns_401(self):
        """Case 2: An unauthenticated request without token receives HTTP 401."""
        pdf_bytes = generate_pdf_bytes(num_pages=2, marker=f"Unauth_{time.time()}")
        files = {
            "file": ("test_unauth.pdf", pdf_bytes, "application/pdf")
        }

        res = client.post("/api/admin/jantri/upload", files=files)
        assert res.status_code == 401, f"Expected 401, got {res.status_code}: {res.text}"
        detail = res.json().get("detail", "")
        assert "authenticated" in detail.lower() or "not authenticated" in detail.lower()

    # ─── CASE 3: NORMAL CUSTOMER UPLOADS PDF -> HTTP 403 ───────────────────
    def test_case_3_customer_user_upload_returns_403(self):
        """Case 3: A valid customer account (non-admin) receives HTTP 403 Forbidden."""
        token = create_access_token(data={"sub": TEST_CUSTOMER_USER})
        headers = {"Authorization": f"Bearer {token}"}

        pdf_bytes = generate_pdf_bytes(num_pages=2, marker=f"CustomerBlocked_{time.time()}")
        files = {
            "file": ("test_customer.pdf", pdf_bytes, "application/pdf")
        }

        res = client.post("/api/admin/jantri/upload", headers=headers, files=files)
        assert res.status_code == 403, f"Expected 403, got {res.status_code}: {res.text}"
        detail = res.json().get("detail", "")
        assert "admin" in detail.lower()

    # ─── CASE 4: EXPIRED TOKEN -> HTTP 401 ──────────────────────────────────
    def test_case_4_expired_token_returns_401(self):
        """Case 4: A token expired in the past returns HTTP 401 Unauthorized."""
        expired_token = create_access_token(
            data={"sub": TEST_ADMIN_USER},
            expires_delta=timedelta(minutes=-30)  # expired 30 minutes ago
        )
        headers = {"Authorization": f"Bearer {expired_token}"}

        pdf_bytes = generate_pdf_bytes(num_pages=2, marker=f"Expired_{time.time()}")
        files = {
            "file": ("test_expired.pdf", pdf_bytes, "application/pdf")
        }

        res = client.post("/api/admin/jantri/upload", headers=headers, files=files)
        assert res.status_code == 401, f"Expected 401, got {res.status_code}: {res.text}"
        detail = res.json().get("detail", "")
        assert "expired" in detail.lower() or "invalid" in detail.lower()

    # ─── CASE 5: DUPLICATE PDF UPLOAD -> HTTP 409 ───────────────────────────
    def test_case_5_duplicate_pdf_upload_returns_409(self):
        """Case 5: Duplicate PDF with same SHA-256 hash returns HTTP 409 Conflict."""
        token = create_access_token(data={"sub": TEST_ADMIN_USER})
        headers = {"Authorization": f"Bearer {token}"}

        # Step 5a: First upload succeeds
        pdf_bytes = generate_pdf_bytes(num_pages=2, marker=f"DuplicateTest_{time.time()}")
        files = {
            "file": ("test_duplicate.pdf", pdf_bytes, "application/pdf")
        }
        res1 = client.post("/api/admin/jantri/upload", headers=headers, files=files, data={"auto_scan": "false"})
        assert res1.status_code == 200

        # Step 5b: Second upload of identical bytes without force_duplicate -> 409
        files2 = {
            "file": ("test_duplicate_copy.pdf", pdf_bytes, "application/pdf")
        }
        res2 = client.post("/api/admin/jantri/upload", headers=headers, files=files2, data={"auto_scan": "false"})
        assert res2.status_code == 409, f"Expected 409 Conflict, got {res2.status_code}: {res2.text}"
        detail2 = res2.json().get("detail", "")
        assert "પહેલેથી જ અપલોડ" in detail2 or "ડુપ્લિકેટ" in detail2

        # Step 5c: Upload with force_duplicate=true -> succeeds 200
        files3 = {
            "file": ("test_duplicate_forced.pdf", pdf_bytes, "application/pdf")
        }
        res3 = client.post(
            "/api/admin/jantri/upload",
            headers=headers,
            files=files3,
            data={"auto_scan": "false", "force_duplicate": "true"}
        )
        assert res3.status_code == 200, f"Expected 200 with force_duplicate, got {res3.status_code}: {res3.text}"

    # ─── CASE 6: LARGE MULTI-PAGE PDF UPLOAD -> CORRECT HANDLING ────────────
    def test_case_6_large_multipage_pdf_upload_success(self):
        """Case 6: Large/multi-page PDF is safely stored with correct page count & metadata."""
        token = create_access_token(data={"sub": TEST_ADMIN_USER})
        headers = {"Authorization": f"Bearer {token}"}

        num_pages = 25
        pdf_bytes = generate_pdf_bytes(num_pages=num_pages, marker=f"LargePDF_{time.time()}")
        files = {
            "file": ("large_rajkot_jantri_25p.pdf", pdf_bytes, "application/pdf")
        }
        data = {
            "title": "રાજકોટ બિનખેતી જંત્રી 25 પાના ટેસ્ટ",
            "auto_scan": "false"
        }

        res = client.post("/api/admin/jantri/upload", headers=headers, files=files, data=data)
        assert res.status_code == 200, f"Expected 200, got {res.status_code}: {res.text}"

        body = res.json()
        assert body["total_pages"] == 25
        assert body["file_size_mb"] >= 0.0
        assert body["file_hash"] == hashlib.sha256(pdf_bytes).hexdigest()

        # Verify document appears in /api/admin/jantri/documents with correct metadata
        list_res = client.get("/api/admin/jantri/documents", headers=headers)
        assert list_res.status_code == 200
        docs = list_res.json()
        matching = [d for d in docs if d["id"] == body["document_id"]]
        assert len(matching) == 1
        assert matching[0]["total_pages"] == 25
        assert matching[0]["file_hash"] == hashlib.sha256(pdf_bytes).hexdigest()
