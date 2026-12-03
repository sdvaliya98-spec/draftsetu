"""
Tests for User-Controlled District Mapping Rule & Scanner Fixes
================================================================
Covers:
1. Unresolved PDF district preservation (district_id=None, never falls back to Ahmedabad=1 or doc fallback, queues DISTRICT staging).
2. Post-2011 district splits preserved cleanly (e.g., RAJKOT PDF containing WANKANER / MORBI stays under Rajkot as scanned until admin remaps).
3. No substring district matching bugs (e.g., ANANDPAR never resolves to ANAND; MORBI_NEW never resolves to MORBI).
4. Admin District master creation, staging approval for DISTRICT, individual assign-master across districts (preserving raw_* & is_published), undo, and metadata update without overwriting raw_*.
5. Bulk remapping (both raw PDF unresolved rows via bulk-remap/execute and selected review rows via review/bulk-reassign) + rollback.
6. Shreedhara Corporation/Nagarpalika native parsing + completion gate failing on 100% unidentified pages while succeeding on unresolved-district valid villages.
"""

import os
import shutil
import tempfile
import pytest
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker

from backend import database, models
from backend.main import app
from backend.services.auth_service import create_access_token
from backend.services import jantri_scanner, jantri_master


@pytest.fixture
def isolated_env(monkeypatch):
    tmp_dir = tempfile.mkdtemp(prefix="jantri_ucdm_")
    db_path = os.path.join(tmp_dir, "test.db")
    eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    models.Base.metadata.create_all(bind=eng)
    Sess = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    monkeypatch.setattr(database, "SessionLocal", Sess)
    monkeypatch.setattr(jantri_scanner, "SessionLocal", Sess)

    def override_get_db():
        db = Sess()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[database.get_db] = override_get_db

    db = Sess()
    admin = models.User(
        username="ucdm_admin",
        email="ucdm_admin@example.com",
        password_hash="x",
        is_active=True,
        is_admin=True,
        role="admin",
        can_publish_jantri=True,
    )
    db.add(admin)
    db.add_all([
        models.JantriCategory(id=1, code="AGRICULTURE", name_gu="ખેતીની જમીન", name_en="Agriculture Land"),
        models.JantriCategory(id=2, code="NON_AGRICULTURE", name_gu="બિનખેતીની જમીન", name_en="Non-Agriculture Land"),
        models.JantriCategory(id=3, code="COMBINED", name_gu="સંયુક્ત", name_en="Combined"),
        models.JantriCategory(id=4, code="URBAN_RATES", name_gu="શહેરી દર", name_en="Urban Rates"),
    ])
    db.add_all([
        models.JantriDistrict(id=1, name_gu="અમદાવાદ", name_en="AHMEDABAD", is_active=True, is_deleted=False),
        models.JantriDistrict(id=3, name_gu="આણંદ", name_en="ANAND", is_active=True, is_deleted=False),
        models.JantriDistrict(id=22, name_gu="રાજકોટ", name_en="RAJKOT", is_active=True, is_deleted=False),
    ])
    db.add(models.JantriTaluka(id=2201, district_id=22, name_gu="રાજકોટ", name_en="RAJKOT", is_active=True))
    db.commit()
    db.close()

    client = TestClient(app)
    token = create_access_token(data={"sub": "ucdm_admin"})
    headers = {"Authorization": f"Bearer {token}"}

    try:
        yield client, Sess, tmp_dir, headers, eng
    finally:
        app.dependency_overrides.clear()
        eng.dispose()
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _write_pdf(path: str, pages_lines):
    c = canvas.Canvas(path)
    for page_lines in pages_lines:
        y = 760
        for line in page_lines:
            c.drawString(40, y, line)
            y -= 20
        c.showPage()
    c.save()


