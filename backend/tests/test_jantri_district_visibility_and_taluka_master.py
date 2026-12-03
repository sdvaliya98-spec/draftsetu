"""
Isolated Verification Suite — Public District Visibility & Admin Taluka Master
==============================================================================
Verifies all 12 test cases inside D:\\new-phase9a-worktree against an isolated SQLite DB:
1-6. Public customer /api/jantri/districts strict published-only visibility lifecycle.
7-12. Admin Taluka Master unified PDF + Manually Added + Existing Master view, Gujarati/English
      search, district filtering, explicit PDF->Master mapping, duplicate/auto-match prevention,
      and approval/publishing safety preservation.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from backend import database, models
from backend.main import app
from backend.routers.auth import create_access_token, get_password_hash


@pytest.fixture()
def isolated_env(tmp_path):
    db_path = tmp_path / "dist_tal_vis.db"
    eng = create_engine(
        f"sqlite:///{db_path}",
        poolclass=NullPool,
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    models.Base.metadata.create_all(bind=eng)
    database.ensure_schema_up_to_date(eng)
    Sess = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    orig_engine = database.engine
    orig_sl = database.SessionLocal
    orig_override = app.dependency_overrides.get(database.get_db)

    def override_get_db():
        s = Sess()
        try:
            yield s
        finally:
            s.close()

    database.engine = eng
    database.SessionLocal = Sess
    app.dependency_overrides[database.get_db] = override_get_db

    db = Sess()
    db.add_all([
        models.JantriCategory(id=1, code="AGRICULTURE", name_gu="ખેતી", name_en="Agriculture"),
        models.JantriCategory(id=2, code="NON_AGRICULTURE", name_gu="બિન-ખેતી", name_en="Non-Agriculture"),
        models.User(
            username="admin_p9b",
            password_hash=get_password_hash("AdminPass123!"),
            is_admin=True,
            is_active=True,
            role="admin",
            can_publish_jantri=True,
        ),
        models.JantriDistrict(id=1, name_gu="જિલ્લો એક", name_en="District Alpha", code="GJ-91", is_active=True),
        models.JantriDistrict(id=2, name_gu="જિલ્લો બે", name_en="District Beta", code="GJ-92", is_active=True),
        models.JantriDistrict(id=3, name_gu="જિલ્લો ત્રણ", name_en="District Gamma", code="GJ-93", is_active=True),
        models.JantriDistrict(id=4, name_gu="જિલ્લો ચાર", name_en="District Delta", code="GJ-94", is_active=True),
        models.JantriDistrict(id=5, name_gu="જિલ્લો પાંચ", name_en="District Epsilon", code="GJ-95", is_active=True),
        models.JantriTaluka(id=10, district_id=1, name_gu="તાલુકો મૂળ", name_en="Taluka Root", aliases="TALUKA_ROOT_RAW", is_active=True),
        models.JantriTaluka(id=20, district_id=2, name_gu="તાલુકો બે", name_en="Taluka Beta", is_active=True),
        models.JantriDistrictAvailability(district_id=1, category_key="RURAL_AGRI", is_enabled=True),
        models.JantriDistrictAvailability(district_id=2, category_key="RURAL_AGRI", is_enabled=True),
        models.JantriDistrictAvailability(district_id=3, category_key="RURAL_AGRI", is_enabled=True),
        models.JantriDistrictAvailability(district_id=4, category_key="RURAL_AGRI", is_enabled=True),
        models.JantriDistrictAvailability(district_id=5, category_key="RURAL_AGRI", is_enabled=True),
    ])
    db.flush()
    db.add_all([
        models.JantriDocument(id=101, title="Doc1", file_name="d1.pdf", file_path="/tmp/d1.pdf", district_id=1, category_id=1, area_type="RURAL", total_pages=4, scanned_pages=4, scan_status="COMPLETED"),
        models.JantriDocument(id=102, title="Doc2", file_name="d2.pdf", file_path="/tmp/d2.pdf", district_id=2, category_id=1, area_type="RURAL", total_pages=4, scanned_pages=4, scan_status="COMPLETED"),
        models.JantriDocument(id=103, title="Doc3", file_name="d3.pdf", file_path="/tmp/d3.pdf", district_id=3, category_id=1, area_type="RURAL", total_pages=4, scanned_pages=4, scan_status="COMPLETED"),
        models.JantriDocument(id=105, title="Doc5", file_name="d5.pdf", file_path="/tmp/d5.pdf", district_id=5, category_id=1, area_type="RURAL", total_pages=4, scanned_pages=4, scan_status="COMPLETED"),
    ])
    db.flush()
    db.add_all([
        # District 1 -> Approved & Published
        models.JantriVillageMapping(
            id=1001, document_id=101, district_id=1, taluka_id=10, area_type="RURAL", category_id=1,
            raw_district_name="જિલ્લો એક", raw_taluka_name="TALUKA_ROOT_RAW", raw_village_name="Published Village",
            pdf_start_page=1, pdf_end_page=2, approval_status="Approved", is_published=True,
        ),
        # District 2 -> Only Draft (Auto-detected)
        models.JantriVillageMapping(
            id=1002, document_id=102, district_id=2, taluka_id=20, area_type="RURAL", category_id=1,
            raw_district_name="જિલ્લો બે", raw_taluka_name="તાલુકો બે", raw_village_name="Draft Village",
            pdf_start_page=1, pdf_end_page=1, approval_status="Auto-detected", is_published=False,
        ),
        # District 3 -> Only Pending Review
        models.JantriVillageMapping(
            id=1003, document_id=103, district_id=3, taluka_id=None, area_type="RURAL", category_id=1,
            raw_district_name="જિલ્લો ત્રણ", raw_taluka_name="PDF_UNMAPPED_TAL", raw_village_name="Pending Village",
            pdf_start_page=1, pdf_end_page=1, approval_status="Pending Review", is_published=False,
        ),
        # District 5 -> Approved but UNPUBLISHED
        models.JantriVillageMapping(
            id=1005, document_id=105, district_id=5, taluka_id=None, area_type="RURAL", category_id=1,
            raw_district_name="જિલ્લો પાંચ", raw_taluka_name="APPROVED_UNPUB_TAL", raw_village_name="Approved Unpub",
            pdf_start_page=1, pdf_end_page=1, approval_status="Approved", is_published=False,
        ),
    ])
    db.commit()
    db.close()

    try:
        yield {"eng": eng, "Sess": Sess, "client": TestClient(app)}
    finally:
        database.engine = orig_engine
        database.SessionLocal = orig_sl
        if orig_override is not None:
            app.dependency_overrides[database.get_db] = orig_override
        else:
            app.dependency_overrides.pop(database.get_db, None)
        eng.dispose()


def _admin_headers():
    return {"Authorization": f"Bearer {create_access_token({'sub': 'admin_p9b'})}"}


def test_01_02_03_04_public_districts_only_show_published(isolated_env):
    """Covers test cases 1-4: published visible; Draft, Pending, Approved-unpub, Master-only hidden."""
    client = isolated_env["client"]

    # Default call & explicit published_only=true must return ONLY District 1 (no duplicates, no unpublished leaks)
    for url in ("/api/jantri/districts?area_type=RURAL", "/api/jantri/districts?area_type=RURAL&published_only=true", "/api/jantri/districts"):
        res = client.get(url)
        assert res.status_code == 200
        rows = res.json()
        assert [r["id"] for r in rows] == [1], f"Expected only [1] on {url}, got {rows}"
        assert rows[0]["has_published_data"] is True
        assert rows[0]["published_villages_count"] == 1
        assert set(rows[0].keys()) == {"id", "name_gu", "name_en", "code", "has_published_data", "published_villages_count"}


def test_05_06_unpublish_last_and_publish_new_updates_public_dropdown_dynamically(isolated_env):
    """Covers test cases 5 & 6: unpublishing removes district; publishing adds district."""
    client = isolated_env["client"]
    headers = _admin_headers()

    # Unpublish last mapping of District 1 -> District 1 disappears
    res_unpub = client.post("/api/admin/jantri/unpublish", json={"mapping_ids": [1001]}, headers=headers)
    assert res_unpub.status_code == 200, res_unpub.text
    assert client.get("/api/jantri/districts?area_type=RURAL").json() == []

    # Publish already-approved mapping on District 5 -> District 5 appears
    res_pub = client.post("/api/admin/jantri/publish", json={"mapping_ids": [1005]}, headers=headers)
    assert res_pub.status_code == 200, res_pub.text
    rows = client.get("/api/jantri/districts?area_type=RURAL").json()
    assert [r["id"] for r in rows] == [5]


def test_07_08_09_taluka_master_shows_pdf_and_manual_with_filters_and_search(isolated_env):
    """Covers test cases 7-9: both PDF Extracted & Manually Added visible, never hidden, Gujarati/English search & district filter."""
    client = isolated_env["client"]
    Sess = isolated_env["Sess"]
    headers = _admin_headers()

    # Add a PDF-extracted TALUKA staging row matching same spelling as existing Master? Still NOT auto-assigned!
    db = Sess()
    db.add(models.JantriMasterStaging(
        document_id=103,
        entity_type="TALUKA",
        raw_name_gu="PDF_UNMAPPED_TAL",
        raw_name_en="Pdf Unmapped Taluka",
        suggested_parent_id=3,
        matched_master_id=None,
        match_type="NEW",
        status="PENDING",
    ))
    # Also add PDF staging with EXACT same spelling as Existing Master in District 1 ("Taluka Root") -> must stay Pending Mapping (no auto-assign!)
    db.add(models.JantriMasterStaging(
        document_id=101,
        entity_type="TALUKA",
        raw_name_gu="Taluka Root",
        raw_name_en="Taluka Root",
        suggested_parent_id=1,
        matched_master_id=None,
        match_type="NEW",
        status="PENDING",
    ))
    db.commit()
    db.close()

    # Admin manually adds a new Taluka in District 4 (zero PDFs / zero mappings)
    r_create = client.post(
        "/api/admin/jantri/masters/talukas",
        json={"district_id": 4, "name_gu": "મેન્યુઅલ તાલુકો", "name_en": "Manual Taluka Delta", "aliases": "MAN_DELTA"},
        headers=headers,
    )
    assert r_create.status_code == 200, r_create.text
    assert r_create.json()["source_type"] == "MANUALLY_ADDED"

    # List ALL sources in Admin Taluka Master
    res = client.get("/api/admin/jantri/masters/talukas?include_pdf_extracted=true", headers=headers)
    assert res.status_code == 200
    all_rows = res.json()

    sources = {r["source_type"] for r in all_rows}
    assert {"PDF_EXTRACTED", "MANUALLY_ADDED", "EXISTING_MASTER"}.issubset(sources)

    # Manually added Taluka with 0 mappings is visible
    man_rows = [r for r in all_rows if r["name_en"] == "Manual Taluka Delta"]
    assert len(man_rows) == 1
    assert man_rows[0]["source_label"] == "Manually Added"
    assert man_rows[0]["mapping_count"] == 0

    # PDF-extracted rows visible with accurate Pending Mapping & counts (NOT auto-assigned even if spelling matches!)
    pdf_same_spell = [r for r in all_rows if r["source_type"] == "PDF_EXTRACTED" and r["name_gu"] == "Taluka Root"]
    assert len(pdf_same_spell) == 1
    assert pdf_same_spell[0]["mapping_status"] == "PENDING_MAPPING"
    assert pdf_same_spell[0]["matched_master_id"] is None

    pdf_d3 = [r for r in all_rows if r["source_type"] == "PDF_EXTRACTED" and r["raw_taluka_name"] == "PDF_UNMAPPED_TAL"]
    assert len(pdf_d3) == 1
    assert pdf_d3[0]["village_count"] == 1
    assert pdf_d3[0]["mapping_count"] == 1

    # District filter (district_id=4) -> only Manual Taluka Delta
    res_d4 = client.get("/api/admin/jantri/masters/talukas?include_pdf_extracted=true&district_id=4", headers=headers)
    assert [r["name_en"] for r in res_d4.json()] == ["Manual Taluka Delta"]

    # Gujarati search works
    res_gu = client.get("/api/admin/jantri/masters/talukas?include_pdf_extracted=true&search=મેન્યુઅલ", headers=headers)
    assert [r["name_en"] for r in res_gu.json()] == ["Manual Taluka Delta"]

    # English search works across BOTH PDF & Master
    res_en = client.get("/api/admin/jantri/masters/talukas?include_pdf_extracted=true&search=Pdf Unmapped", headers=headers)
    assert [r["raw_taluka_name"] for r in res_en.json()] == ["PDF_UNMAPPED_TAL"]


def test_10_11_12_pdf_taluka_mapping_preserves_raw_prevents_dups_and_protects_approval(isolated_env):
    """Covers test cases 10-12: raw PDF names preserved, no duplicates via alias/existing, no auto-approve/publish."""
    client = isolated_env["client"]
    Sess = isolated_env["Sess"]
    headers = _admin_headers()

    # Duplicate manual creation matching alias ("TALUKA_ROOT_RAW" or English "Taluka Root") must fail without duplicate
    dup_res = client.post(
        "/api/admin/jantri/masters/talukas",
        json={"district_id": 1, "name_gu": "અન્ય નામ", "name_en": "Taluka Root"},
        headers=headers,
    )
    assert dup_res.status_code == 400

    # Create a canonical Master Taluka in District 3 ("તાલુકો ગામા", "Taluka Gamma")
    m_res = client.post(
        "/api/admin/jantri/masters/talukas",
        json={"district_id": 3, "name_gu": "તાલુકો ગામા", "name_en": "Taluka Gamma"},
        headers=headers,
    )
    assert m_res.status_code == 200
    gamma_tal_id = m_res.json()["id"]

    # Admin explicitly maps PDF raw Taluka "PDF_UNMAPPED_TAL" -> existing Master Taluka gamma_tal_id
    map_res = client.post(
        "/api/admin/jantri/masters/talukas/map-pdf",
        json={
            "document_id": 103,
            "raw_taluka_name": "PDF_UNMAPPED_TAL",
            "target_taluka_id": gamma_tal_id,
        },
        headers=headers,
    )
    assert map_res.status_code == 200, map_res.text
    assert map_res.json()["updated_mappings_count"] == 1
    assert map_res.json()["created_new_master"] is False

    # Mapping via create_new_master=True when spelling matches existing Master/Alias reuses existing without duplicate
    db = Sess()
    before_tal_count = db.query(models.JantriTaluka).filter_by(district_id=3).count()
    mapping_1003 = db.query(models.JantriVillageMapping).filter_by(id=1003).first()
    # Raw PDF text, page range, approval_status, and is_published remain untouched!
    assert mapping_1003.taluka_id == gamma_tal_id
    assert mapping_1003.raw_taluka_name == "PDF_UNMAPPED_TAL"
    assert mapping_1003.raw_district_name == "જિલ્લો ત્રણ"
    assert mapping_1003.raw_village_name == "Pending Village"
    assert (mapping_1003.pdf_start_page, mapping_1003.pdf_end_page) == (1, 1)
    assert mapping_1003.approval_status == "Pending Review"
    assert mapping_1003.is_published is False
    db.close()

    dedup_map_res = client.post(
        "/api/admin/jantri/masters/talukas/map-pdf",
        json={
            "document_id": 103,
            "raw_taluka_name": "PDF_UNMAPPED_TAL",
            "create_new_master": True,
            "district_id": 3,
            "name_gu": "તાલુકો ગામા",
            "name_en": "Taluka Gamma",
        },
        headers=headers,
    )
    assert dedup_map_res.status_code == 200
    assert dedup_map_res.json()["created_new_master"] is False

    db = Sess()
    after_tal_count = db.query(models.JantriTaluka).filter_by(district_id=3).count()
    total_m = db.query(models.JantriVillageMapping).filter_by(document_id=103).count()
    db.close()
    assert after_tal_count == before_tal_count
    assert total_m == 1

    # Unapproved mapping 1003 MUST STILL be blocked from publishing and customer API visibility
    pub_unapproved = client.post("/api/admin/jantri/publish", json={"mapping_ids": [1003]}, headers=headers)
    assert pub_unapproved.status_code == 400
    pub_dists = [r["id"] for r in client.get("/api/jantri/districts?area_type=RURAL").json()]
    assert 3 not in pub_dists


def test_13_land_type_agriculture_vs_non_agriculture_district_filtering(isolated_env):
    """
    Phase 9B.1: Strict Land Type filtering on /api/jantri/districts and /api/jantri/talukas:
    - District 1: AGRICULTURE only (even if RURAL_NA availability is False or NA is unpublished)
    - District 2: NON_AGRICULTURE only
    - District 4: BOTH AGRICULTURE & NON_AGRICULTURE published & enabled
    - Admin ?all=true still accesses all Master districts.
    """
    client = isolated_env["client"]
    Sess = isolated_env["Sess"]
    headers = _admin_headers()

    db = Sess()
    # Enable RURAL_NA on districts 2 and 4; leave 1 disabled or unpublished for NA
    db.add_all([
        models.JantriDistrictAvailability(district_id=2, category_key="RURAL_NA", is_enabled=True),
        models.JantriDistrictAvailability(district_id=4, category_key="RURAL_NA", is_enabled=True),
        models.JantriTaluka(id=21, district_id=2, name_gu="તાલુકો બે NA", name_en="Taluka Beta NA", is_active=True),
        models.JantriTaluka(id=40, district_id=4, name_gu="તાલુકો ચાર", name_en="Taluka Delta", is_active=True),
        models.JantriDocument(id=104, title="Doc4NA", file_name="d4na.pdf", file_path="/tmp/d4.pdf", district_id=4, category_id=2, area_type="RURAL", total_pages=2, scanned_pages=2, scan_status="COMPLETED"),
        # District 2: published NON_AGRICULTURE only
        models.JantriVillageMapping(
            id=2002, document_id=102, district_id=2, taluka_id=21, area_type="RURAL", category_id=2,
            raw_district_name="જિલ્લો બે", raw_taluka_name="તાલુકો બે NA", raw_village_name="NA Only Village",
            pdf_start_page=2, pdf_end_page=2, approval_status="Approved", is_published=True,
        ),
        # District 4: published BOTH AGRICULTURE and NON_AGRICULTURE
        models.JantriVillageMapping(
            id=2004, document_id=104, district_id=4, taluka_id=40, area_type="RURAL", category_id=1,
            raw_district_name="જિલ્લો ચાર", raw_taluka_name="તાલુકો ચાર", raw_village_name="Delta Agri",
            pdf_start_page=1, pdf_end_page=1, approval_status="Approved", is_published=True,
        ),
        models.JantriVillageMapping(
            id=2005, document_id=104, district_id=4, taluka_id=40, area_type="RURAL", category_id=2,
            raw_district_name="જિલ્લો ચાર", raw_taluka_name="તાલુકો ચાર", raw_village_name="Delta NonAgri",
            pdf_start_page=2, pdf_end_page=2, approval_status="Approved", is_published=True,
        ),
    ])
    db.commit()
    db.close()

    # AGRICULTURE: District 1 (Agri only) and District 4 (Both) -> NOT District 2 (NA only), NOT District 3/5 (unpublished)
    agri_rows = client.get("/api/jantri/districts?area_type=RURAL&category_code=AGRICULTURE&published_only=true").json()
    assert sorted(r["id"] for r in agri_rows) == [1, 4]

    # NON_AGRICULTURE: District 2 (NA only) and District 4 (Both) -> NOT District 1 (Agri only)
    na_rows = client.get("/api/jantri/districts?area_type=RURAL&category_code=NON_AGRICULTURE&published_only=true").json()
    assert sorted(r["id"] for r in na_rows) == [2, 4]

    # /api/jantri/talukas respects category_code on District 2
    assert [t["id"] for t in client.get("/api/jantri/talukas?district_id=2&area_type=RURAL&category_code=AGRICULTURE&published_only=true").json()] == []
    assert [t["id"] for t in client.get("/api/jantri/talukas?district_id=2&area_type=RURAL&category_code=NON_AGRICULTURE&published_only=true").json()] == [21]

    # Unpublishing District 2's last NA mapping hides District 2 from NON_AGRICULTURE immediately
    assert client.post("/api/admin/jantri/unpublish", json={"mapping_ids": [2002]}, headers=headers).status_code == 200
    na_after = client.get("/api/jantri/districts?area_type=RURAL&category_code=NON_AGRICULTURE&published_only=true").json()
    assert [r["id"] for r in na_after] == [4]

    # Admin API (?all=true) still returns all 5 Master districts
    admin_all = client.get("/api/jantri/districts?all=true").json()
    assert len(admin_all) == 5
