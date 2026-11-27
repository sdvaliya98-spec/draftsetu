"""
Phase 23D — Isolated Tests for Jantri Rescan Data-Loss Protection
==================================================================
Verifies:
1. Retry rejected with HTTP 409 when an Approved mapping exists.
2. Retry rejected with HTTP 409 when a Published mapping exists.
3. Rejected retry creates no new scan job.
4. Rejected retry leaves all mappings and staging rows unchanged.
5. Retry remains allowed when there are zero mappings.
6. Retry remains allowed when only unapproved Auto-detected mappings exist.
7. Scanner exception rolls back deleted mappings and staging rows.
8. After rollback, job and document are marked FAILED with an error message.
9. Existing scan job history remains intact.
"""

import os
import shutil
import tempfile
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.main import app
from backend import database, models
from backend.routers.auth import create_access_token, get_password_hash
import backend.services.jantri_scanner as js

client = TestClient(app)


@pytest.fixture()
def isolated_rescan_db(monkeypatch):
    tmp_dir = tempfile.mkdtemp(prefix="phase23d_rescan_")
    db_path = os.path.join(tmp_dir, "test_rescan.db")
    eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    models.Base.metadata.create_all(bind=eng)
    Sess = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    db = Sess()
    db.add(models.JantriDistrict(id=14, name_gu="અમરેલી", name_en="Amreli", code="GJ-14"))
    db.add(models.JantriTaluka(id=1, district_id=14, name_gu="અમરેલી", name_en="Amreli"))
    db.add(models.JantriCategory(id=1, code="AGRICULTURE", name_gu="ખેતી", name_en="Agriculture"))
    db.add(models.User(
        username="rescan_admin",
        password_hash=get_password_hash("AdminPass123!"),
        is_admin=True,
        is_active=True,
        role="admin",
        can_publish_jantri=True,
    ))
    db.commit()
    db.close()

    def override_get_db():
        s = Sess()
        try:
            yield s
        finally:
            s.close()

    orig_engine = database.engine
    orig_sl = database.SessionLocal
    orig_js_sl = js.SessionLocal
    orig_override = app.dependency_overrides.get(database.get_db)

    database.engine = eng
    database.SessionLocal = Sess
    js.SessionLocal = Sess
    app.dependency_overrides[database.get_db] = override_get_db

    # Prevent real background thread execution during API retry tests
    launched_jobs = []
    def fake_start_scan(document_id: int, max_pages=None) -> str:
        s = Sess()
        job_id = f"scan_test_{len(launched_jobs) + 1}"
        s.add(models.JantriScanJob(job_id=job_id, document_id=document_id, status="PENDING"))
        doc = s.query(models.JantriDocument).filter_by(id=document_id).first()
        if doc:
            doc.scan_status = "PENDING"
        s.commit()
        s.close()
        launched_jobs.append(job_id)
        return job_id

    monkeypatch.setattr("backend.routers.jantri.start_async_jantri_scan", fake_start_scan)

    try:
        yield Sess, tmp_dir, launched_jobs
    finally:
        if orig_override is not None:
            app.dependency_overrides[database.get_db] = orig_override
        else:
            app.dependency_overrides.pop(database.get_db, None)
        database.engine = orig_engine
        database.SessionLocal = orig_sl
        js.SessionLocal = orig_js_sl
        eng.dispose()
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _auth_headers():
    token = create_access_token(data={"sub": "rescan_admin"})
    return {"Authorization": f"Bearer {token}"}


def _seed_doc(db, scan_status="COMPLETED"):
    doc = models.JantriDocument(
        title="TEST-DOC",
        file_name="test.pdf",
        file_path="dummy.pdf",
        district_id=14,
        category_id=1,
        area_type="RURAL",
        total_pages=5,
        scan_status=scan_status,
    )
    db.add(doc)
    db.flush()
    db.add(models.JantriScanJob(job_id=f"scan_old_{doc.id}", document_id=doc.id, status="COMPLETED"))
    db.commit()
    return doc.id


def test_01_retry_rejected_409_when_approved_mapping_exists(isolated_rescan_db):
    Sess, _, launched_jobs = isolated_rescan_db
    db = Sess()
    doc_id = _seed_doc(db)
    db.add(models.JantriVillageMapping(
        document_id=doc_id, district_id=14, taluka_id=1,
        raw_village_name="CHITAL", category_id=1, pdf_start_page=1, pdf_end_page=2,
        approval_status="Approved", is_published=False,
    ))
    db.add(models.JantriMasterStaging(
        document_id=doc_id, entity_type="VILLAGE", raw_name_gu="CHITAL", status="PENDING",
    ))
    db.commit()
    db.close()

    res = client.post(f"/api/admin/jantri/retry-document/{doc_id}", headers=_auth_headers())
    assert res.status_code == 409
    assert "approved or published" in res.json()["detail"].lower()
    assert len(launched_jobs) == 0

    db = Sess()
    assert db.query(models.JantriScanJob).filter_by(document_id=doc_id).count() == 1
    assert db.query(models.JantriDocument).filter_by(id=doc_id).first().scan_status == "COMPLETED"
    assert db.query(models.JantriVillageMapping).filter_by(document_id=doc_id).count() == 1
    assert db.query(models.JantriMasterStaging).filter_by(document_id=doc_id).count() == 1
    db.close()