def test_01_unresolved_pdf_district_never_falls_back_to_ahmedabad_and_preserves_raw(isolated_env):
    _, Sess, tmp_dir, _, _ = isolated_env
    pdf_path = os.path.join(tmp_dir, "vav_tharad_2025.pdf")
    _write_pdf(pdf_path, [
        ["VAV-THARADHL<,F PHL<,F", "1 of 2", "SUIGAM", "UFDG] GFDP", "BHAKHARI"],
        ["VAV-THARADHL<,F PHL<,F", "2 of 2", "SUIGAM", "UFDG] GFDP", "BHAKHARI"],
    ])

    db = Sess()
    # Even if document had Ahmedabad=1 as upload fallback, PDF says VAV-THARAD -> MUST stay unresolved (None)!
    doc = models.JantriDocument(
        title="VAV-THARAD-AGRI", file_name="vav.pdf", file_path=pdf_path,
        district_id=1, category_id=1, area_type="RURAL", total_pages=2, scan_status="PENDING"
    )
    db.add(doc)
    db.flush()
    job = models.JantriScanJob(job_id="scan_vav_1", document_id=doc.id, status="PENDING")
    db.add(job)
    db.commit()
    doc_id = doc.id
    db.close()

    jantri_scanner.run_jantri_pdf_scan(doc_id, "scan_vav_1")

    db = Sess()
    doc_after = db.query(models.JantriDocument).filter_by(id=doc_id).first()
    assert doc_after.scan_status == "COMPLETED"

    mappings = db.query(models.JantriVillageMapping).filter_by(document_id=doc_id).all()
    assert len(mappings) == 1
    m = mappings[0]
    assert m.district_id is None  # NEVER substituted with Ahmedabad (1)
    assert m.taluka_id is None
    assert m.village_id is None
    assert m.raw_district_name == "VAV-THARAD"
    assert m.raw_taluka_name == "SUIGAM"
    assert m.raw_village_name == "BHAKHARI"
    assert m.pdf_start_page == 1
    assert m.pdf_end_page == 2
    assert m.approval_status == "Pending Review"
    assert m.is_published is False

    dist_staging = db.query(models.JantriMasterStaging).filter_by(
        document_id=doc_id, entity_type="DISTRICT"
    ).all()
    assert len(dist_staging) == 1
    assert dist_staging[0].raw_name_gu == "VAV-THARAD"
    # Staging deduplicated cleanly across 2 pages of same village/taluka
    tal_staging = db.query(models.JantriMasterStaging).filter_by(
        document_id=doc_id, entity_type="TALUKA"
    ).all()
    assert len(tal_staging) == 1
    assert tal_staging[0].raw_name_gu == "SUIGAM"
    db.close()


def test_02_no_substring_district_collision_anandpar_vs_anand(isolated_env):
    _, Sess, _, _, _ = isolated_env
    db = Sess()
    d_obj, _, d_match, _ = jantri_scanner.resolve_district_and_taluka(db, "ANANDPAR", None, 22)
    assert d_obj is None
    assert d_match == "NEW"

    # Also test Corporation extractor does NOT match ANAND inside village name "lJ:TFZ GFD : ANANDPAR"
    meta = jantri_scanner.extract_page_metadata(
        "\n".join([
            "CORPORATION/AUTHORITY",
            "lJ:TFZ GFD : ANANDPAR",
            "KOTADA SANGANI TF,]SF : HL<,M : UNKNOWN_DIST Page 1 of 1",
            "1000\n2000\n3000\n4000",
        ]),
        page_idx=1,
        default_area_type="CORPORATION",
    )
    assert meta["raw_village"] == "ANANDPAR"
    assert meta["raw_taluka"] == "KOTADA SANGANI"
    assert meta["raw_district"] == "UNKNOWN_DIST"
    db.close()


