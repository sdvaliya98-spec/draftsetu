"""
Phase 27C.19 — Isolated Tests: Exact PDF Name Preservation & Manual-Only Scanner
=================================================================================
Uses temporary SQLite databases only. Never modifies local or production DB.
"""

import os
import shutil
import tempfile
import pytest
from reportlab.pdfgen import canvas
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend import models
import backend.services.jantri_scanner as js


@pytest.fixture()
def isolated_manual_db():
    tmp_dir = tempfile.mkdtemp(prefix="phase27c19_manual_")
    db_path = os.path.join(tmp_dir, "test_manual.db")
    eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    models.Base.metadata.create_all(bind=eng)
    Sess = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    db = Sess()
    db.add(models.JantriDistrict(id=1, name_gu="અમદાવાદ", name_en="Ahmedabad", code="GJ-01"))
    db.add(models.JantriDistrict(id=14, name_gu="અમરેલી", name_en="Amreli", code="GJ-14"))
    db.add(models.JantriTaluka(id=10, district_id=1, name_gu="દસ્ક્રોઈ", name_en="Daskroi"))
    db.add(models.JantriTaluka(id=11, district_id=1, name_gu="દેત્રોજ-રામપુરા", name_en="Detroj-Rampura"))
    db.add(models.JantriVillage(id=100, taluka_id=10, name_gu="પાલડી-કાંકજ", name_en="PALDI-KANKAJ"))
    db.add(models.JantriCategory(id=1, code="AGRICULTURE", name_gu="ખેતી", name_en="Agriculture"))
    db.commit()
    db.close()

    orig_sl = js.SessionLocal
    js.SessionLocal = Sess
    try:
        yield Sess, tmp_dir
    finally:
        js.SessionLocal = orig_sl
        eng.dispose()
        shutil.rmtree(tmp_dir, ignore_errors=True)


def test_01_amarpur_varudi_preservation():
    txt = (
        ";]l%F|8[g0g8\n"
        "AMRELIHL<,F PHL<,F\n"
        "1 of 1584\n"
        "AMRELI\n"
        "UFDG] GFDP\n"
        "Rs.per acre\n"
        "AMARPUR(VARUDI)\n"
    )
    meta = js.extract_page_metadata(txt, 1)
    assert meta["raw_district"] == "AMRELI"
    assert meta["raw_taluka"] == "AMRELI"
    assert meta["raw_village"] == "AMARPUR(VARUDI)"


def test_02_paldi_kankaj_preservation():
    txt = (
        ";]l%F|8[g0g8\n"
        "AHMEDABADHL<,F PHL<,F\n"
        "10 of 400\n"
        "DASKROI\n"
        "UFDG] GFDP\n"
        "Rs.per acre\n"
        "PALDI-KANKAJ\n"
    )
    meta = js.extract_page_metadata(txt, 10)
    assert meta["raw_taluka"] == "DASKROI"
    assert meta["raw_village"] == "PALDI-KANKAJ"


def test_03_detroj_rampura_hyphen_and_case_preservation():
    txt = (
        ";]l%F|8[g0g8\n"
        "AHMEDABADHL<,F PHL<,F\n"
        "5 of 100\n"
        "DETRoj-RAMPURA\n"
        "UFDG] GFDP\n"
        "Rs.per acre\n"
        "RAMPURA-KOT\n"
    )
    meta = js.extract_page_metadata(txt, 5)
    assert meta["raw_taluka"] == "DETRoj-RAMPURA"
    assert meta["raw_village"] == "RAMPURA-KOT"


def test_04_multiword_and_gujarati_names_preservation():
    txt1 = (
        ";]l%F|8[g0g8\n"
        "AMRELIHL<,F PHL<,F\n"
        "916 of 1584\n"
        "KUNKAVAV VADIA\n"
        "UFDG] GFDP\n"
        "AMRAPUR(MOTU)\n"
    )
    m1 = js.extract_page_metadata(txt1, 916)
    assert m1["raw_taluka"] == "KUNKAVAV VADIA"
    assert m1["raw_village"] == "AMRAPUR(MOTU)"

    txt2 = (
        "જિલ્લાનું નામ : અમદાવાદ\n"
        "તાલુકાનું નામ : દેત્રોજ-રામપુરા\n"
        "ગામનું નામ : ગીર ગઢડા (પૂર્વ)\n"
    )
    m2 = js.extract_page_metadata(txt2, 1)
    assert m2["raw_district"] == "અમદાવાદ"
    assert m2["raw_taluka"] == "દેત્રોજ-રામપુરા"
    assert m2["raw_village"] == "ગીર ગઢડા (પૂર્વ)"


