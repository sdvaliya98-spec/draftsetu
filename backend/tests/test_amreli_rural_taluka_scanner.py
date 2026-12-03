"""
Phase 23 — Isolated Test Suite: Rural Taluka Matching & Zero-Mapping Scanner Fix
================================================================================
Uses a temporary SQLite database and local PDFs only. Never touches production DB.
"""

import os
import shutil
import tempfile
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend import models
from backend.utils.seed_all_33_gujarat_districts import GUJARAT_33_DISTRICTS_DATA
import backend.services.jantri_scanner as js

AMRELI_AGRI_PDF = r"D:\new\backend\uploads\jantri_storage\1795669014_AMRELI-AGRI.pdf"
AMRELI_NP_PDF = r"D:\new\backend\uploads\jantri_storage\1795706285_AMRELI.pdf"

EXPECTED_11_AMRELI_TALUKAS = [
    ("AMRELI", "Amreli"),
    ("BABRA", "Babra"),
    ("BAGASARA", "Bagasara"),
    ("DHARI", "Dhari"),
    ("JAFRABAD", "Jafrabad"),
    ("KHAMBHA", "Khambha"),
    ("KUNKAVAV VADIA", "Kunkavav-Vadia"),
    ("LATHI", "Lathi"),
    ("LILIA", "Liliya"),
    ("RAJULA", "Rajula"),
    ("SAVAR KUNDLA", "Savarkundla"),
]


@pytest.fixture()
def isolated_db():
    tmp_dir = tempfile.mkdtemp(prefix="phase23_amreli_")
    db_path = os.path.join(tmp_dir, "test_phase23.db")
    eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    models.Base.metadata.create_all(bind=eng)
    Sess = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    db = Sess()
    for idx, d in enumerate(GUJARAT_33_DISTRICTS_DATA, start=1):
        dist = models.JantriDistrict(id=idx, name_gu=d["name_gu"], name_en=d["name_en"], code=d["code"])
        db.add(dist)
        db.flush()
        for t in d.get("talukas", []):
            db.add(models.JantriTaluka(district_id=dist.id, name_gu=t["name_gu"], name_en=t["name_en"]))
    db.add(models.JantriCategory(id=1, code="AGRICULTURE", name_gu="ખેતી", name_en="Agriculture"))
    db.add(models.JantriCategory(id=2, code="NON_AGRICULTURE", name_gu="બિનખેતી", name_en="Non-Agriculture"))
    db.add(models.JantriCategory(id=3, code="COMBINED", name_gu="સંયુક્ત", name_en="Combined"))
    db.commit()
    db.close()

    orig_sl = js.SessionLocal
    js.SessionLocal = Sess
    try:
        yield Sess
    finally:
        js.SessionLocal = orig_sl
        eng.dispose()
        shutil.rmtree(tmp_dir, ignore_errors=True)


def test_01_all_11_amreli_talukas_resolve_and_aliases_work(isolated_db):
    db = isolated_db()
    amreli = db.query(models.JantriDistrict).filter_by(name_en="Amreli").first()
    assert amreli is not None

    for pdf_name, expected_master_en in EXPECTED_11_AMRELI_TALUKAS:
        d_obj, t_obj, d_match, t_match = js.resolve_district_and_taluka(db, "AMRELI", pdf_name, amreli.id)
        assert d_obj is not None and d_obj.id == amreli.id
        assert t_obj is not None, f"Failed to resolve PDF taluka '{pdf_name}'"
        assert t_obj.name_en == expected_master_en, f"Expected {expected_master_en}, got {t_obj.name_en}"

    # No false matches
    _, bad_t, _, bad_match = js.resolve_district_and_taluka(db, "AMRELI", "NONEXISTENT TALUKA", amreli.id)
    assert bad_t is None and bad_match == "NEW"
    _, partial_trap, _, trap_match = js.resolve_district_and_taluka(db, "AMRELI", "DI", amreli.id)
    assert partial_trap is None and trap_match == "NEW"
    db.close()