def test_03_corporation_shreedhara_header_parsing_and_no_false_district_village(isolated_env):
    jam_text = "\n".join([
        "GUJARAT",
        "MUNICIPAL CORPORATION / AUTHORITY",
        "lJ:TFZ GFD : JAMNAGAR (1) - JMC",
        "JAMNAGAR CITY       TF,]SF :HL<,M : JAMNAGAR  1  of  1",
        "RESIDENTIAL 5000",
    ])
    meta_j = jantri_scanner.extract_page_metadata(jam_text, 1, default_area_type="CORPORATION")
    assert meta_j["raw_district"] == "JAMNAGAR"
    assert meta_j["raw_taluka"] == "JAMNAGAR CITY"
    assert meta_j["raw_village"] == "JAMNAGAR (1) - JMC"
    assert meta_j["tp_scheme"] is None

    raj_text = "\n".join([
        "MUNICIPAL CORPORATION / AUTHORITY",
        "lJ:TFZ GFD lJ:TFZ GFD lJ:TFZ GFD : SHAPAR",
        "KOTADA SANGANI       TF,]SF TF,]SF :HL<,M HL<,M : RAJKOT Page 1 of 2",
    ])
    meta_r = jantri_scanner.extract_page_metadata(raj_text, 1, default_area_type="CORPORATION")
    assert meta_r["raw_district"] == "RAJKOT"
    assert meta_r["raw_taluka"] == "KOTADA SANGANI"
    assert meta_r["raw_village"] == "SHAPAR"


def test_04_all_unidentified_pdf_fails_instead_of_false_completed(isolated_env):
    _, Sess, tmp_dir, _, _ = isolated_env
    pdf_path = os.path.join(tmp_dir, "garbage_unidentified.pdf")
    _write_pdf(pdf_path, [
        ["Random text without any village header 1234567890"],
        ["More random text without district or taluka headers 9876543210"],
    ])
    db = Sess()
    doc = models.JantriDocument(
        title="BAD-DOC", file_name="bad.pdf", file_path=pdf_path,
        district_id=22, category_id=1, area_type="RURAL", total_pages=2, scan_status="PENDING"
    )
    db.add(doc)
    db.flush()
    job = models.JantriScanJob(job_id="scan_bad_1", document_id=doc.id, status="PENDING")
    db.add(job)
    db.commit()
    doc_id = doc.id
    db.close()

    jantri_scanner.run_jantri_pdf_scan(doc_id, "scan_bad_1")

    db = Sess()
    doc_after = db.query(models.JantriDocument).filter_by(id=doc_id).first()
    job_after = db.query(models.JantriScanJob).filter_by(job_id="scan_bad_1").first()
    assert doc_after.scan_status == "FAILED"
    assert job_after.status == "FAILED"
    assert "Zero mappings persisted" in (job_after.error_message or "")
    db.close()


