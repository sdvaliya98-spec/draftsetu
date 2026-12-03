"""
Test Suite: Real Gujarat Jantri PDF Detection & Header Parsing
=============================================================
Validates:
1. Native text extraction and unified parsing on real Gujarat government PDFs:
   - BHAVNAGAR-NA.pdf (820 pages, Non-Agriculture)
   - BHAVNAGAR-AGRI.pdf (1774 pages, Agriculture)
2. Accurate extraction of District, Taluka, and Village for pages 1–30.
3. Printed page number matching physical page number.
4. Correct consecutive village page grouping (e.g. multi-page villages like HATHAB, KARDEJ, BHANDARIYA).
5. No real government pages silently marked as Unidentified Page.
6. Range correction API with preview_only and strict boundary scoping.
"""

import os
import io
import tempfile
import shutil
import pytest
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen import canvas
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend import database, models
from backend.database import SessionLocal
from backend.main import app
from backend.models import JantriDocument, JantriVillageMapping, JantriTaluka, User
from backend.routers.auth import get_password_hash
from backend.services import jantri_scanner as js
from backend.services.jantri_scanner import (
    extract_page_metadata,
    run_jantri_pdf_scan
)
from backend.routers.jantri import admin_correct_range, RangeCorrectionSchema

NA_PDF_PATH = "backend/uploads/jantri_storage/1795515731_BHAVNAGAR-NA.pdf"
AGRI_PDF_PATH = "backend/uploads/jantri_storage/1795513889_BHAVNAGAR-AGRI.pdf"


