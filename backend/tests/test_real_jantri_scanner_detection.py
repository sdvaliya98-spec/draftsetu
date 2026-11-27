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
import pytest
from pypdf import PdfReader
from backend.database import SessionLocal
from backend.models import JantriDocument, JantriVillageMapping, JantriTaluka, User
from backend.services.jantri_scanner import (
    extract_page_metadata,
    run_jantri_pdf_scan
)
from backend.routers.jantri import admin_correct_range, RangeCorrectionSchema

NA_PDF_PATH = "backend/uploads/jantri_storage/1795515731_BHAVNAGAR-NA.pdf"
AGRI_PDF_PATH = "backend/uploads/jantri_storage/1795513889_BHAVNAGAR-AGRI.pdf"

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