def test_05_post_2011_rajkot_wankaner_remapping_preserves_raw_and_published(isolated_env):
    client, Sess, tmp_dir, headers, _ = isolated_env
    pdf_path = os.path.join(tmp_dir, "rajkot_2011_split.pdf")
    _write_pdf(pdf_path, [
        ["RAJKOTHL<,F PHL<,F", "1 of 2", "WANKANER", "UFDG] GFDP", "ARNI TIMBA"],
        ["RAJKOTHL<,F PHL<,F", "2 of 2", "WANKANER", "UFDG] GFDP", "MESARIYA"],
    ])

    db = Sess()
    doc_pub = models.JantriDocument(
        title="RAJKOT-EXISTING", file_name="rajkot_pub.pdf", file_path="rajkot_pub.pdf",
        district_id=22, category_id=1, area_type="RURAL", total_pages=100, scan_status="COMPLETED"
    )
    doc = models.JantriDocument(
        title="RAJKOT-2011", file_name="rajkot_2011.pdf", file_path=pdf_path,
        district_id=22, category_id=1, area_type="RURAL", total_pages=2, scan_status="PENDING"
    )
    db.add_all([doc_pub, doc])
    db.flush()
    db.add(models.JantriScanJob(job_id="scan_rk_1", document_id=doc.id, status="PENDING"))
    # Seed an already-published mapping in another Rajkot document to prove we never mutate existing published records
    pub_m = models.JantriVillageMapping(
        document_id=doc_pub.id, district_id=22, taluka_id=2201,
        raw_district_name="RAJKOT", raw_taluka_name="RAJKOT", raw_village_name="EXISTING_PUB",
        category_id=1, pdf_start_page=99, pdf_end_page=99,
        approval_status="Approved", is_published=True,
    )
    db.add(pub_m)
    db.commit()
    doc_id = doc.id
    pub_id = pub_m.id
    db.close()

    jantri_scanner.run_jantri_pdf_scan(doc_id, "scan_rk_1")

    db = Sess()
    pub_after = db.query(models.JantriVillageMapping).filter_by(id=pub_id).first()
    assert pub_after.is_published is True
    assert pub_after.district_id == 22

    wankaner_rows = db.query(models.JantriVillageMapping).filter(
        models.JantriVillageMapping.document_id == doc_id,
        models.JantriVillageMapping.raw_taluka_name == "WANKANER",
    ).order_by(models.JantriVillageMapping.pdf_start_page).all()
    assert len(wankaner_rows) == 2
    # Initially kept under RAJKOT (22), NEVER auto-moved!
    assert all(r.district_id == 22 and r.taluka_id is None for r in wankaner_rows)
    m1_id, m2_id = wankaner_rows[0].id, wankaner_rows[1].id
    db.close()

    # 1) Admin creates new post-2011 District MORBI & Taluka WANKANER via API
    r_d = client.post("/api/admin/jantri/masters/districts", json={"name_gu": "મોરબી", "name_en": "MORBI", "code": "MRB"}, headers=headers)
    assert r_d.status_code == 200
    morbi_id = r_d.json()["id"]

    r_t = client.post("/api/admin/jantri/masters/talukas", json={"district_id": morbi_id, "name_gu": "વાંકાનેર", "name_en": "WANKANER"}, headers=headers)
    assert r_t.status_code == 200
    wankaner_id = r_t.json()["id"]

    # 2) Individual assign-master across districts (RAJKOT -> MORBI) on m1
    r_assign = client.post(
        f"/api/admin/jantri/mapping/{m1_id}/assign-master",
        json={"district_id": morbi_id, "taluka_id": wankaner_id},
        headers=headers,
    )
    assert r_assign.status_code == 200
    assert r_assign.json()["district_id"] == morbi_id
    assert r_assign.json()["taluka_id"] == wankaner_id
    assert r_assign.json()["raw_taluka_name"] == "WANKANER"

    # Undo works cleanly and restores RAJKOT (22) and taluka_id=None
    r_undo = client.post(f"/api/admin/jantri/mapping/{m1_id}/undo", json={}, headers=headers)
    assert r_undo.status_code == 200
    assert r_undo.json()["district_id"] == 22
    assert r_undo.json()["taluka_id"] is None

    # 3) Bulk-remap by raw PDF criteria (taluka_id=None, raw_taluka_name="WANKANER") from Rajkot -> Morbi/Wankaner
    r_prev = client.post(
        "/api/admin/jantri/bulk-remap/preview",
        json={
            "source_district_id": 22,
            "source_raw_taluka_name": "WANKANER",
            "unresolved_only": True,
            "target_district_id": morbi_id,
            "target_taluka_id": wankaner_id,
        },
        headers=headers,
    )
    assert r_prev.status_code == 200
    assert r_prev.json()["total_to_remap"] == 2

    r_exec = client.post(
        "/api/admin/jantri/bulk-remap/execute",
        json={
            "source_district_id": 22,
            "source_raw_taluka_name": "WANKANER",
            "unresolved_only": True,
            "target_district_id": morbi_id,
            "target_taluka_id": wankaner_id,
        },
        headers=headers,
    )
    assert r_exec.status_code == 200
    assert r_exec.json()["remapped_count"] == 2
    batch_id = r_exec.json()["batch_id"]

    # Verify DB: current classification updated to MORBI/WANKANER while original raw_* and page ranges untouched!
    db = Sess()
    for mid in (m1_id, m2_id):
        row = db.query(models.JantriVillageMapping).filter_by(id=mid).first()
        assert row.district_id == morbi_id
        assert row.taluka_id == wankaner_id
        assert row.raw_district_name == "RAJKOT"
        assert row.raw_taluka_name == "WANKANER"
        assert row.is_published is False
    # Published Rajkot record untouched
    assert db.query(models.JantriVillageMapping).filter_by(id=pub_id).first().district_id == 22
    db.close()

    # PUT /mapping/{id} also preserves raw_district_name/raw_taluka_name
    r_put = client.put(
        f"/api/admin/jantri/mapping/{m1_id}",
        json={"district_id": morbi_id, "taluka_id": wankaner_id, "notes": "Verified post-2011 split"},
        headers=headers,
    )
    assert r_put.status_code == 200
    db = Sess()
    row1 = db.query(models.JantriVillageMapping).filter_by(id=m1_id).first()
    assert row1.raw_district_name == "RAJKOT"
    assert row1.raw_taluka_name == "WANKANER"
    db.close()

    # Rollback restores Rajkot & taluka_id=None cleanly
    r_rb = client.post(f"/api/admin/jantri/bulk-remap/rollback/{batch_id}", headers=headers)
    assert r_rb.status_code == 200
    assert r_rb.json()["restored_count"] == 2


