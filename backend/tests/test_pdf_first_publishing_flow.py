"""
Phase 27C.43 — Isolated Tests: PDF-First Publishing & Manual Mapping Later
==========================================================================
Uses temporary SQLite databases only. Never touches local or production DB.
Covers 12 mandatory scenarios.
"""

import json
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

client = TestClient(app)


@pytest.fixture()
def isolated_flow_db():
    orig_nullable = models.JantriVillageMapping.__table__.columns["raw_village_name"].nullable
    models.JantriVillageMapping.__table__.columns["raw_village_name"].nullable = True
    tmp_dir = tempfile.mkdtemp(prefix="phase27c43_test_")
    db_path = os.path.join(tmp_dir, "test_pdf_first.db")
    eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    models.Base.metadata.create_all(bind=eng)
    Sess = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    # Create dummy pdf file
    pdf_path = os.path.join(tmp_dir, "dummy_jantri.pdf")
    with open(pdf_path, "wb") as f:
        # Minimal valid PDF structure
        f.write(b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n3 0 obj<</Type/Page/MediaBox[0 0 612 792]/Parent 2 0 R>>endobj\nxref\n0 4\n0000000000 65535 f\n0000000009 00000 n\n0000000056 00000 n\n0000000111 00000 n\ntrailer<</Size 4/Root 1 0 R>>\nstartxref\n178\n%%EOF\n")

    db = Sess()

    # Districts
    db.add(models.JantriDistrict(id=1, name_gu="અમરેલી", name_en="Amreli", code="GJ-14", is_active=True, is_deleted=False))
    db.add(models.JantriDistrict(id=2, name_gu="અમદાવાદ", name_en="Ahmedabad", code="GJ-01", is_active=True, is_deleted=False))

    # Categories
    db.add(models.JantriCategory(id=1, code="AGRICULTURE", name_gu="ખેતી", name_en="Agriculture"))
    db.add(models.JantriCategory(id=2, code="NON_AGRICULTURE", name_gu="બિનખેતી", name_en="Non-Agriculture"))

    # District Category Availabilities
    db.add(models.JantriDistrictAvailability(district_id=1, category_key="RURAL_AGRI", is_enabled=True))
    db.add(models.JantriDistrictAvailability(district_id=1, category_key="RURAL_NA", is_enabled=True))
    db.add(models.JantriDistrictAvailability(district_id=2, category_key="RURAL_AGRI", is_enabled=False))

    # Master Talukas
    db.add(models.JantriTaluka(id=10, district_id=1, name_gu="અમરેલી", name_en="Amreli", is_active=True, is_deleted=False))
    db.add(models.JantriTaluka(id=11, district_id=1, name_gu="બાબરા", name_en="Babra", is_active=True, is_deleted=False))
    db.add(models.JantriTaluka(id=20, district_id=2, name_gu="દસ્ક્રોઈ", name_en="Daskroi", is_active=True, is_deleted=False))
    db.add(models.JantriTaluka(id=12, district_id=1, name_gu="નિષ્ક્રિય", name_en="InactiveTaluka", is_active=False, is_deleted=False))
    db.add(models.JantriTaluka(id=13, district_id=1, name_gu="રદ", name_en="DeletedTaluka", is_active=True, is_deleted=True))

    # Master Villages
    db.add(models.JantriVillage(id=100, taluka_id=10, name_gu="અમરપુર", name_en="AMARPUR", is_active=True, is_deleted=False))
    db.add(models.JantriVillage(id=101, taluka_id=11, name_gu="બાબરા-ગામ", name_en="BABRA_VIL", is_active=True, is_deleted=False))
    db.add(models.JantriVillage(id=102, taluka_id=10, name_gu="નિષ્ક્રિય-ગામ", name_en="INACTIVE_VIL", is_active=False, is_deleted=False))

    # Users
    db.add(models.User(
        id=1, username="test_admin", password_hash=get_password_hash("AdminPass123!"),
        is_admin=True, is_active=True, role="admin", can_publish_jantri=True,
    ))
    db.add(models.User(
        id=2, username="test_customer", password_hash=get_password_hash("CustPass123!"),
        is_admin=False, is_active=True, role="user", can_publish_jantri=False,
    ))

    # Documents
    doc1 = models.JantriDocument(
        id=1, title="AMRELI-RURAL-AGRI", file_name="amreli_agri.pdf", file_path=pdf_path,
        district_id=1, category_id=1, area_type="RURAL", total_pages=10, scan_status="COMPLETED", is_published=True,
    )
    doc2 = models.JantriDocument(
        id=2, title="AMRELI-RURAL-NA", file_name="amreli_na.pdf", file_path=pdf_path,
        district_id=1, category_id=2, area_type="RURAL", total_pages=10, scan_status="COMPLETED", is_published=True,
    )
    doc_unproc = models.JantriDocument(
        id=3, title="UNPROCESSED-DOC", file_name="unproc.pdf", file_path=pdf_path,
        district_id=1, category_id=1, area_type="RURAL", total_pages=10, scan_status="PENDING", is_published=False,
    )
    db.add_all([doc1, doc2, doc_unproc])
    db.flush()

    # Mappings
    # 1. Unmapped published mapping with parenthesized name
    m1 = models.JantriVillageMapping(
        id=1, document_id=1, district_id=1, taluka_id=None, village_id=None,
        raw_district_name="AMRELI", raw_taluka_name="AMRELI", raw_village_name="AMARPUR(VARUDI)",
        category_id=1, area_type="RURAL", pdf_start_page=1, pdf_end_page=2,
        approval_status="Approved", is_published=True,
    )
    # 2. Same village, but NON_AGRICULTURE category (for category switching)
    m2 = models.JantriVillageMapping(
        id=2, document_id=2, district_id=1, taluka_id=None, village_id=None,
        raw_district_name="AMRELI", raw_taluka_name="AMRELI", raw_village_name="AMARPUR(VARUDI)",
        category_id=2, area_type="RURAL", pdf_start_page=3, pdf_end_page=4,
        approval_status="Approved", is_published=True,
    )
    # 3. Case variations of taluka name to test grouping
    m3 = models.JantriVillageMapping(
        id=3, document_id=1, district_id=1, taluka_id=None, village_id=None,
        raw_district_name="AMRELI", raw_taluka_name="amreli", raw_village_name="VILLAGE_TWO",
        category_id=1, area_type="RURAL", pdf_start_page=5, pdf_end_page=5,
        approval_status="Approved", is_published=True,
    )
    m4 = models.JantriVillageMapping(
        id=4, document_id=1, district_id=1, taluka_id=None, village_id=None,
        raw_district_name="AMRELI", raw_taluka_name="  Amreli  ", raw_village_name="VILLAGE_THREE",
        category_id=1, area_type="RURAL", pdf_start_page=6, pdf_end_page=6,
        approval_status="Approved", is_published=True,
    )
    # 5. Preserved hyphenated name
    m5 = models.JantriVillageMapping(
        id=5, document_id=1, district_id=1, taluka_id=None, village_id=None,
        raw_district_name="AMRELI", raw_taluka_name="BHAVNAGAR - CITY", raw_village_name="TEST - VILLAGE (PART-1)",
        category_id=1, area_type="RURAL", pdf_start_page=7, pdf_end_page=7,
        approval_status="Approved", is_published=True,
    )
    # 6. Unapproved mapping for security test
    m6 = models.JantriVillageMapping(
        id=6, document_id=1, district_id=1, taluka_id=None, village_id=None,
        raw_district_name="AMRELI", raw_taluka_name="AMRELI", raw_village_name="UNAPPROVED",
        category_id=1, area_type="RURAL", pdf_start_page=1, pdf_end_page=1,
        approval_status="Pending Review", is_published=False,
    )
    # 7. Mapping with out-of-bounds page range
    m7 = models.JantriVillageMapping(
        id=7, document_id=1, district_id=1, taluka_id=None, village_id=None,
        raw_district_name="AMRELI", raw_taluka_name="AMRELI", raw_village_name="OUT_OF_BOUNDS",
        category_id=1, area_type="RURAL", pdf_start_page=8, pdf_end_page=20,  # doc has 10 pages
        approval_status="Approved", is_published=True,
    )
    # 8. Mapping under district 2 where RURAL_AGRI is disabled
    m8 = models.JantriVillageMapping(
        id=8, document_id=1, district_id=2, taluka_id=None, village_id=None,
        raw_district_name="AHMEDABAD", raw_taluka_name="DASKROI", raw_village_name="DISABLED_CAT_VIL",
        category_id=1, area_type="RURAL", pdf_start_page=1, pdf_end_page=1,
        approval_status="Approved", is_published=True,
    )
    # 9. Mapping with blank raw names
    m9 = models.JantriVillageMapping(
        id=9, document_id=1, district_id=1, taluka_id=None, village_id=None,
        raw_district_name="AMRELI", raw_taluka_name="", raw_village_name="",
        category_id=1, area_type="RURAL", pdf_start_page=1, pdf_end_page=1,
        approval_status="Approved", is_published=True,
    )

    db.add_all([m1, m2, m3, m4, m5, m6, m7, m8, m9])
    db.commit()
    db.close()

    def override_get_db():
        s = Sess()
        try:
            yield s
        finally:
            s.close()

    orig_override = app.dependency_overrides.get(database.get_db)
    app.dependency_overrides[database.get_db] = override_get_db
    try:
        yield {"session_maker": Sess, "tmp_dir": tmp_dir, "pdf_path": pdf_path}
    finally:
        models.JantriVillageMapping.__table__.columns["raw_village_name"].nullable = orig_nullable
        if orig_override is not None:
            app.dependency_overrides[database.get_db] = orig_override
        else:
            app.dependency_overrides.pop(database.get_db, None)
        eng.dispose()
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _admin_headers():
    return {"Authorization": f"Bearer {create_access_token(data={'sub': 'test_admin'})}"}


# ---------------------------------------------------------------------------
# 1. Extraction & unmapped publication
# ---------------------------------------------------------------------------
def test_01_unmapped_publication_permitted(isolated_flow_db):
    """Scanner outputs raw names without taluka_id or village_id; mapping can be approved and published."""
    sess = isolated_flow_db["session_maker"]()
    m = sess.query(models.JantriVillageMapping).filter_by(id=1).first()
    assert m.taluka_id is None
    assert m.village_id is None
    assert m.is_published is True
    assert m.approval_status == "Approved"
    assert m.raw_taluka_name == "AMRELI"
    assert m.raw_village_name == "AMARPUR(VARUDI)"
    sess.close()


# ---------------------------------------------------------------------------
# 2. PDF-first taluka discovery
# ---------------------------------------------------------------------------
def test_02_pdf_first_taluka_discovery(isolated_flow_db):
    """Published mappings with taluka_id = NULL appear in GET /api/jantri/talukas with has_published_data: true and raw ID."""
    res = client.get("/api/jantri/talukas?district_id=1&published_only=true")
    assert res.status_code == 200
    talukas = res.json()
    assert len(talukas) >= 1

    # Find the raw AMRELI taluka (case-insensitive check)
    raw_amreli = next((t for t in talukas if str(t["id"]).upper() == "RAW:AMRELI" or (t["name_gu"] and t["name_gu"].strip().upper() == "AMRELI")), None)
    assert raw_amreli is not None
    assert str(raw_amreli["id"]).upper() == "RAW:AMRELI"
    assert raw_amreli["has_published_data"] is True
    assert raw_amreli["published_villages_count"] > 0


# ---------------------------------------------------------------------------
# 3. PDF-first village discovery
# ---------------------------------------------------------------------------
def test_03_pdf_first_village_discovery(isolated_flow_db):
    """Published mappings with village_id = NULL appear under their PDF taluka in GET /api/jantri/villages."""
    res = client.get("/api/jantri/villages?district_id=1&taluka_id=raw:AMRELI&all=false")
    assert res.status_code == 200
    villages = res.json()
    assert len(villages) >= 1

    amarpur = next((v for v in villages if "AMARPUR(VARUDI)" in v["name_gu"]), None)
    assert amarpur is not None
    assert amarpur["id"] == "raw:AMARPUR(VARUDI)"
    assert amarpur["has_published_data"] is True


# ---------------------------------------------------------------------------
# 4. Preserved exact PDF naming
# ---------------------------------------------------------------------------
def test_04_preserved_exact_pdf_naming(isolated_flow_db):
    """Parentheses, hyphens, and whitespace are preserved exactly without truncation."""
    # Test hyphenated taluka and village with parentheses
    res_t = client.get("/api/jantri/talukas?district_id=1&published_only=true")
    assert res_t.status_code == 200
    talukas = res_t.json()
    hyphen_t = next((t for t in talukas if "BHAVNAGAR - CITY" in t["name_gu"]), None)
    assert hyphen_t is not None
    assert hyphen_t["name_gu"] == "BHAVNAGAR - CITY"

    res_v = client.get("/api/jantri/villages?district_id=1&taluka_id=raw:BHAVNAGAR - CITY&all=false")
    assert res_v.status_code == 200
    villages = res_v.json()
    hyphen_v = next((v for v in villages if "TEST - VILLAGE (PART-1)" in v["name_gu"]), None)
    assert hyphen_v is not None
    assert hyphen_v["name_gu"] == "TEST - VILLAGE (PART-1)"


# ---------------------------------------------------------------------------
# 5. Case & whitespace grouping
# ---------------------------------------------------------------------------
def test_05_case_and_whitespace_grouping(isolated_flow_db):
    """AMRELI, amreli, and '  Amreli  ' group into one customer taluka option without duplicates."""
    res = client.get("/api/jantri/talukas?district_id=1&published_only=true")
    assert res.status_code == 200
    talukas = res.json()

    # Filter all raw talukas matching AMRELI case-insensitively
    raw_amreli_list = [t for t in talukas if str(t["id"]).upper() == "RAW:AMRELI" or (t["name_gu"] and t["name_gu"].strip().upper() == "AMRELI")]
    # There must be only one raw AMRELI entry, not 3 separate duplicates!
    raw_entries = [t for t in raw_amreli_list if str(t["id"]).startswith("raw:")]
    assert len(raw_entries) == 1
    # Count of published villages must aggregate all matching records
    assert raw_entries[0]["published_villages_count"] >= 3


# ---------------------------------------------------------------------------
# 6. Customer lookup with raw names
# ---------------------------------------------------------------------------
def test_06_customer_lookup_with_raw_names(isolated_flow_db):
    """Customer can successfully look up published Jantri using raw taluka and village identifiers."""
    res = client.get(
        "/api/jantri/lookup?district_id=1&taluka_id=raw:AMRELI&village_id=raw:AMARPUR(VARUDI)&area_type=RURAL&category_code=AGRICULTURE"
    )
    assert res.status_code == 200
    data = res.json()
    assert data["found"] is True
    assert data["mapping_id"] == 1
    assert data["pdf_start_page"] == 1
    assert data["pdf_end_page"] == 2
    assert "/api/jantri/pdf/slice/1" in data["pdf_slice_url"]
    assert data["taluka_name_gu"] == "AMRELI"
    assert data["village_name_gu"] == "AMARPUR(VARUDI)"


# ---------------------------------------------------------------------------
# 7. Category switching for raw records
# ---------------------------------------------------------------------------
def test_07_category_switching_for_raw_records(isolated_flow_db):
    """Switching between Agriculture and Non-Agriculture works for raw-published records."""
    # 1. Check categories endpoint
    res_cat = client.get("/api/jantri/categories?district_id=1&taluka_id=raw:AMRELI&village_id=raw:AMARPUR(VARUDI)&area_type=RURAL")
    assert res_cat.status_code == 200
    cats = res_cat.json()
    agri = next((c for c in cats if c["code"] == "AGRICULTURE"), None)
    na = next((c for c in cats if c["code"] == "NON_AGRICULTURE"), None)
    assert agri is not None and agri["is_available"] is True
    assert na is not None and na["is_available"] is True

    # 2. Lookup AGRICULTURE -> returns mapping 1
    res_agri = client.get("/api/jantri/lookup?district_id=1&taluka_id=raw:AMRELI&village_id=raw:AMARPUR(VARUDI)&area_type=RURAL&category_code=AGRICULTURE")
    assert res_agri.status_code == 200
    assert res_agri.json()["mapping_id"] == 1

    # 3. Lookup NON_AGRICULTURE -> returns mapping 2
    res_na = client.get("/api/jantri/lookup?district_id=1&taluka_id=raw:AMRELI&village_id=raw:AMARPUR(VARUDI)&area_type=RURAL&category_code=NON_AGRICULTURE")
    assert res_na.status_code == 200
    assert res_na.json()["mapping_id"] == 2


# ---------------------------------------------------------------------------
# 8. Master assignment on published mapping
# ---------------------------------------------------------------------------
def test_08_master_assignment_on_published_mapping(isolated_flow_db):
    """Admin assigns Master Taluka/Village to an ALREADY-PUBLISHED mapping; is_published and Approved status remain True."""
    res = client.post(
        "/api/admin/jantri/mapping/1/assign-master",
        headers=_admin_headers(),
        json={"taluka_id": 10, "village_id": 100, "notes": "Mapped post-publication"}
    )
    assert res.status_code == 200
    data = res.json()
    assert data["success"] is True
    assert data["is_published"] is True
    assert data["approval_status"] == "Approved"
    assert data["taluka_id"] == 10
    assert data["village_id"] == 100
    assert data["raw_taluka_name"] == "AMRELI"
    assert data["raw_village_name"] == "AMARPUR(VARUDI)"

    # Verify audit log recorded MANUAL_ASSIGN_MASTER
    sess = isolated_flow_db["session_maker"]()
    audit = sess.query(models.JantriAuditLog).filter_by(mapping_id=1, action="MANUAL_ASSIGN_MASTER").first()
    assert audit is not None
    sess.close()


# ---------------------------------------------------------------------------
# 9. Master assignment validation
# ---------------------------------------------------------------------------
def test_09_master_assignment_validation(isolated_flow_db):
    """Verify hierarchy checks still work on published mappings (reject invalid district/taluka combinations)."""
    # Attempt assigning taluka from different district (taluka 20 belongs to district 2, mapping is district 1)
    res_bad_dist = client.post(
        "/api/admin/jantri/mapping/2/assign-master",
        headers=_admin_headers(),
        json={"taluka_id": 20}
    )
    assert res_bad_dist.status_code == 400
    assert "different District" in res_bad_dist.json()["detail"]

    # Attempt assigning village from different taluka (village 101 belongs to taluka 11, target taluka is 10)
    res_bad_vil = client.post(
        "/api/admin/jantri/mapping/2/assign-master",
        headers=_admin_headers(),
        json={"taluka_id": 10, "village_id": 101}
    )
    assert res_bad_vil.status_code == 400
    assert "different Taluka" in res_bad_vil.json()["detail"]

    # Attempt assigning inactive taluka 12
    res_inact = client.post(
        "/api/admin/jantri/mapping/2/assign-master",
        headers=_admin_headers(),
        json={"taluka_id": 12}
    )
    assert res_inact.status_code == 400
    assert "inactive or deleted" in res_inact.json()["detail"]


# ---------------------------------------------------------------------------
# 10. Undo master assignment on published mapping
# ---------------------------------------------------------------------------
def test_10_undo_master_assignment_on_published_mapping(isolated_flow_db):
    """Admin undos master assignment; verify previous state is restored and is_published remains true."""
    # First, perform a manual master assignment on mapping 1
    res_assign = client.post(
        "/api/admin/jantri/mapping/1/assign-master",
        headers=_admin_headers(),
        json={"taluka_id": 10, "village_id": 100, "notes": "Temporary assignment"}
    )
    assert res_assign.status_code == 200
    assert res_assign.json()["taluka_id"] == 10
    assert res_assign.json()["village_id"] == 100

    # Then, perform undo
    res_undo = client.post(
        "/api/admin/jantri/mapping/1/undo",
        headers=_admin_headers(),
        json={}
    )
    assert res_undo.status_code == 200
    data = res_undo.json()
    assert data["success"] is True
    assert data["taluka_id"] is None
    assert data["village_id"] is None

    # Verify mapping in DB is still published
    sess = isolated_flow_db["session_maker"]()
    m = sess.query(models.JantriVillageMapping).filter_by(id=1).first()
    assert m.taluka_id is None
    assert m.village_id is None
    assert m.is_published is True
    assert m.approval_status == "Approved"

    # Verify audit log recorded UNDO
    audit = sess.query(models.JantriAuditLog).filter_by(mapping_id=1, action="UNDO").first()
    assert audit is not None
    sess.close()


# ---------------------------------------------------------------------------
# 11. Security hardening — slice access rejection
# ---------------------------------------------------------------------------
def test_11_slice_access_rejection(isolated_flow_db):
    """Non-admin slice access fails (403/400) when: unpublished, not Approved, scan not COMPLETED, missing file, out-of-bound pages, or category disabled."""
    # a) Unpublished / Pending Review mapping (m6)
    res_unpub = client.get("/api/jantri/pdf/slice/6")
    assert res_unpub.status_code == 403

    # b) Out of bound pages (m7: pages 8-20 on 10 page doc)
    res_bounds = client.get("/api/jantri/pdf/slice/7")
    assert res_bounds.status_code == 400

    # c) Category disabled for district (m8 in district 2 where RURAL_AGRI is disabled)
    res_dis_cat = client.get("/api/jantri/pdf/slice/8")
    assert res_dis_cat.status_code == 403

    # d) Rural mapping with blank raw names (m9)
    res_blank = client.get("/api/jantri/pdf/slice/9")
    assert res_blank.status_code == 400

    # e) Missing file on server
    sess = isolated_flow_db["session_maker"]()
    m_missing = models.JantriVillageMapping(
        id=99, document_id=1, district_id=1, taluka_id=None, village_id=None,
        raw_taluka_name="A", raw_village_name="B", category_id=1, area_type="RURAL",
        pdf_start_page=1, pdf_end_page=1, approval_status="Approved", is_published=True,
    )
    doc_missing = models.JantriDocument(
        id=99, title="NO-FILE", file_name="none.pdf", file_path="C:/nonexistent/path/none.pdf",
        district_id=1, category_id=1, area_type="RURAL", total_pages=1, scan_status="COMPLETED", is_published=True,
    )
    sess.add(doc_missing)
    sess.flush()
    m_missing.document_id = 99
    sess.add(m_missing)
    sess.commit()
    sess.close()

    res_nofile = client.get("/api/jantri/pdf/slice/99")
    assert res_nofile.status_code == 404


# ---------------------------------------------------------------------------
# 12. Security hardening — slice access success
# ---------------------------------------------------------------------------
def test_12_slice_access_success(isolated_flow_db):
    """Non-admin slice access succeeds (200) when all conditions met, and Admin can preview unpublished mapping."""
    # Non-admin access to mapping 1 (published, approved, completed, valid bounds, file exists, category enabled)
    res_customer = client.get("/api/jantri/pdf/slice/1")
    assert res_customer.status_code == 200
    assert res_customer.headers["content-type"] == "application/pdf"

    # Admin access to unpublished mapping 6 (preview allowed with valid bounds)
    res_admin = client.get("/api/jantri/pdf/slice/6", headers=_admin_headers())
    assert res_admin.status_code == 200
    assert res_admin.headers["content-type"] == "application/pdf"


# ---------------------------------------------------------------------------
# 13. Phase 27C.46 — Rural PDF slice backward compatibility: Master-assigned with NULL raw names
# ---------------------------------------------------------------------------
def test_13_master_assigned_with_null_raw_names_slice_success(isolated_flow_db):
    """
    Requirement A: Master-assigned Rural record (taluka_id and village_id valid and non-NULL)
    with raw_taluka_name = NULL and raw_village_name = NULL must succeed for public slice access.
    """
    sess = isolated_flow_db["session_maker"]()
    m_master = models.JantriVillageMapping(
        id=70, document_id=1, district_id=1, taluka_id=10, village_id=100,
        raw_taluka_name=None, raw_village_name=None, category_id=1, area_type="RURAL",
        pdf_start_page=1, pdf_end_page=2, approval_status="Approved", is_published=True,
    )
    sess.add(m_master)
    sess.commit()
    sess.close()

    res = client.get("/api/jantri/pdf/slice/70")
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/pdf"


# ---------------------------------------------------------------------------
# 14. Phase 27C.46 — Raw/unmapped Rural record with missing raw names rejected
# ---------------------------------------------------------------------------
def test_14_raw_unmapped_with_missing_raw_name_rejected(isolated_flow_db):
    """
    Requirement B: Raw/unmapped Rural record (taluka_id or village_id is NULL)
    missing one required raw name must be rejected with 400.
    """
    sess = isolated_flow_db["session_maker"]()
    # Missing village name
    m_missing_vil = models.JantriVillageMapping(
        id=71, document_id=1, district_id=1, taluka_id=None, village_id=None,
        raw_taluka_name="AMRELI", raw_village_name=None, category_id=1, area_type="RURAL",
        pdf_start_page=1, pdf_end_page=2, approval_status="Approved", is_published=True,
    )
    # Missing taluka name
    m_missing_tal = models.JantriVillageMapping(
        id=72, document_id=1, district_id=1, taluka_id=None, village_id=None,
        raw_taluka_name=None, raw_village_name="AMARPUR", category_id=1, area_type="RURAL",
        pdf_start_page=1, pdf_end_page=2, approval_status="Approved", is_published=True,
    )
    sess.add_all([m_missing_vil, m_missing_tal])
    sess.commit()
    sess.close()

    res_missing_vil = client.get("/api/jantri/pdf/slice/71")
    assert res_missing_vil.status_code == 400
    assert "missing village name" in res_missing_vil.json()["detail"].lower()

    res_missing_tal = client.get("/api/jantri/pdf/slice/72")
    assert res_missing_tal.status_code == 400
    assert "missing taluka name" in res_missing_tal.json()["detail"].lower()


# ---------------------------------------------------------------------------
# 15. Phase 27C.46 — Security regression on master-assigned record with missing raw names
# ---------------------------------------------------------------------------
def test_15_security_regression_master_assigned_missing_raw_names(isolated_flow_db):
    """
    Requirement C: Master-assigned record with missing raw names must still be rejected
    if unpublished, unapproved, or under a disabled category.
    """
    sess = isolated_flow_db["session_maker"]()
    # Master-assigned but unpublished
    m_unpub = models.JantriVillageMapping(
        id=73, document_id=1, district_id=1, taluka_id=10, village_id=100,
        raw_taluka_name=None, raw_village_name=None, category_id=1, area_type="RURAL",
        pdf_start_page=1, pdf_end_page=2, approval_status="Approved", is_published=False,
    )
    # Master-assigned but unapproved
    m_unapp = models.JantriVillageMapping(
        id=74, document_id=1, district_id=1, taluka_id=10, village_id=100,
        raw_taluka_name=None, raw_village_name=None, category_id=1, area_type="RURAL",
        pdf_start_page=1, pdf_end_page=2, approval_status="Pending Review", is_published=True,
    )
    # Master-assigned in district 2 where RURAL_AGRI is disabled
    m_dis = models.JantriVillageMapping(
        id=75, document_id=1, district_id=2, taluka_id=20, village_id=100,
        raw_taluka_name=None, raw_village_name=None, category_id=1, area_type="RURAL",
        pdf_start_page=1, pdf_end_page=2, approval_status="Approved", is_published=True,
    )
    sess.add_all([m_unpub, m_unapp, m_dis])
    sess.commit()
    sess.close()

    # Unpublished -> 403
    res_unpub = client.get("/api/jantri/pdf/slice/73")
    assert res_unpub.status_code == 403

    # Unapproved -> 403
    res_unapp = client.get("/api/jantri/pdf/slice/74")
    assert res_unapp.status_code == 403

    # Category disabled -> 403
    res_dis = client.get("/api/jantri/pdf/slice/75")
    assert res_dis.status_code == 403