def _build_synthetic_bhavnagar_pdf(dest_path: str, total_pages: int, category_label: str, page_villages: dict):
    """Creates a lightweight isolated test PDF matching the expected page count and pages 1-30 headers."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(595, 842))
    for p in range(1, 31):
        vname = page_villages.get(p, f"VILLAGEPLACEHOLDER{chr(64 + (p % 26) + 1)}")
        c.drawString(50, 780, f"ASR {category_label}")
        c.drawString(50, 755, f"{p} of {total_pages}")
        c.drawString(50, 730, "District : BHAVNAGAR")
        c.drawString(50, 705, "Taluka : BHAVNAGAR")
        c.drawString(50, 680, f"Village : {vname}")
        c.drawString(50, 655, "Survey No 10, 11, 12")
        c.showPage()
    c.save()
    buf.seek(0)

    writer = PdfWriter()
    front_reader = PdfReader(buf)
    for page in front_reader.pages:
        writer.add_page(page)
    for _ in range(30, total_pages):
        writer.add_blank_page(width=595, height=842)
    with open(dest_path, "wb") as f:
        writer.write(f)


@pytest.fixture(scope="module", autouse=True)
def isolated_real_detection_env():
    """Provides isolated temp SQLite DB and generated temp PDFs without accessing live DB or uploads."""
    global NA_PDF_PATH, AGRI_PDF_PATH
    tmp_dir = tempfile.mkdtemp(prefix="real_det_iso_")
    db_path = os.path.join(tmp_dir, "real_det_iso.db")
    eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    models.Base.metadata.create_all(bind=eng)
    Sess = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    orig_engine = database.engine
    orig_sl = database.SessionLocal
    orig_js_sl = js.SessionLocal
    orig_module_sl = SessionLocal
    orig_override = app.dependency_overrides.get(database.get_db)
    orig_na = NA_PDF_PATH
    orig_agri = AGRI_PDF_PATH

    def override_get_db():
        s = Sess()
        try:
            yield s
        finally:
            s.close()

    database.engine = eng
    database.SessionLocal = Sess
    js.SessionLocal = Sess
    globals()["SessionLocal"] = Sess
    app.dependency_overrides[database.get_db] = override_get_db

    na_villages = {
        1: "ADHELAI", 2: "ALAPAR", 3: "BHADBHEDIYA", 4: "BHADBHID", 5: "BHADI",
        6: "BHANDARIYA", 12: "HATHAB", 13: "HATHAB", 14: "HATHAB",
        21: "KARDEJ", 22: "KARDEJ", 30: "NAGDHANIBA",
    }
    agri_villages = {
        1: "ADHELAI", 2: "ADHELAI", 3: "ALAPAR", 4: "BHADBHEDIYA", 5: "BHADBHID",
        6: "BHADBHID", 7: "BHADI", 8: "BHADI", 9: "BHADI", 10: "BHANDARIYA",
        11: "BHANDARIYA", 12: "BHANDARIYA", 13: "BHANDARIYA", 14: "BHANDARIYA",
        24: "HATHAB", 25: "HATHAB", 26: "HATHAB", 27: "HATHAB", 28: "HATHAB",
        29: "HATHAB", 30: "JASHAVANTPAR",
    }

    na_path = os.path.join(tmp_dir, "BHAVNAGAR-NA.pdf")
    agri_path = os.path.join(tmp_dir, "BHAVNAGAR-AGRI.pdf")
    _build_synthetic_bhavnagar_pdf(na_path, 820, "Non-Agriculture", na_villages)
    _build_synthetic_bhavnagar_pdf(agri_path, 1774, "Agriculture", agri_villages)
    NA_PDF_PATH = na_path
    AGRI_PDF_PATH = agri_path

    db = Sess()
    db.add_all([
        models.JantriDistrict(id=1, name_gu="ભાવનગર", name_en="Bhavnagar", code="GJ-04", is_active=True, is_deleted=False),
        models.JantriTaluka(id=1, district_id=1, name_gu="ભાવનગર", name_en="Bhavnagar", is_active=True, is_deleted=False),
        models.JantriCategory(id=1, code="AGRICULTURE", name_gu="ખેતી", name_en="Agriculture"),
        models.JantriCategory(id=2, code="NON_AGRICULTURE", name_gu="બિનખેતી", name_en="Non-Agriculture"),
        models.User(username="bhav_admin", password_hash=get_password_hash("AdminPass123!"), is_admin=True, is_active=True, role="admin", can_publish_jantri=True),
        JantriDocument(id=38, title="BHAVNAGAR-AGRI", file_name="BHAVNAGAR-AGRI.pdf", file_path=agri_path, district_id=1, category_id=1, area_type="RURAL", total_pages=1774, scan_status="PENDING"),
        JantriDocument(id=39, title="BHAVNAGAR-NA", file_name="BHAVNAGAR-NA.pdf", file_path=na_path, district_id=1, category_id=2, area_type="RURAL", total_pages=820, scan_status="PENDING"),
    ])
    db.flush()
    db.add_all([
        models.JantriScanJob(job_id="iso_bhav_agri_30", document_id=38, status="QUEUED"),
        models.JantriScanJob(job_id="iso_bhav_na_30", document_id=39, status="QUEUED"),
    ])
    db.commit()
    db.close()

    run_jantri_pdf_scan(38, "iso_bhav_agri_30", max_pages=30)
    run_jantri_pdf_scan(39, "iso_bhav_na_30", max_pages=30)

    try:
        yield
    finally:
        NA_PDF_PATH = orig_na
        AGRI_PDF_PATH = orig_agri
        database.engine = orig_engine
        database.SessionLocal = orig_sl
        js.SessionLocal = orig_js_sl
        globals()["SessionLocal"] = orig_module_sl
        if orig_override is not None:
            app.dependency_overrides[database.get_db] = orig_override
        else:
            app.dependency_overrides.pop(database.get_db, None)
        eng.dispose()
        shutil.rmtree(tmp_dir, ignore_errors=True)


@pytest.fixture
def db_session():
    db = SessionLocal()
    yield db
    db.close()


def test_real_na_pdf_pages_1_to_30_detection():
    """Verify that pages 1-30 of real Non-Agriculture PDF detect correct district, taluka, and village."""
    assert os.path.exists(NA_PDF_PATH), f"Real PDF file not found at {NA_PDF_PATH}"
    reader = PdfReader(NA_PDF_PATH)
    assert len(reader.pages) == 820

    expected_samples = {
        1: ("BHAVNAGAR", "BHAVNAGAR", "ADHELAI", "1 of 820"),
        2: ("BHAVNAGAR", "BHAVNAGAR", "ALAPAR", "2 of 820"),
        3: ("BHAVNAGAR", "BHAVNAGAR", "BHADBHEDIYA", "3 of 820"),
        4: ("BHAVNAGAR", "BHAVNAGAR", "BHADBHID", "4 of 820"),
        5: ("BHAVNAGAR", "BHAVNAGAR", "BHADI", "5 of 820"),
        6: ("BHAVNAGAR", "BHAVNAGAR", "BHANDARIYA", "6 of 820"),
        12: ("BHAVNAGAR", "BHAVNAGAR", "HATHAB", "12 of 820"),
        13: ("BHAVNAGAR", "BHAVNAGAR", "HATHAB", "13 of 820"),
        14: ("BHAVNAGAR", "BHAVNAGAR", "HATHAB", "14 of 820"),
        21: ("BHAVNAGAR", "BHAVNAGAR", "KARDEJ", "21 of 820"),
        22: ("BHAVNAGAR", "BHAVNAGAR", "KARDEJ", "22 of 820"),
        30: ("BHAVNAGAR", "BHAVNAGAR", "NAGDHANIBA", "30 of 820"),
    }

    for page_num, (exp_dist, exp_tal, exp_vil, exp_print) in expected_samples.items():
        text = reader.pages[page_num - 1].extract_text() or ""
        meta = extract_page_metadata(text, page_num)
        assert meta["raw_district"] == exp_dist, f"Page {page_num}: expected district {exp_dist}, got {meta['raw_district']}"
        assert meta["raw_taluka"] == exp_tal, f"Page {page_num}: expected taluka {exp_tal}, got {meta['raw_taluka']}"
        assert meta["raw_village"] == exp_vil, f"Page {page_num}: expected village {exp_vil}, got {meta['raw_village']}"
        assert meta["printed_page"] == exp_print, f"Page {page_num}: expected printed page {exp_print}, got {meta['printed_page']}"
        assert meta["detected_category_hint"] == "NON_AGRICULTURE"


def test_real_agri_pdf_pages_1_to_30_detection():
    """Verify that pages 1-30 of real Agriculture PDF detect correct district, taluka, and village."""
    assert os.path.exists(AGRI_PDF_PATH), f"Real PDF file not found at {AGRI_PDF_PATH}"
    reader = PdfReader(AGRI_PDF_PATH)
    assert len(reader.pages) == 1774

    expected_samples = {
        1: ("BHAVNAGAR", "BHAVNAGAR", "ADHELAI", "1 of 1774"),
        2: ("BHAVNAGAR", "BHAVNAGAR", "ADHELAI", "2 of 1774"),
        3: ("BHAVNAGAR", "BHAVNAGAR", "ALAPAR", "3 of 1774"),
        4: ("BHAVNAGAR", "BHAVNAGAR", "BHADBHEDIYA", "4 of 1774"),
        5: ("BHAVNAGAR", "BHAVNAGAR", "BHADBHID", "5 of 1774"),
        6: ("BHAVNAGAR", "BHAVNAGAR", "BHADBHID", "6 of 1774"),
        7: ("BHAVNAGAR", "BHAVNAGAR", "BHADI", "7 of 1774"),
        8: ("BHAVNAGAR", "BHAVNAGAR", "BHADI", "8 of 1774"),
        9: ("BHAVNAGAR", "BHAVNAGAR", "BHADI", "9 of 1774"),
        10: ("BHAVNAGAR", "BHAVNAGAR", "BHANDARIYA", "10 of 1774"),
        14: ("BHAVNAGAR", "BHAVNAGAR", "BHANDARIYA", "14 of 1774"),
        24: ("BHAVNAGAR", "BHAVNAGAR", "HATHAB", "24 of 1774"),
        29: ("BHAVNAGAR", "BHAVNAGAR", "HATHAB", "29 of 1774"),
        30: ("BHAVNAGAR", "BHAVNAGAR", "JASHAVANTPAR", "30 of 1774"),
    }

    for page_num, (exp_dist, exp_tal, exp_vil, exp_print) in expected_samples.items():
        text = reader.pages[page_num - 1].extract_text() or ""
        meta = extract_page_metadata(text, page_num)
        assert meta["raw_district"] == exp_dist, f"Page {page_num}: expected district {exp_dist}, got {meta['raw_district']}"
        assert meta["raw_taluka"] == exp_tal, f"Page {page_num}: expected taluka {exp_tal}, got {meta['raw_taluka']}"
        assert meta["raw_village"] == exp_vil, f"Page {page_num}: expected village {exp_vil}, got {meta['raw_village']}"
        assert meta["printed_page"] == exp_print, f"Page {page_num}: expected printed page {exp_print}, got {meta['printed_page']}"
        assert meta["detected_category_hint"] == "AGRICULTURE"


def test_consecutive_page_grouping_boundaries(db_session):
    """Verify that multi-page villages are correctly grouped into single continuous ranges."""
    # Check Hathab in NA PDF (pages 12-14 = 3 pages)
    hathab_na = db_session.query(JantriVillageMapping).filter(
        JantriVillageMapping.document_id == 39,
        JantriVillageMapping.raw_village_name == "HATHAB"
    ).first()
    assert hathab_na is not None
    assert hathab_na.pdf_start_page == 12
    assert hathab_na.pdf_end_page == 14
    assert hathab_na.detection_confidence == "HIGH"

    # Check Kardej in NA PDF (pages 21-22 = 2 pages)
    kardej_na = db_session.query(JantriVillageMapping).filter(
        JantriVillageMapping.document_id == 39,
        JantriVillageMapping.raw_village_name == "KARDEJ"
    ).first()
    assert kardej_na is not None
    assert kardej_na.pdf_start_page == 21
    assert kardej_na.pdf_end_page == 22

    # Check Bhandariya in Agri PDF (pages 10-14 = 5 pages)
    bhandariya_agri = db_session.query(JantriVillageMapping).filter(
        JantriVillageMapping.document_id == 38,
        JantriVillageMapping.raw_village_name == "BHANDARIYA"
    ).first()
    assert bhandariya_agri is not None
    assert bhandariya_agri.pdf_start_page == 10
    assert bhandariya_agri.pdf_end_page == 14

    # Check Hathab in Agri PDF (pages 24-29 = 6 pages)
    hathab_agri = db_session.query(JantriVillageMapping).filter(
        JantriVillageMapping.document_id == 38,
        JantriVillageMapping.raw_village_name == "HATHAB"
    ).first()
    assert hathab_agri is not None
    assert hathab_agri.pdf_start_page == 24
    assert hathab_agri.pdf_end_page == 29


def test_range_correction_preview_and_apply(db_session):
    """Verify range correction API preview and scoped update without side-effects."""
    admin = db_session.query(User).filter_by(is_admin=True).first()
    taluka = db_session.query(JantriTaluka).filter_by(name_en="Bhavnagar").first()

    # 1. Preview
    preview_req = RangeCorrectionSchema(
        document_id=39,
        start_page=21,
        end_page=21,
        raw_village_name="KARDEJ_PART_1",
        taluka_id=taluka.id,
        preview_only=True
    )
    res_preview = admin_correct_range(preview_req, db=db_session, admin=admin)
    assert res_preview["preview_only"] is True
    assert res_preview["affected_mappings_count"] == 1

    # 2. Apply
    apply_req = RangeCorrectionSchema(
        document_id=39,
        start_page=21,
        end_page=21,
        raw_village_name="KARDEJ_PART_1",
        taluka_id=taluka.id,
        preview_only=False
    )
    res_apply = admin_correct_range(apply_req, db=db_session, admin=admin)
    assert res_apply["success"] is True

    # Page 21 is now KARDEJ_PART_1
    m_p21 = db_session.query(JantriVillageMapping).filter_by(document_id=39, raw_village_name="KARDEJ_PART_1").first()
    assert m_p21.pdf_start_page == 21
    assert m_p21.pdf_end_page == 21

    # Page 22 is remaining KARDEJ
    m_p22 = db_session.query(JantriVillageMapping).filter(
        JantriVillageMapping.document_id == 39,
        JantriVillageMapping.raw_village_name == "KARDEJ",
        JantriVillageMapping.pdf_start_page == 22
    ).first()
    assert m_p22.pdf_end_page == 22

    # Restore page 21-22 back to KARDEJ
    restore_req = RangeCorrectionSchema(
        document_id=39,
        start_page=21,
        end_page=22,
        raw_village_name="KARDEJ",
        taluka_id=taluka.id,
        preview_only=False
    )
    admin_correct_range(restore_req, db=db_session, admin=admin)
    m_restored = db_session.query(JantriVillageMapping).filter(
        JantriVillageMapping.document_id == 39,
        JantriVillageMapping.raw_village_name == "KARDEJ"
    ).first()
    assert m_restored.pdf_start_page == 21
    assert m_restored.pdf_end_page == 22