def test_06_staging_district_approval_and_review_bulk_reassign(isolated_env):
    client, Sess, _, headers, _ = isolated_env
    db = Sess()
    doc = models.JantriDocument(
        title="BOTAD-DOC", file_name="botad.pdf", file_path="botad.pdf",
        district_id=None, category_id=1, area_type="RURAL", total_pages=1, scan_status="COMPLETED"
    )
    db.add(doc)
    db.flush()
    m = models.JantriVillageMapping(
        document_id=doc.id, district_id=None, taluka_id=None,
        raw_district_name="BOTAD_PDF", raw_taluka_name="BARWALA", raw_village_name="KHAMBHDA",
        category_id=1, pdf_start_page=1, pdf_end_page=1,
        approval_status="Pending Review", is_published=False,
    )
    db.add(m)
    st = models.JantriMasterStaging(
        document_id=doc.id, entity_type="DISTRICT", raw_name_gu="BOTAD_PDF", raw_name_en="BOTAD_PDF", status="PENDING"
    )
    db.add(st)
    db.commit()
    m_id, st_id = m.id, st.id
    db.close()

    # Approve DISTRICT staging item -> creates Master District & attaches district_id without modifying raw_district_name
    r_app = client.post(
        f"/api/admin/jantri/staging/{st_id}/approve",
        json={"name_gu": "બોટાદ", "name_en": "BOTAD"},
        headers=headers,
    )
    assert r_app.status_code == 200
    new_dist_id = r_app.json()["matched_master_id"]

    db = Sess()
    row = db.query(models.JantriVillageMapping).filter_by(id=m_id).first()
    assert row.district_id == new_dist_id
    assert row.raw_district_name == "BOTAD_PDF"
    assert row.is_published is False
    db.close()

    # Filter review list by district_id=-1 finds nothing now; create another unresolved row to verify filter works
    db = Sess()
    m_unres = models.JantriVillageMapping(
        document_id=row.document_id if row else 1, district_id=None, taluka_id=None,
        raw_district_name="NEW_DIST", raw_taluka_name="NEW_TAL", raw_village_name="NEW_VIL",
        category_id=1, pdf_start_page=2, pdf_end_page=2,
        approval_status="Pending Review", is_published=False,
    )
    db.add(m_unres)
    db.commit()
    unres_id = m_unres.id
    db.close()

    r_rev = client.get("/api/admin/jantri/review?district_id=-1", headers=headers)
    assert r_rev.status_code == 200
    ids = [it["id"] for it in r_rev.json()["items"]]
    assert unres_id in ids and m_id not in ids

    # Review bulk-reassign district-only (without requiring taluka_id yet) resolves unres_id
    r_bre = client.post(
        "/api/admin/jantri/review/bulk-reassign",
        json={"mapping_ids": [unres_id], "target_district_id": new_dist_id},
        headers=headers,
    )
    assert r_bre.status_code == 200
    assert r_bre.json()["updated_count"] == 1
    db = Sess()
    u_after = db.query(models.JantriVillageMapping).filter_by(id=unres_id).first()
    assert u_after.district_id == new_dist_id
    assert u_after.raw_district_name == "NEW_DIST"
    db.close()