def test_05_manual_only_scan_null_masters_no_skip_no_auto_create_and_existing_untouched(isolated_manual_db):
    Sess, tmp_dir = isolated_manual_db
    pdf_path = os.path.join(tmp_dir, "manual_scan.pdf")
    c = canvas.Canvas(pdf_path)
    # Page 1: Exact village with parentheses & unseeded taluka (must NOT be skipped!)
    c.drawString(50, 750, "AMRELIHL<,F PHL<,F")
    c.drawString(50, 730, "1 of 2")
    c.drawString(50, 710, "SAVAR KUNDLA")
    c.drawString(50, 690, "UFDG] GFDP")
    c.drawString(50, 670, "AMARPUR(VARUDI)")
    c.showPage()
    # Page 2: Existing Ahmedabad taluka/village in DB (must STILL keep matched_master_id=NULL & taluka_id=NULL!)
    c.drawString(50, 750, "AHMEDABADHL<,F PHL<,F")
    c.drawString(50, 730, "2 of 2")
    c.drawString(50, 710, "DETRoj-RAMPURA")
    c.drawString(50, 690, "UFDG] GFDP")
    c.drawString(50, 670, "PALDI-KANKAJ")
    c.showPage()
    c.save()

    db = Sess()
    # Pre-existing approved & published mapping on another doc must remain untouched
    other_doc = models.JantriDocument(
        title="EXISTING-DOC", file_name="existing.pdf", file_path="existing.pdf",
        district_id=1, category_id=1, area_type="RURAL", total_pages=1,
        scan_status="COMPLETED", is_published=True,
    )
    db.add(other_doc)
    db.flush()
    db.add(models.JantriVillageMapping(
        document_id=other_doc.id, district_id=1, taluka_id=10, village_id=100,
        raw_village_name="પાલડી-કાંકજ", category_id=1, pdf_start_page=1, pdf_end_page=1,
        approval_status="Approved", is_published=True,
    ))

    new_doc = models.JantriDocument(
        title="MANUAL-SCAN-DOC", file_name="manual_scan.pdf", file_path=pdf_path,
        district_id=1, category_id=1, area_type="RURAL", total_pages=2, scan_status="PENDING",
    )
    db.add(new_doc)
    db.flush()
    db.add(models.JantriScanJob(job_id="manual_job_1", document_id=new_doc.id, status="PENDING"))
    db.commit()
    new_doc_id = new_doc.id
    other_doc_id = other_doc.id
    tal_count_before = db.query(models.JantriTaluka).count()
    vil_count_before = db.query(models.JantriVillage).count()
    db.close()

    js.run_jantri_pdf_scan(new_doc_id, "manual_job_1")

    db = Sess()
    doc_after = db.query(models.JantriDocument).filter_by(id=new_doc_id).first()
    assert doc_after.scan_status == "COMPLETED"
    assert doc_after.is_published is False

    # Rural groups not skipped; exact names preserved; NULL masters; Pending Review & unpublished
    maps = db.query(models.JantriVillageMapping).filter_by(document_id=new_doc_id).order_by(models.JantriVillageMapping.pdf_start_page).all()
    assert len(maps) == 2
    assert maps[0].raw_taluka_name == "SAVAR KUNDLA"
    assert maps[0].raw_village_name == "AMARPUR(VARUDI)"
    assert maps[0].taluka_id is None and maps[0].village_id is None
    assert maps[0].approval_status == "Pending Review" and maps[0].is_published is False

    assert maps[1].raw_taluka_name == "DETRoj-RAMPURA"
    assert maps[1].raw_village_name == "PALDI-KANKAJ"
    assert maps[1].taluka_id is None and maps[1].village_id is None
    assert maps[1].approval_status == "Pending Review" and maps[1].is_published is False

    # Staging candidates have matched_master_id=NULL
    stgs = db.query(models.JantriMasterStaging).filter_by(document_id=new_doc_id).all()
    assert len(stgs) == 4
    assert all(s.matched_master_id is None for s in stgs)
    assert {s.raw_name_gu for s in stgs} == {"SAVAR KUNDLA", "AMARPUR(VARUDI)", "DETRoj-RAMPURA", "PALDI-KANKAJ"}

    # No auto-created masters
    assert db.query(models.JantriTaluka).count() == tal_count_before
    assert db.query(models.JantriVillage).count() == vil_count_before

    # Existing mappings remain untouched
    other_maps = db.query(models.JantriVillageMapping).filter_by(document_id=other_doc_id).all()
    assert len(other_maps) == 1
    assert (other_maps[0].taluka_id, other_maps[0].village_id, other_maps[0].approval_status, other_maps[0].is_published) == (10, 100, "Approved", True)
    db.close()