def test_02_retry_rejected_409_when_published_mapping_exists(isolated_rescan_db):
    Sess, _, launched_jobs = isolated_rescan_db
    db = Sess()
    doc_id = _seed_doc(db)
    db.add(models.JantriVillageMapping(
        document_id=doc_id, district_id=14, taluka_id=1,
        raw_village_name="BABAPUR", category_id=1, pdf_start_page=3, pdf_end_page=4,
        approval_status="Approved", is_published=True,
    ))
    db.commit()
    db.close()

    res = client.post(f"/api/admin/jantri/retry-document/{doc_id}", headers=_auth_headers())
    assert res.status_code == 409
    assert len(launched_jobs) == 0

    db = Sess()
    assert db.query(models.JantriScanJob).filter_by(document_id=doc_id).count() == 1
    assert db.query(models.JantriVillageMapping).filter_by(document_id=doc_id).count() == 1
    db.close()


def test_03_retry_allowed_when_zero_mappings(isolated_rescan_db):
    Sess, _, launched_jobs = isolated_rescan_db
    db = Sess()
    doc_id = _seed_doc(db, scan_status="FAILED")
    db.close()

    res = client.post(f"/api/admin/jantri/retry-document/{doc_id}", headers=_auth_headers())
    assert res.status_code == 200
    assert res.json()["success"] is True
    assert len(launched_jobs) == 1

    db = Sess()
    assert db.query(models.JantriScanJob).filter_by(document_id=doc_id).count() == 2
    db.close()


def test_04_retry_allowed_when_only_autodetected_mappings(isolated_rescan_db):
    Sess, _, launched_jobs = isolated_rescan_db
    db = Sess()
    doc_id = _seed_doc(db)
    db.add(models.JantriVillageMapping(
        document_id=doc_id, district_id=14, taluka_id=1,
        raw_village_name="SONARIYA", category_id=1, pdf_start_page=1, pdf_end_page=1,
        approval_status="Auto-detected", is_published=False,
    ))
    db.commit()
    db.close()

    res = client.post(f"/api/admin/jantri/retry-document/{doc_id}", headers=_auth_headers())
    assert res.status_code == 200
    assert len(launched_jobs) == 1


def test_05_scanner_exception_rolls_back_deleted_mappings_and_staging(isolated_rescan_db, monkeypatch):
    Sess, tmp_dir, _ = isolated_rescan_db
    # Create a real 1-page PDF in tmp_dir
    from reportlab.pdfgen import canvas
    pdf_path = os.path.join(tmp_dir, "rollback_test.pdf")
    c = canvas.Canvas(pdf_path)
    c.drawString(50, 750, "AMRELI")
    c.drawString(50, 730, "1 of 1")
    c.drawString(50, 710, "AMRELI")
    c.drawString(50, 690, "Village: CHITAL")
    c.showPage()
    c.save()

    db = Sess()
    doc = models.JantriDocument(
        title="ROLLBACK-TEST", file_name="rollback_test.pdf", file_path=pdf_path,
        district_id=14, category_id=1, area_type="RURAL", total_pages=1, scan_status="COMPLETED",
    )
    db.add(doc)
    db.flush()
    old_job = models.JantriScanJob(job_id="scan_prev_ok", document_id=doc.id, status="COMPLETED")
    new_job = models.JantriScanJob(job_id="scan_will_fail", document_id=doc.id, status="PENDING")
    db.add_all([old_job, new_job])
    db.add(models.JantriVillageMapping(
        document_id=doc.id, district_id=14, taluka_id=1,
        raw_village_name="EXISTING_CHITAL", category_id=1, pdf_start_page=1, pdf_end_page=1,
        approval_status="Auto-detected", is_published=False,
    ))
    db.add(models.JantriMasterStaging(
        document_id=doc.id, scan_job_id="scan_prev_ok", entity_type="VILLAGE",
        raw_name_gu="EXISTING_CHITAL", status="PENDING",
    ))
    db.commit()
    doc_id = doc.id
    db.close()

    # Force an exception inside Step 3 AFTER lines 906-907 delete() + flush()
    def boom(*args, **kwargs):
        raise RuntimeError("Simulated mid-Step-3 crash")

    monkeypatch.setattr(js, "resolve_district_and_taluka", boom)

    js.run_jantri_pdf_scan(doc_id, "scan_will_fail")

    db = Sess()
    doc_after = db.query(models.JantriDocument).filter_by(id=doc_id).first()
    old_job_after = db.query(models.JantriScanJob).filter_by(job_id="scan_prev_ok").first()
    new_job_after = db.query(models.JantriScanJob).filter_by(job_id="scan_will_fail").first()
    maps_after = db.query(models.JantriVillageMapping).filter_by(document_id=doc_id).all()
    stgs_after = db.query(models.JantriMasterStaging).filter_by(document_id=doc_id).all()

    # Rollback preserved prior mapping & staging row
    assert len(maps_after) == 1 and maps_after[0].raw_village_name == "EXISTING_CHITAL"
    assert len(stgs_after) == 1 and stgs_after[0].raw_name_gu == "EXISTING_CHITAL"
    # Failure status recorded cleanly without leaving SCANNING
    assert doc_after.scan_status == "FAILED"
    assert new_job_after.status == "FAILED"
    assert "Simulated mid-Step-3 crash" in (new_job_after.error_message or "")
    # Old scan job history remains intact
    assert old_job_after.status == "COMPLETED"
    db.close()