def test_07_ensure_schema_nullable_district_migration_preserves_rows(monkeypatch):
    tmp_dir = tempfile.mkdtemp(prefix="jantri_mig_")
    db_path = os.path.join(tmp_dir, "legacy.db")
    eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    try:
        with eng.begin() as conn:
            conn.exec_driver_sql("CREATE TABLE payment_orders (id INTEGER PRIMARY KEY AUTOINCREMENT, error_code VARCHAR, error_description VARCHAR, wallet_transaction_id INTEGER, created_at DATETIME)")
            conn.exec_driver_sql("""
                CREATE TABLE jantri_village_mappings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    document_id INTEGER NOT NULL,
                    district_id INTEGER NOT NULL,
                    taluka_id INTEGER,
                    village_id INTEGER,
                    raw_village_name VARCHAR NOT NULL,
                    is_published BOOLEAN DEFAULT 0
                )
            """)
            conn.exec_driver_sql("CREATE INDEX ix_jvm_dist ON jantri_village_mappings(district_id)")
            conn.exec_driver_sql("""
                INSERT INTO jantri_village_mappings (document_id, district_id, raw_village_name, is_published)
                VALUES (1, 22, 'KEEP_ME', 1)
            """)
        database.ensure_schema_up_to_date(target_engine=eng)
        cols = {c["name"]: c for c in inspect(eng).get_columns("jantri_village_mappings")}
        assert cols["district_id"]["nullable"] is True
        with eng.connect() as conn:
            row = conn.exec_driver_sql("SELECT raw_village_name, is_published, district_id FROM jantri_village_mappings").fetchone()
            assert tuple(row) == ("KEEP_ME", 1, 22)
    finally:
        eng.dispose()
        shutil.rmtree(tmp_dir, ignore_errors=True)


