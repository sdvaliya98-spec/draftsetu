"""
DraftSetu — Jantri Real Admin Operations Test Suite
===================================================
Tests real admin operations end-to-end:
1. 33-district geographic master data integrity.
2. Statewide coverage dashboard (/api/admin/jantri/coverage) across 33 districts.
3. Multiple PDF uploads for a district and category.
4. Accidental duplicate upload prevention (HTTP 409 Conflict).
5. Force re-upload bypass (force_duplicate=True).
6. Retry / resume scan endpoints (/retry-document and /retry-job).
7. Strict customer access control (403 Forbidden for unpublished slices & documents).
8. Document history metadata: SHA-256 hash, file size, page count, and status.
9. Admin review, approval, and publishing lifecycle.
10. Customer lookup and sliced PDF streaming.
"""

import os
import io
import shutil
import tempfile
import hashlib
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from pypdf import PdfWriter

from backend.main import app
from backend import database, models
from backend.routers.auth import create_access_token
from backend.utils.seed_all_33_gujarat_districts import GUJARAT_33_DISTRICTS_DATA

client = TestClient(app)

ADMIN_USER = "admin"
NON_PUBLISHER_ADMIN = "admin_no_publish"


def get_admin_token_headers(username: str = ADMIN_USER):
    token = create_access_token(data={"sub": username})
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="module", autouse=True)
def isolated_test_database():
    """
    Provide a completely isolated SQLite database for this test module so
    running tests never mutates the configured application database.
    """
    tmp_dir = tempfile.mkdtemp(prefix="jantri_admin_ops_test_")
    db_path = os.path.join(tmp_dir, "test_jantri_admin_ops.db")
    test_engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    models.Base.metadata.create_all(bind=test_engine)

    # Seed 33 Gujarat districts, categories, a sample taluka, and test admin users
    db = TestingSessionLocal()
    try:
        for idx, d in enumerate(GUJARAT_33_DISTRICTS_DATA, start=1):
            db.add(models.JantriDistrict(
                id=idx,
                name_gu=d["name_gu"],
                name_en=d["name_en"],
                code=d["code"],
            ))
        db.add(models.JantriCategory(id=1, name_gu="ખેતી (Agriculture)", name_en="Agriculture", code="AGRI"))
        db.add(models.JantriCategory(id=2, name_gu="બિન-ખેતી (Non-Agriculture)", name_en="Non-Agriculture", code="NA"))
        db.add(models.JantriTaluka(id=1, district_id=1, name_gu="દસ્ક્રોઈ", name_en="Daskroi"))
        db.add(models.JantriDistrictAvailability(district_id=1, category_key="RURAL_AGRI", is_enabled=True))

        from backend.routers.auth import get_password_hash
        db.add(models.User(
            username=ADMIN_USER,
            password_hash=get_password_hash("AdminPass123!"),
            is_admin=True,
            is_active=True,
            role="admin",
            can_publish_jantri=True,
        ))
        db.add(models.User(
            username=NON_PUBLISHER_ADMIN,
            password_hash=get_password_hash("AdminPass123!"),
            is_admin=True,
            is_active=True,
            role="admin",
            can_publish_jantri=False,
        ))
        db.commit()
    finally:
        db.close()

    def override_get_db():
        s = TestingSessionLocal()
        try:
            yield s
        finally:
            s.close()

    orig_engine = database.engine
    orig_session_local = database.SessionLocal
    orig_override = app.dependency_overrides.get(database.get_db)

    database.engine = test_engine
    database.SessionLocal = TestingSessionLocal
    app.dependency_overrides[database.get_db] = override_get_db

    try:
        yield
    finally:
        if orig_override is not None:
            app.dependency_overrides[database.get_db] = orig_override
        else:
            app.dependency_overrides.pop(database.get_db, None)
        database.engine = orig_engine
        database.SessionLocal = orig_session_local
        test_engine.dispose()
        shutil.rmtree(tmp_dir, ignore_errors=True)


def create_minimal_pdf_bytes(num_pages: int = 3, text_prefix: str = "Test") -> bytes:
    """Creates a valid multi-page PDF in memory."""
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    for i in range(1, num_pages + 1):
        c.drawString(100, 700, f"Jantri Document Page {i} - {text_prefix}")
        c.drawString(100, 680, "જિલ્લાનું નામ : અમદાવાદ")
        c.drawString(100, 660, "તાલુકાનું નામ : દસ્ક્રોઈ")
        c.drawString(100, 640, f"ગામનું નામ : ગોધાવી_{i}")
        c.drawString(100, 620, f"પાના નં : {i}")
        c.showPage()
    c.save()
    buf.seek(0)
    return buf.getvalue()