def test_02_multiword_and_gujarati_taluka_extraction_and_noise_rejection():
    sample_kunkavav = (
        ";]l%F|8[g0g8\n"
        "AMRELIHL<,F PHL<,F\n"
        "916 of 1584\n"
        "KUNKAVAV VADIA\n"
        "UFDG] GFDP\n"
        "Rs.per acre\n"
        "AMRAPUR\n"
    )
    meta1 = js.extract_page_metadata(sample_kunkavav, 916)
    assert meta1["raw_district"] == "AMRELI"
    assert meta1["raw_taluka"] == "KUNKAVAV VADIA"
    assert meta1["raw_village"] == "AMRAPUR"

    sample_savarkundla = (
        ";]l%F|8[g0g8\n"
        "AMRELIHL<,F PHL<,F\n"
        "1584 of 1584\n"
        "SAVAR KUNDLA\n"
        "UFDG] GFDP\n"
        "Rs.per acre\n"
        "ZADKALA\n"
    )
    meta2 = js.extract_page_metadata(sample_savarkundla, 1584)
    assert meta2["raw_taluka"] == "SAVAR KUNDLA"
    assert meta2["raw_village"] == "ZADKALA"

    sample_gujarati = (
        ";]l%F|8[g0g8\n"
        "ગીર સોમનાથHL<,F\n"
        "10 of 100\n"
        "ગીર ગઢડા\n"
        "UFDG] GFDP\n"
        "ઉના\n"
    )
    meta3 = js.extract_page_metadata(sample_gujarati, 10)
    assert meta3["raw_taluka"] == "ગીર ગઢડા"

    # Invalid header tokens must NOT be accepted as taluka
    sample_invalid = (
        ";]l%F|8[g0g8\n"
        "AMRELIHL<,F PHL<,F\n"
        "Page 1 of 10\n"
        "TALUKA\n"
        "UFDG] GFDP\n"
        "AMRAPUR\n"
    )
    meta4 = js.extract_page_metadata(sample_invalid, 1)
    assert meta4["raw_taluka"] is None


def test_03_first_100_pages_amreli_agri_scan(isolated_db):
    assert os.path.exists(AMRELI_AGRI_PDF)
    db = isolated_db()
    amreli = db.query(models.JantriDistrict).filter_by(name_en="Amreli").first()
    doc = models.JantriDocument(
        title="AMRELI-AGRI-100", file_name="AMRELI-AGRI.pdf", file_path=AMRELI_AGRI_PDF,
        district_id=amreli.id, category_id=1, area_type="RURAL", total_pages=1584, scan_status="PENDING"
    )
    db.add(doc)
    db.flush()
    job = models.JantriScanJob(job_id="p23-100", document_id=doc.id, status="QUEUED", total_pages=100)
    db.add(job)
    db.commit()
    doc_id = doc.id
    db.close()

    js.run_jantri_pdf_scan(doc_id, "p23-100", max_pages=100)

    db = isolated_db()
    doc_after = db.query(models.JantriDocument).filter_by(id=doc_id).first()
    maps = db.query(models.JantriVillageMapping).filter_by(document_id=doc_id).all()
    assert doc_after.scan_status == "PARTIAL"
    assert doc_after.scanned_pages == 100
    assert len(maps) == 28
    assert all(m.taluka_id is None for m in maps)
    assert all(m.village_id is None for m in maps)
    assert all(m.approval_status == "Pending Review" for m in maps)
    assert all(m.is_published is False for m in maps)
    assert all(bool(m.raw_taluka_name and m.raw_taluka_name.strip()) for m in maps)
    assert all(bool(m.raw_village_name and m.raw_village_name.strip()) for m in maps)
    db.close()


def test_04_full_1584_page_amreli_agri_scan(isolated_db):
    assert os.path.exists(AMRELI_AGRI_PDF)
    db = isolated_db()
    amreli = db.query(models.JantriDistrict).filter_by(name_en="Amreli").first()
    doc = models.JantriDocument(
        title="AMRELI-AGRI-FULL", file_name="AMRELI-AGRI.pdf", file_path=AMRELI_AGRI_PDF,
        district_id=amreli.id, category_id=1, area_type="RURAL", total_pages=1584, scan_status="PENDING"
    )
    db.add(doc)
    db.flush()
    job = models.JantriScanJob(job_id="p23-full", document_id=doc.id, status="QUEUED", total_pages=1584)
    db.add(job)
    db.commit()
    doc_id = doc.id
    db.close()

    js.run_jantri_pdf_scan(doc_id, "p23-full")

    db = isolated_db()
    doc_after = db.query(models.JantriDocument).filter_by(id=doc_id).first()
    job_after = db.query(models.JantriScanJob).filter_by(job_id="p23-full").first()
    maps = db.query(models.JantriVillageMapping).filter_by(document_id=doc_id).all()
    assert doc_after.scan_status == "COMPLETED"
    assert job_after.status == "COMPLETED"
    assert len(maps) > 500
    # Verify all 11 talukas have mappings and original PDF raw_taluka_name is preserved
    raw_talukas = {m.raw_taluka_name for m in maps}
    for pdf_name, _ in EXPECTED_11_AMRELI_TALUKAS:
        assert pdf_name in raw_talukas, f"Missing mappings for taluka {pdf_name}"
    db.close()