def test_08_phase2_ahmedabad_ocr_headers_fp_and_shreedhara_corp_tables():
    # 1) OCR variants for Area/TP/FP. No/DASKROI
    ocr_p6 = "\n".join([
        "CORPORATION/AUTHORITY",
        "leai:AHMEDABAD",
        ":AMC",
        "2 of 2",
        "RdR I :AMBLI -DRAFT SUBMITTED T.P.S. NO.-212",
        "1/212/3/A",
        "9000", "8500", "21500", "40000",
        "FP. No",
        "313, 314, 316, and all other plots included in the zone boundary.",
    ])
    m6 = jantri_scanner.extract_page_metadata(ocr_p6, 6, detection_method="RapidOCR", default_area_type="CORPORATION")
    assert m6["raw_district"] == "AHMEDABAD"
    assert m6["raw_village"] == "AMBLI"
    assert m6["tp_scheme"] == "DRAFT SUBMITTED T.P.S. NO.-212"
    assert "313" in (m6["fp_number"] or "")
    assert "1/212/3/A" in (m6["survey_numbers"] or "")
    assert m6["rate_details"] is not None

    ocr_p9 = "\n".join([
        "CORPORATION/AUTHORITY",
        "eai:AHMEDABAD",
        "d:AMC",
        "2 of 2",
        "[RdRI:AMBLI -DRAFT SUBMITTEDT.P.S.NO.-52",
        "Block. No",
        "495/P, 513/A, 513/B, and all other plots included in the z0ne boundary.",
    ])
    m9 = jantri_scanner.extract_page_metadata(ocr_p9, 9, detection_method="RapidOCR", default_area_type="CORPORATION")
    assert m9["raw_village"] == "AMBLI"
    assert m9["tp_scheme"] == "DRAFT SUBMITTEDT.P.S.NO.-52"
    assert "495/P" in (m9["survey_numbers"] or "")

    ocr_p12 = "\n".join([
        "CORPORATION/AUTHORITY",
        "ei：AHMEDABAD",
        "g:AMC",
        "3 of 3",
        "[RdURI:AMRAIWADI-FINALT.P.SNO -27",
    ])
    m12 = jantri_scanner.extract_page_metadata(ocr_p12, 12, detection_method="RapidOCR", default_area_type="CORPORATION")
    assert m12["raw_village"] == "AMRAIWADI"
    assert m12["tp_scheme"] == "FINALT.P.SNO -27"

    # AMBLI - DASKROI should NOT put DASKROI into tp_scheme
    m4 = jantri_scanner.extract_page_metadata(
        "CORPORATION/AUTHORITY\n: AHMEDABAD\ndg:AMC\nRdR :AMBLI-DASKROI",
        4, detection_method="RapidOCR", default_area_type="CORPORATION",
    )
    assert m4["raw_village"] == "AMBLI"
    assert m4["tp_scheme"] is None
    assert m4["raw_taluka"] == "DASKROI"

    # 2) Shreedhara native Corporation table extraction (Jamnagar W-10/1 & 16/TP2/1)
    jam_p1 = "\n".join([
        "lJ:TFZ GFD : JAMNAGAR (1) - JMC",
        "JAMNAGAR CITY       TF,]SF :HL<,M : JAMNAGAR  1  of  1",
        "CORPORATION / AUTHORITY",
        "W-10/1 20000 16000 25500 44500",
        "887, 888, 889, 890, and all other plots included in the zone boundary.",
    ])
    mj = jantri_scanner.extract_page_metadata(jam_p1, 1, default_area_type="CORPORATION")
    assert mj["ward_name"] == "W-10"
    assert "887" in (mj["survey_numbers"] or "")
    assert '"residential": 20000' in (mj["rate_details"] or "")


def test_09_partial_scan_marks_partial_and_accurate_progress(isolated_env):
    _, Sess, tmp_dir, _, _ = isolated_env
    pdf_path = os.path.join(tmp_dir, "partial_test.pdf")
    _write_pdf(pdf_path, [
        ["RAJKOTHL<,F PHL<,F", "1 of 4", "WANKANER", "UFDG] GFDP", "ARNI TIMBA"],
        ["RAJKOTHL<,F PHL<,F", "2 of 4", "WANKANER", "UFDG] GFDP", "MESARIYA"],
        ["RAJKOTHL<,F PHL<,F", "3 of 4", "WANKANER", "UFDG] GFDP", "CHANDRAPUR"],
        ["RAJKOTHL<,F PHL<,F", "4 of 4", "WANKANER", "UFDG] GFDP", "DHUVA"],
    ])
    db = Sess()
    doc = models.JantriDocument(
        title="PARTIAL-DOC", file_name="partial.pdf", file_path=pdf_path,
        district_id=22, category_id=1, area_type="RURAL", total_pages=4, scan_status="PENDING"
    )
    db.add(doc)
    db.flush()
    db.add(models.JantriScanJob(job_id="scan_part_1", document_id=doc.id, status="PENDING"))
    db.commit()
    doc_id = doc.id
    db.close()

    jantri_scanner.run_jantri_pdf_scan(doc_id, "scan_part_1", max_pages=2)

    db = Sess()
    doc_after = db.query(models.JantriDocument).filter_by(id=doc_id).first()
    job_after = db.query(models.JantriScanJob).filter_by(job_id="scan_part_1").first()
    assert doc_after.scan_status == "PARTIAL"
    assert job_after.status == "PARTIAL"
    assert doc_after.scanned_pages == 2
    assert job_after.current_page == 2
    assert job_after.progress_percent == 50
    db.close()