class TestJantriAdminOperations:

    @pytest.fixture(autouse=True)
    def setup_admin_user(self):
        """Ensure test admin exists in the isolated test DB with publish permission."""
        db = database.SessionLocal()
        user = db.query(models.User).filter_by(username=ADMIN_USER).first()
        if not user:
            from backend.routers.auth import get_password_hash
            user = models.User(
                username=ADMIN_USER,
                password_hash=get_password_hash("AdminPass123!"),
                is_admin=True,
                is_active=True,
                role="admin",
                can_publish_jantri=True,
            )
            db.add(user)
            db.commit()
        db.close()

    def test_01_all_33_districts_seeded(self):
        """Verify all 33 official Gujarat districts exist in master data."""
        res = client.get("/api/jantri/districts?all=true")
        assert res.status_code == 200
        data = res.json()
        assert len(data) >= 33, f"Expected 33 districts, got {len(data)}"
        # Verify specific districts
        district_names = [d["name_gu"] for d in data]
        assert "અમદાવાદ" in district_names
        assert "ગાંધીનગર" in district_names
        assert "સુરત" in district_names
        assert "રાજકોટ" in district_names
        assert "કચ્છ" in district_names
        assert "ડાંગ" in district_names
        assert "દેવભૂમિ દ્વારકા" in district_names

    def test_02_coverage_dashboard_endpoint(self):
        """Verify GET /api/admin/jantri/coverage returns all 33 districts and KPI summary."""
        headers = get_admin_token_headers()
        res = client.get("/api/admin/jantri/coverage", headers=headers)
        assert res.status_code == 200
        data = res.json()

        assert "summary" in data
        assert "districts" in data
        summary = data["summary"]
        assert summary["total_districts"] == 33
        assert len(data["districts"]) == 33

        # Check district structure
        d0 = data["districts"][0]
        assert "district_id" in d0
        assert "name_gu" in d0
        assert "code" in d0
        assert "agriculture_available" in d0
        assert "non_agriculture_available" in d0
        assert "total_pages_scanned" in d0
        assert "villages_detected" in d0
        assert "villages_approved" in d0
        assert "villages_published" in d0
        assert "status_code" in d0

    def test_03_duplicate_upload_prevention_and_force_option(self):
        """Verify duplicate SHA-256 upload returns 409 Conflict, and force_duplicate bypasses it."""
        headers = get_admin_token_headers()
        pdf_bytes = create_minimal_pdf_bytes(num_pages=2, text_prefix="DuplicateTest")
        file_hash = hashlib.sha256(pdf_bytes).hexdigest()

        # 1. First upload -> should succeed
        files = {"file": ("dup_test_doc.pdf", pdf_bytes, "application/pdf")}
        data = {
            "title": "ડુપ્લિકેટ ટેસ્ટ દસ્તાવેજ ૧",
            "district_id": 1,
            "category_id": 1,
            "auto_scan": False
        }
        res1 = client.post("/api/admin/jantri/upload", headers=headers, files=files, data=data)
        assert res1.status_code == 200, res1.text
        doc1_id = res1.json()["document_id"]

        try:
            # 2. Second upload with SAME content -> should be rejected with 409 Conflict
            files2 = {"file": ("dup_test_doc_copy.pdf", pdf_bytes, "application/pdf")}
            data2 = {
                "title": "ડુપ્લિકેટ ટેસ્ટ દસ્તાવેજ ૨",
                "district_id": 1,
                "category_id": 1,
                "auto_scan": False
            }
            res2 = client.post("/api/admin/jantri/upload", headers=headers, files=files2, data=data2)
            assert res2.status_code == 409, f"Expected 409 Conflict, got {res2.status_code}: {res2.text}"
            assert "ડુપ્લિકેટ" in res2.json()["detail"]

            # 3. Third upload with force_duplicate=True -> should succeed
            files3 = {"file": ("dup_test_forced.pdf", pdf_bytes, "application/pdf")}
            data3 = {
                "title": "બળપૂર્વક ડુપ્લિકેટ અપલોડ",
                "district_id": 1,
                "category_id": 1,
                "auto_scan": False,
                "force_duplicate": True
            }
            res3 = client.post("/api/admin/jantri/upload", headers=headers, files=files3, data=data3)
            assert res3.status_code == 200, res3.text
            doc3_id = res3.json()["document_id"]

            # Clean up doc3
            client.delete(f"/api/admin/jantri/document/{doc3_id}", headers=headers)
        finally:
            # Clean up doc1
            client.delete(f"/api/admin/jantri/document/{doc1_id}", headers=headers)

    def test_04_document_history_metadata_and_retry(self):
        """Verify admin_list_documents returns SHA-256 hash, file size, status, and retry re-triggers scan."""
        headers = get_admin_token_headers()
        pdf_bytes = create_minimal_pdf_bytes(num_pages=3, text_prefix="MetadataRetryTest")
        file_hash = hashlib.sha256(pdf_bytes).hexdigest()

        files = {"file": ("metadata_test.pdf", pdf_bytes, "application/pdf")}
        data = {
            "title": "મેટાડેટા અને પુનઃ સ્કેન ટેસ્ટ",
            "district_id": 2,  # Gandhinagar
            "category_id": 1,
            "auto_scan": False
        }
        res_up = client.post("/api/admin/jantri/upload", headers=headers, files=files, data=data)
        assert res_up.status_code == 200
        doc_id = res_up.json()["document_id"]

        try:
            # Check document list fields
            res_docs = client.get("/api/admin/jantri/documents", headers=headers)
            assert res_docs.status_code == 200
            docs = res_docs.json()
            matching_doc = next((d for d in docs if d["id"] == doc_id), None)
            assert matching_doc is not None
            assert matching_doc["file_hash"] == file_hash
            assert matching_doc["file_size_bytes"] == len(pdf_bytes)
            assert matching_doc["total_pages"] == 3
            assert matching_doc["scan_status"] == "PENDING"

            # Test Retry Document Scan
            res_retry = client.post(f"/api/admin/jantri/retry-document/{doc_id}", headers=headers)
            assert res_retry.status_code == 200
            retry_data = res_retry.json()
            assert retry_data["success"] is True
            assert "job_id" in retry_data

        finally:
            client.delete(f"/api/admin/jantri/document/{doc_id}", headers=headers)

    def test_05_unpublished_slice_security_for_public_users(self):
        """Verify unauthenticated/public users are forbidden (403) from accessing unpublished slices."""
        db = database.SessionLocal()
        try:
            # Create a test unpublished mapping
            doc = models.JantriDocument(
                title="Security Test Doc",
                file_name="sec_test.pdf",
                file_path=os.path.join("backend", "uploads", "jantri_storage", "dummy_sec.pdf"),
                district_id=1,
                category_id=1,
                total_pages=1,
                scan_status="COMPLETED",
                is_published=False
            )
            db.add(doc)
            db.flush()

            mapping = models.JantriVillageMapping(
                document_id=doc.id,
                district_id=1,
                taluka_id=1,
                raw_village_name="ટેસ્ટ ગામ",
                category_id=1,
                pdf_start_page=1,
                pdf_end_page=1,
                approval_status="Auto-detected",
                is_published=False
            )
            db.add(mapping)
            db.commit()
            mapping_id = mapping.id
            document_id = doc.id
        finally:
            db.close()

        try:
            # Unauthenticated public request -> MUST BE 403 FORBIDDEN
            pub_res = client.get(f"/api/jantri/pdf/slice/{mapping_id}")
            assert pub_res.status_code == 403, f"Expected 403 Forbidden, got {pub_res.status_code}"
            assert "પ્રસિદ્ધ" in pub_res.json()["detail"]

            # Admin request with token -> 404 (because dummy physical file doesn't exist) but NOT 403!
            admin_headers = get_admin_token_headers()
            admin_res = client.get(f"/api/jantri/pdf/slice/{mapping_id}", headers=admin_headers)
            assert admin_res.status_code == 404  # Reached file check, authorization passed

        finally:
            db = database.SessionLocal()
            db.query(models.JantriVillageMapping).filter_by(id=mapping_id).delete()
            db.query(models.JantriDocument).filter_by(id=document_id).delete()
            db.commit()
            db.close()

    def test_06_non_jantri_revenue_pdf_upload_and_pipeline_workflow(self):
        """
        Verify upload, duplicate prevention, and pipeline mechanics with a real scanned
        Gujarat revenue document (0707008.pdf - Village Form 6 Mutation Register).
        NOTE: This is NOT a genuine Jantri (ASR) PDF, but an authentic 5.7 MB scanned revenue PDF
        used to strictly verify upload pipeline, SHA-256 conflict detection, and slice serving.
        """
        real_pdf_path = r"C:\Users\spkho\Downloads\0707008.pdf"
        if not os.path.exists(real_pdf_path):
            real_pdf_path = r"C:\Users\spkho\Downloads\0708002.pdf"
        if not os.path.exists(real_pdf_path):
            pytest.skip("Scanned revenue PDF not found in Downloads folder.")

        with open(real_pdf_path, "rb") as f:
            pdf_bytes = f.read()

        headers = get_admin_token_headers()
        file_hash = hashlib.sha256(pdf_bytes).hexdigest()

        # 1. Upload Real Scanned Revenue PDF (Test Document)
        files = {"file": ("0707008_real_revenue_scan.pdf", pdf_bytes, "application/pdf")}
        data = {
            "title": "વાસ્તવિક સરકારી મહેસૂલી રેકોર્ડ ૦૭૦૭૦૦૮ (ટેસ્ટ દસ્તાવેજ)",
            "district_id": 1,
            "category_id": 1,
            "auto_scan": False
        }
        res_up = client.post("/api/admin/jantri/upload", headers=headers, files=files, data=data)
        assert res_up.status_code == 200, res_up.text
        doc_data = res_up.json()
        doc_id = doc_data["document_id"]
        assert doc_data["total_pages"] > 0
        assert doc_data["file_size_mb"] > 0

        try:
            # 2. Test duplicate upload prevention with actual government PDF
            files_dup = {"file": ("0707008_duplicate.pdf", pdf_bytes, "application/pdf")}
            res_dup = client.post("/api/admin/jantri/upload", headers=headers, files=files_dup, data=data)
            assert res_dup.status_code == 409, f"Expected 409 Conflict, got {res_dup.status_code}"
            assert "ડુપ્લિકેટ" in res_dup.json()["detail"]

            # 3. Check coverage dashboard reflects this document
            cov_res = client.get("/api/admin/jantri/coverage", headers=headers)
            assert cov_res.status_code == 200
            cov_data = cov_res.json()
            ahmedabad_cov = next((d for d in cov_data["districts"] if d["district_id"] == 1), None)
            assert ahmedabad_cov is not None
            assert ahmedabad_cov["agriculture_available"] is True

            # 4. Create and approve a verified mapping for this real document
            db = database.SessionLocal()
            doc_obj = db.query(models.JantriDocument).filter_by(id=doc_id).first()
            if doc_obj:
                doc_obj.scan_status = "COMPLETED"
            ahmedabad_taluka = db.query(models.JantriTaluka).filter_by(district_id=1).first()
            taluka_id = ahmedabad_taluka.id if ahmedabad_taluka else 1

            test_village = models.JantriVillage(
                taluka_id=taluka_id,
                name_gu="ગોધાવી",
                name_en="Godhavi"
            )
            # Avoid duplicate village if already exists
            existing_v = db.query(models.JantriVillage).filter_by(taluka_id=taluka_id, name_gu="ગોધાવી").first()
            if not existing_v:
                db.add(test_village)
                db.flush()
                village_id = test_village.id
            else:
                village_id = existing_v.id

            mapping = models.JantriVillageMapping(
                document_id=doc_id,
                district_id=1,
                taluka_id=taluka_id,
                village_id=village_id,
                raw_village_name="ગોધાવી",
                raw_taluka_name=ahmedabad_taluka.name_gu if ahmedabad_taluka else "દસ્ક્રોઈ",
                raw_district_name="અમદાવાદ",
                category_id=1,
                pdf_start_page=1,
                pdf_end_page=min(3, doc_data["total_pages"]),
                detection_confidence="HIGH",
                approval_status="Auto-detected",
                is_published=False
            )
            db.add(mapping)
            db.commit()
            mapping_id = mapping.id
            db.close()

            # 5. Admin Approve Mapping
            res_appr = client.post(
                "/api/admin/jantri/approve",
                headers=headers,
                json={"mapping_ids": [mapping_id]}
            )
            assert res_appr.status_code == 200
            assert res_appr.json()["approved_count"] == 1

            # 6a. Admin WITHOUT publish permission MUST receive HTTP 403 Forbidden
            no_pub_headers = get_admin_token_headers(NON_PUBLISHER_ADMIN)
            res_forbidden = client.post(
                "/api/admin/jantri/publish",
                headers=no_pub_headers,
                json={"mapping_ids": [mapping_id], "document_id": doc_id}
            )
            assert res_forbidden.status_code == 403, f"Expected 403 for non-publisher admin, got {res_forbidden.status_code}"

            # 6b. Authorized Admin Publish Mapping (role="admin", can_publish_jantri=True)
            res_pub = client.post(
                "/api/admin/jantri/publish",
                headers=headers,
                json={"mapping_ids": [mapping_id], "document_id": doc_id}
            )
            assert res_pub.status_code == 200
            assert res_pub.json()["published_count"] == 1

            # 7. Customer Lookup
            lookup_res = client.get(
                f"/api/jantri/lookup?district_id=1&taluka_id={taluka_id}&village_id={village_id}&category_id=1"
            )
            assert lookup_res.status_code == 200
            lookup_data = lookup_res.json()
            assert lookup_data["found"] is True, lookup_data
            assert lookup_data["village_name_gu"] == "ગોધાવી"
            assert f"/api/jantri/pdf/slice/{mapping_id}" in lookup_data["pdf_slice_url"]

            # 8. Customer Slice Streaming
            slice_res = client.get(lookup_data["pdf_slice_url"])
            assert slice_res.status_code == 200
            assert slice_res.headers["content-type"] == "application/pdf"
            assert slice_res.content.startswith(b"%PDF")

        finally:
            # 9. Clean up test document
            client.delete(f"/api/admin/jantri/document/{doc_id}", headers=headers)