def test_05_zero_mapping_reports_failed_with_diagnostics(isolated_db, tmp_path):
    assert os.path.exists(AMRELI_AGRI_PDF)
    db = isolated_db()
    amreli = db.query(models.JantriDistrict).filter_by(name_en="Amreli").first()
    # Delete Amreli talukas in isolated DB to simulate unseeded talukas
    db.query(models.JantriTaluka).filter_by(district_id=amreli.id).delete()
    doc = models.JantriDocument(
        title="AMRELI-ZERO-TEST", file_name="AMRELI-AGRI.pdf", file_path=AMRELI_AGRI_PDF,
        district_id=amreli.id, category_id=1, area_type="RURAL", total_pages=1584, scan_status="PENDING"
    )
    db.add(doc)
    db.flush()
    job = models.JantriScanJob(job_id="p23-zero", document_id=doc.id, status="QUEUED", total_pages=20)
    db.add(job)
    db.commit()
    doc_id = doc.id
    amreli_id = amreli.id
    db.close()

    js.run_jantri_pdf_scan(doc_id, "p23-zero", max_pages=20)

    db = isolated_db()
    doc_after = db.query(models.JantriDocument).filter_by(id=doc_id).first()
    job_after = db.query(models.JantriScanJob).filter_by(job_id="p23-zero").first()
    maps = db.query(models.JantriVillageMapping).filter_by(document_id=doc_id).all()
    # Phase 27C.19: valid rural candidates are retained as unmapped Pending Review mappings even when talukas are unseeded
    assert len(maps) == 4
    assert all(m.taluka_id is None and m.village_id is None for m in maps)
    assert all(m.approval_status == "Pending Review" and m.is_published is False for m in maps)
    assert all(bool(m.raw_taluka_name and m.raw_taluka_name.strip()) for m in maps)
    assert all(bool(m.raw_village_name and m.raw_village_name.strip()) for m in maps)
    assert doc_after.scan_status == "PARTIAL"
    assert job_after.status == "PARTIAL"
    assert doc_after.scanned_pages == 20
    assert job_after.progress_percent == 1
    assert job_after.error_message is None
    assert job_after.detected_villages_count == len(maps)

    # Ensure zero-mapping failure safeguards remain intact when no valid candidate/group is extracted
    from pypdf import PdfWriter

    empty_pdf_path = tmp_path / "empty_zero_groups.pdf"
    writer = PdfWriter()
    with open(empty_pdf_path, "wb") as f:
        writer.write(f)

    empty_doc = models.JantriDocument(
        title="AMRELI-EMPTY-FAIL", file_name="empty_zero_groups.pdf", file_path=str(empty_pdf_path),
        district_id=amreli_id, category_id=1, area_type="RURAL", total_pages=0, scan_status="PENDING"
    )
    db.add(empty_doc)
    db.flush()
    empty_job = models.JantriScanJob(job_id="p23-empty-fail", document_id=empty_doc.id, status="QUEUED", total_pages=0)
    db.add(empty_job)
    db.commit()
    empty_doc_id = empty_doc.id
    db.close()

    js.run_jantri_pdf_scan(empty_doc_id, "p23-empty-fail")

    db = isolated_db()
    empty_doc_after = db.query(models.JantriDocument).filter_by(id=empty_doc_id).first()
    empty_job_after = db.query(models.JantriScanJob).filter_by(job_id="p23-empty-fail").first()
    empty_maps = db.query(models.JantriVillageMapping).filter_by(document_id=empty_doc_id).all()
    assert len(empty_maps) == 0
    assert empty_doc_after.scan_status == "FAILED"
    assert empty_job_after.status == "FAILED"
    assert "Zero mappings persisted" in (empty_job_after.error_message or "")
    assert "unresolved_talukas" in (empty_job_after.error_message or "")
    db.close()


def test_06_nagarpalika_scanning_unchanged(isolated_db):
    if not os.path.exists(AMRELI_NP_PDF):
        pytest.skip("Local AMRELI Nagarpalika PDF not found.")
    db = isolated_db()
    amreli = db.query(models.JantriDistrict).filter_by(name_en="Amreli").first()
    doc = models.JantriDocument(
        title="AMRELI-NP-TEST", file_name="AMRELI.pdf", file_path=AMRELI_NP_PDF,
        district_id=amreli.id, category_id=3, area_type="NAGARPALIKA", local_body="AMRELI",
        total_pages=199, scan_status="PENDING"
    )
    db.add(doc)
    db.flush()
    job = models.JantriScanJob(job_id="p23-np", document_id=doc.id, status="QUEUED", total_pages=20)
    db.add(job)
    db.commit()
    doc_id = doc.id
    db.close()

    js.run_jantri_pdf_scan(doc_id, "p23-np", max_pages=20)

    db = isolated_db()
    doc_after = db.query(models.JantriDocument).filter_by(id=doc_id).first()
    maps = db.query(models.JantriVillageMapping).filter_by(document_id=doc_id).all()
    assert doc_after.scan_status == "PARTIAL"
    assert doc_after.scanned_pages == 100
    assert len(maps) > 0
    assert all(m.area_type == "NAGARPALIKA" and m.category_id == 3 for m in maps)
    db.close()
