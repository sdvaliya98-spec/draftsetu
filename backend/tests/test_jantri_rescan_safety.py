"""
Phase 23D + 27C.5 — Isolated Tests for Jantri Rescan Data Preservation
======================================================================
Verifies:
1. Approved mapping blocks retry (HTTP 409 + affected mapping ID).
2. Published mapping blocks retry (HTTP 409 + affected mapping ID).
3. Unapproved mapping with manual notes blocks retry (HTTP 409 + affected mapping ID).
4. Unapproved mapping with manual edits / audit log blocks retry (HTTP 409 + affected mapping ID).
5. Untouched Auto-detected mappings can be safely refreshed.
6. Approved staging records remain completely unchanged on rescan.
7. Rejected staging records remain completely unchanged on rescan.
8. Retry failure restores all pre-existing mapping and staging records.
9. Existing audit logs remain unchanged.
10. Normal fresh scan behavior remains unchanged.
"""

import os
import shutil
import tempfile
from datetime import datetime, timezone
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
    tmp_dir = tempfile.mkdtemp(prefix="phase27c5_rescan_")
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


def _seed_doc(db, scan_status="COMPLETED", pdf_path="dummy.pdf"):
    doc = models.JantriDocument(
        title="TEST-DOC",
        file_name="test.pdf",
        file_path=pdf_path,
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


def _create_1page_amreli_pdf(path: str, village: str = "CHITAL"):
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(path)
    c.drawString(50, 750, "AMRELIHL<,F PHL<,F")
    c.drawString(50, 730, "1 of 1")
    c.drawString(50, 710, "AMRELI")
    c.drawString(50, 690, "UFDG] GFDP")
    c.drawString(50, 670, village)
    c.showPage()
    c.save()


def test_01_retry_rejected_409_when_approved_mapping_exists(isolated_rescan_db):
    Sess, _, launched_jobs = isolated_rescan_db
    db = Sess()
    doc_id = _seed_doc(db)
    m = models.JantriVillageMapping(
        document_id=doc_id, district_id=14, taluka_id=1,
        raw_village_name="CHITAL", category_id=1, pdf_start_page=1, pdf_end_page=2,
        approval_status="Approved", is_published=False,
    )
    db.add(m)
    db.flush()
    m_id = m.id
    db.add(models.JantriMasterStaging(
        document_id=doc_id, entity_type="VILLAGE", raw_name_gu="CHITAL", status="PENDING",
    ))
    db.commit()
    db.close()

    res = client.post(f"/api/admin/jantri/retry-document/{doc_id}", headers=_auth_headers())
    assert res.status_code == 409
    assert str(m_id) in res.json()["detail"]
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
    m = models.JantriVillageMapping(
        document_id=doc_id, district_id=14, taluka_id=1,
        raw_village_name="BABAPUR", category_id=1, pdf_start_page=3, pdf_end_page=4,
        approval_status="Approved", is_published=True,
    )
    db.add(m)
    db.flush()
    m_id = m.id
    db.commit()
    db.close()

    res = client.post(f"/api/admin/jantri/retry-document/{doc_id}", headers=_auth_headers())
    assert res.status_code == 409
    assert str(m_id) in res.json()["detail"]
    assert len(launched_jobs) == 0

    db = Sess()
    assert db.query(models.JantriScanJob).filter_by(document_id=doc_id).count() == 1
    assert db.query(models.JantriVillageMapping).filter_by(document_id=doc_id).count() == 1
    db.close()


def test_03_unapproved_mapping_with_manual_notes_blocks_retry(isolated_rescan_db):
    Sess, _, launched_jobs = isolated_rescan_db
    db = Sess()
    doc_id = _seed_doc(db)
    m = models.JantriVillageMapping(
        document_id=doc_id, district_id=14, taluka_id=1,
        raw_village_name="SONARIYA", category_id=1, pdf_start_page=1, pdf_end_page=2,
        approval_status="Auto-detected", is_published=False,
        notes="Admin verified boundary with taluka clerk",
    )
    db.add(m)
    db.flush()
    m_id = m.id
    db.commit()
    db.close()

    res = client.post(f"/api/admin/jantri/retry-document/{doc_id}", headers=_auth_headers())
    assert res.status_code == 409
    assert str(m_id) in res.json()["detail"]
    assert len(launched_jobs) == 0

    db = Sess()
    row = db.query(models.JantriVillageMapping).filter_by(id=m_id).first()
    assert row is not None and row.notes == "Admin verified boundary with taluka clerk"
    db.close()


def test_04_unapproved_mapping_with_manual_edits_and_audit_log_blocks_retry(isolated_rescan_db):
    Sess, _, launched_jobs = isolated_rescan_db
    db = Sess()
    doc_id = _seed_doc(db)
    m = models.JantriVillageMapping(
        document_id=doc_id, district_id=14, taluka_id=1,
        raw_village_name="BAXIPUR", category_id=1, pdf_start_page=1, pdf_end_page=1,
        approval_status="Pending Review", is_published=False,
        reviewed_by="rescan_admin", reviewed_at=datetime.now(timezone.utc),
        notes="[પદ્ધતિ: Native Text] ઓટો-ડિટેક્ટેડ સીમા રેન્જ (RURAL)",
    )
    db.add(m)
    db.flush()
    m_id = m.id
    db.add(models.JantriAuditLog(
        mapping_id=m_id, document_id=doc_id, action="UPDATED_METADATA",
        performed_by="rescan_admin", details="Manual taluka fix",
    ))
    db.commit()
    db.close()

    res = client.post(f"/api/admin/jantri/retry-document/{doc_id}", headers=_auth_headers())
    assert res.status_code == 409
    assert str(m_id) in res.json()["detail"]
    assert len(launched_jobs) == 0

    db = Sess()
    assert db.query(models.JantriVillageMapping).filter_by(id=m_id).count() == 1
    assert db.query(models.JantriAuditLog).filter_by(mapping_id=m_id).count() == 1
    db.close()


def test_05_untouched_autodetected_mappings_safely_refreshed_and_staging_preserved(isolated_rescan_db):
    Sess, tmp_dir, launched_jobs = isolated_rescan_db
    pdf_path = os.path.join(tmp_dir, "refresh_test.pdf")
    _create_1page_amreli_pdf(pdf_path, village="CHITAL")

    db = Sess()
    doc_id = _seed_doc(db, pdf_path=pdf_path)
    # Untouched auto-detected mapping with standard scanner-generated note
    db.add(models.JantriVillageMapping(
        document_id=doc_id, district_id=14, taluka_id=1,
        raw_village_name="OLD_UNTOUCHED", category_id=1, pdf_start_page=1, pdf_end_page=1,
        approval_status="Auto-detected", is_published=False,
        notes="[પદ્ધતિ: Native Text] ઓટો-ડિટેક્ટેડ સીમા રેન્જ (RURAL)",
    ))
    reviewed_time = datetime(2026, 11, 1, 10, 0, 0, tzinfo=timezone.utc)
    # APPROVED & REJECTED staging records that must remain untouched
    db.add(models.JantriMasterStaging(
        document_id=doc_id, scan_job_id=f"scan_old_{doc_id}",
        entity_type="VILLAGE", raw_name_gu="CHITAL", raw_name_en="CHITAL",
        suggested_parent_id=1, matched_master_id=77, match_type="EXACT",
        status="APPROVED", reviewed_by="rescan_admin", reviewed_at=reviewed_time,
    ))
    db.add(models.JantriMasterStaging(
        document_id=doc_id, scan_job_id=f"scan_old_{doc_id}",
        entity_type="TALUKA", raw_name_gu="AMRELI", raw_name_en="AMRELI",
        suggested_parent_id=14, matched_master_id=1, match_type="EXACT",
        status="REJECTED", reviewed_by="rescan_admin", reviewed_at=reviewed_time,
    ))
    db.add(models.JantriAuditLog(
        mapping_id=None, document_id=doc_id, action="ROLLBACK",
        performed_by="rescan_admin", details="Preserved doc-level audit log",
    ))
    db.commit()
    db.close()

    # 1. Retry API allows it (returns 200)
    res = client.post(f"/api/admin/jantri/retry-document/{doc_id}", headers=_auth_headers())
    assert res.status_code == 200
    assert len(launched_jobs) == 1
    new_job_id = launched_jobs[0]

    # 2. Execute scan synchronously to verify DB state after refresh
    js.run_jantri_pdf_scan(doc_id, new_job_id)

    db = Sess()
    maps = db.query(models.JantriVillageMapping).filter_by(document_id=doc_id).all()
    assert len(maps) == 1
    assert maps[0].raw_village_name == "CHITAL"

    # Approved & Rejected staging records completely preserved
    stg_app = db.query(models.JantriMasterStaging).filter_by(document_id=doc_id, raw_name_gu="CHITAL").first()
    assert stg_app.status == "APPROVED"
    assert stg_app.scan_job_id == f"scan_old_{doc_id}"
    assert stg_app.matched_master_id == 77
    assert stg_app.reviewed_by == "rescan_admin"

    stg_rej = db.query(models.JantriMasterStaging).filter_by(document_id=doc_id, raw_name_gu="AMRELI").first()
    assert stg_rej.status == "REJECTED"
    assert stg_rej.scan_job_id == f"scan_old_{doc_id}"
    assert stg_rej.reviewed_by == "rescan_admin"

    # Existing audit log preserved
    assert db.query(models.JantriAuditLog).filter_by(document_id=doc_id).count() == 1
    db.close()


def test_06_retry_allowed_when_zero_mappings_and_normal_fresh_scan(isolated_rescan_db):
    Sess, tmp_dir, launched_jobs = isolated_rescan_db
    pdf_path = os.path.join(tmp_dir, "fresh_scan.pdf")
    _create_1page_amreli_pdf(pdf_path, village="BABAPUR")

    db = Sess()
    doc_id = _seed_doc(db, scan_status="FAILED", pdf_path=pdf_path)
    db.close()

    res = client.post(f"/api/admin/jantri/retry-document/{doc_id}", headers=_auth_headers())
    assert res.status_code == 200
    assert len(launched_jobs) == 1

    js.run_jantri_pdf_scan(doc_id, launched_jobs[0])
    db = Sess()
    assert db.query(models.JantriDocument).filter_by(id=doc_id).first().scan_status == "COMPLETED"
    maps = db.query(models.JantriVillageMapping).filter_by(document_id=doc_id).all()
    assert len(maps) == 1 and maps[0].raw_village_name == "BABAPUR"
    assert db.query(models.JantriScanJob).filter_by(document_id=doc_id).count() == 2
    db.close()


def test_07_scanner_exception_rolls_back_deleted_mappings_and_staging(isolated_rescan_db, monkeypatch):
    Sess, tmp_dir, _ = isolated_rescan_db
    pdf_path = os.path.join(tmp_dir, "rollback_test.pdf")
    _create_1page_amreli_pdf(pdf_path, village="CHITAL")

    db = Sess()
    doc_id = _seed_doc(db, pdf_path=pdf_path)
    new_job = models.JantriScanJob(job_id="scan_will_fail", document_id=doc_id, status="PENDING")
    db.add(new_job)
    db.add(models.JantriVillageMapping(
        document_id=doc_id, district_id=14, taluka_id=1,
        raw_village_name="EXISTING_CHITAL", category_id=1, pdf_start_page=1, pdf_end_page=1,
        approval_status="Auto-detected", is_published=False,
    ))
    db.add(models.JantriMasterStaging(
        document_id=doc_id, scan_job_id=f"scan_old_{doc_id}", entity_type="VILLAGE",
        raw_name_gu="EXISTING_CHITAL", status="PENDING",
    ))
    db.commit()
    db.close()

    def boom(*args, **kwargs):
        raise RuntimeError("Simulated mid-Step-3 crash")

    monkeypatch.setattr(js, "resolve_district_and_taluka", boom)

    js.run_jantri_pdf_scan(doc_id, "scan_will_fail")

    db = Sess()
    doc_after = db.query(models.JantriDocument).filter_by(id=doc_id).first()
    old_job_after = db.query(models.JantriScanJob).filter_by(job_id=f"scan_old_{doc_id}").first()
    new_job_after = db.query(models.JantriScanJob).filter_by(job_id="scan_will_fail").first()
    maps_after = db.query(models.JantriVillageMapping).filter_by(document_id=doc_id).all()
    stgs_after = db.query(models.JantriMasterStaging).filter_by(document_id=doc_id).all()

    assert len(maps_after) == 1 and maps_after[0].raw_village_name == "EXISTING_CHITAL"
    assert len(stgs_after) == 1 and stgs_after[0].raw_name_gu == "EXISTING_CHITAL"
    assert doc_after.scan_status == "FAILED"
    assert new_job_after.status == "FAILED"
    assert "Simulated mid-Step-3 crash" in (new_job_after.error_message or "")
    assert old_job_after.status == "COMPLETED"
    db.close()
