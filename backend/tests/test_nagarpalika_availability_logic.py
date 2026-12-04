"""
Phase 12D.13 — Nagarpalika Availability Logic Verification Suite
=================================================================
Uses isolated temporary SQLite databases only. Never connects to Production
or modifies any existing mapping / publishing / district-master records.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from backend import database, models
from backend.main import app
from backend.routers.auth import create_access_token, get_password_hash
from backend.services import jantri_master


@pytest.fixture
def np_avail_env(tmp_path):
    db_path = tmp_path / "np_availability.db"
    eng = create_engine(
        f"sqlite:///{str(db_path).replace(chr(92), '/')}",
        poolclass=NullPool,
        connect_args={"check_same_thread": False},
    )
    models.Base.metadata.create_all(bind=eng)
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

    with Sess() as db:
        db.add_all([
            models.JantriDistrict(id=1, name_gu="ભાવનગર", name_en="Bhavnagar", code="GJ-04", is_active=True, is_deleted=False),
            models.JantriDistrict(id=2, name_gu="અમદાવાદ", name_en="Ahmedabad", code="GJ-01", is_active=True, is_deleted=False),
            models.JantriDistrict(id=3, name_gu="અમરેલી", name_en="Amreli", code="GJ-14", is_active=True, is_deleted=False),
            models.JantriDistrict(id=4, name_gu="રાજકોટ", name_en="Rajkot", code="GJ-03", is_active=True, is_deleted=False),
            models.JantriCategory(id=1, code="AGRICULTURE", name_gu="ખેતી", name_en="Agriculture"),
            models.JantriCategory(id=2, code="NON_AGRICULTURE", name_gu="બિન-ખેતી", name_en="Non-Agriculture"),
            models.JantriCategory(id=3, code="COMBINED", name_gu="સંયુક્ત", name_en="Combined"),
            models.JantriCategory(id=4, code="URBAN_RATES", name_gu="શહેરી દર", name_en="Urban Rates"),
            models.User(
                username="np_admin",
                password_hash=get_password_hash("AdminPass123!"),
                is_admin=True,
                is_active=True,
                role="admin",
                can_publish_jantri=True,
            ),
            # Bhavnagar: NAGARPALIKA_NA enabled=True, NAGARPALIKA_COMBINED enabled=False (the exact mismatch)
            models.JantriDistrictAvailability(district_id=1, category_key="NAGARPALIKA_NA", is_enabled=True),
            models.JantriDistrictAvailability(district_id=1, category_key="NAGARPALIKA_COMBINED", is_enabled=False),
            # Ahmedabad: CORPORATION_URBAN enabled=True, RURAL_AGRI enabled=True, RURAL_NA enabled=True
            models.JantriDistrictAvailability(district_id=2, category_key="CORPORATION_URBAN", is_enabled=True),
            models.JantriDistrictAvailability(district_id=2, category_key="RURAL_AGRI", is_enabled=True),
            models.JantriDistrictAvailability(district_id=2, category_key="RURAL_NA", is_enabled=True),
            # Amreli: NAGARPALIKA_NA enabled=True with actual published NON_AGRICULTURE mappings
            models.JantriDistrictAvailability(district_id=3, category_key="NAGARPALIKA_NA", is_enabled=True),
            models.JantriDistrictAvailability(district_id=3, category_key="NAGARPALIKA_COMBINED", is_enabled=False),
            # Rajkot: RURAL_AGRI explicitly disabled=False (even if published, must stay blocked)
            models.JantriDistrictAvailability(district_id=4, category_key="RURAL_AGRI", is_enabled=False),
        ])
        db.commit()

    try:
        yield {"eng": eng, "Sess": Sess, "client": TestClient(app)}
    finally:
        if orig_override is not None:
            app.dependency_overrides[database.get_db] = orig_override
        else:
            app.dependency_overrides.pop(database.get_db, None)
        database.engine = orig_engine
        database.SessionLocal = orig_sl
        eng.dispose()


def test_01_08_published_bhavnagar_combined_exposed_under_combined_and_db_untouched(np_avail_env):
    """
    1. Published Bhavnagar Nagarpalika COMBINED (8 rows) appear under COMBINED availability
       even when jantri_district_availability enabled NAGARPALIKA_NA instead of NAGARPALIKA_COMBINED.
    8. Existing 8 Bhavnagar COMBINED mapping rows and availability table rows are untouched.
    """
    Sess = np_avail_env["Sess"]
    client = np_avail_env["client"]

    with Sess() as db:
        doc = models.JantriDocument(
            id=10, title="BHAVNAGAR-NP", file_name="bhavnagar_np.pdf", file_path="dummy_bhavnagar.pdf",
            district_id=1, category_id=2, area_type="NAGARPALIKA", local_body="MAHUVA",
            total_pages=20, scanned_pages=20, scan_status="COMPLETED", is_published=True,
        )
        db.add(doc)
        db.flush()
        for i in range(1, 9):
            db.add(models.JantriVillageMapping(
                id=100 + i,
                document_id=10,
                district_id=1,
                area_type="NAGARPALIKA",
                local_body="MAHUVA",
                raw_village_name=f"Mahuva_Ward_{i}",
                category_id=3,  # COMBINED
                pdf_start_page=i,
                pdf_end_page=i,
                approval_status="Approved",
                is_published=True,
            ))
        db.commit()

    # Public districts endpoint includes Bhavnagar under NAGARPALIKA + COMBINED
    r_dist = client.get("/api/jantri/districts", params={"area_type": "NAGARPALIKA", "published_only": True})
    assert r_dist.status_code == 200
    assert any(d["id"] == 1 and d["published_villages_count"] == 8 for d in r_dist.json())

    # Public district availability summary shows nagarpalika available with 8 published rows
    r_av = client.get("/api/jantri/district-availability", params={"district_id": 1})
    assert r_av.status_code == 200
    av_data = r_av.json()
    assert av_data["nagarpalika"]["is_enabled"] is True
    assert av_data["nagarpalika"]["is_available"] is True
    assert av_data["nagarpalika"]["published_count"] == 8

    # Public categories exposes COMBINED (not NON_AGRICULTURE)
    r_cats = client.get("/api/jantri/categories", params={"district_id": 1, "area_type": "NAGARPALIKA"})
    assert r_cats.status_code == 200
    cats = {c["code"]: c for c in r_cats.json()}
    assert cats["COMBINED"]["is_available"] is True
    assert cats["COMBINED"]["published_count"] == 8
    assert "NON_AGRICULTURE" not in cats

    # Admin matrix counts all 8 under NAGARPALIKA_COMBINED (0 under NAGARPALIKA_NA)
    token = create_access_token({"sub": "np_admin"})
    r_mat = client.get(
        "/api/admin/jantri/availability-matrix",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r_mat.status_code == 200
    items = r_mat.json()
    bhav = next(d for d in items if d["district_id"] == 1)
    assert bhav["categories"]["NAGARPALIKA_COMBINED"]["published_count"] == 8
    assert bhav["categories"]["NAGARPALIKA_COMBINED"]["is_enabled"] is True
    assert bhav["categories"]["NAGARPALIKA_NA"]["published_count"] == 0

    # Verify DB rows were NEVER mutated
    with Sess() as db:
        rows = db.query(models.JantriVillageMapping).filter_by(district_id=1).all()
        assert len(rows) == 8
        assert all(m.category_id == 3 and m.area_type == "NAGARPALIKA" and m.is_published is True for m in rows)
        av_comb = db.query(models.JantriDistrictAvailability).filter_by(district_id=1, category_key="NAGARPALIKA_COMBINED").first()
        av_na = db.query(models.JantriDistrictAvailability).filter_by(district_id=1, category_key="NAGARPALIKA_NA").first()
        assert av_comb.is_enabled is False
        assert av_na.is_enabled is True


def test_02_07_unpublished_combined_mappings_excluded_from_public(np_avail_env):
    """2 & 7. Unpublished Nagarpalika COMBINED mappings are excluded from public availability."""
    Sess = np_avail_env["Sess"]
    client = np_avail_env["client"]

    with Sess() as db:
        doc = models.JantriDocument(
            id=11, title="BHAVNAGAR-DRAFT", file_name="draft_np.pdf", file_path="dummy_draft.pdf",
            district_id=1, category_id=3, area_type="NAGARPALIKA", local_body="PALITANA",
            total_pages=5, scanned_pages=5, scan_status="COMPLETED", is_published=False,
        )
        db.add(doc)
        db.flush()
        db.add(models.JantriVillageMapping(
            id=201, document_id=11, district_id=1, area_type="NAGARPALIKA", local_body="PALITANA",
            raw_village_name="Palitana_Draft_1", category_id=3, pdf_start_page=1, pdf_end_page=1,
            approval_status="Approved", is_published=False,
        ))
        db.commit()

    r_dist = client.get("/api/jantri/districts", params={"area_type": "NAGARPALIKA", "published_only": True})
    assert r_dist.status_code == 200
    assert r_dist.json() == []

    r_av = client.get("/api/jantri/district-availability", params={"district_id": 1})
    assert r_av.status_code == 200
    assert r_av.json()["nagarpalika"]["is_available"] is False
    assert r_av.json()["nagarpalika"]["published_count"] == 0


def test_03_nagarpalika_na_behavior_unchanged(np_avail_env):
    """3. Existing Nagarpalika NON_AGRICULTURE works unchanged when NA mappings are published."""
    Sess = np_avail_env["Sess"]
    client = np_avail_env["client"]

    with Sess() as db:
        doc = models.JantriDocument(
            id=12, title="AMRELI-NP-NA", file_name="amreli_np_na.pdf", file_path="dummy_amreli_na.pdf",
            district_id=3, category_id=2, area_type="NAGARPALIKA", local_body="BAGASARA",
            total_pages=5, scanned_pages=5, scan_status="COMPLETED", is_published=True,
        )
        db.add(doc)
        db.flush()
        db.add(models.JantriVillageMapping(
            id=301, document_id=12, district_id=3, area_type="NAGARPALIKA", local_body="BAGASARA",
            raw_village_name="Bagasara_NA_1", category_id=2, pdf_start_page=1, pdf_end_page=1,
            approval_status="Approved", is_published=True,
        ))
        db.commit()

    r_cats = client.get("/api/jantri/categories", params={"district_id": 3, "area_type": "NAGARPALIKA"})
    assert r_cats.status_code == 200
    cats = {c["code"]: c for c in r_cats.json()}
    assert cats["NON_AGRICULTURE"]["is_available"] is True
    assert cats["NON_AGRICULTURE"]["published_count"] == 1
    assert cats["COMBINED"]["is_available"] is False


def test_04_05_06_corporation_and_rural_agri_na_unchanged(np_avail_env):
    """4, 5 & 6. Corporation, Rural Agriculture, Rural Non-Agriculture, and disabled Rural stay unchanged."""
    Sess = np_avail_env["Sess"]
    client = np_avail_env["client"]

    with Sess() as db:
        t_ahm = models.JantriTaluka(id=20, district_id=2, name_gu="દસ્ક્રોઈ", name_en="Daskroi", is_active=True, is_deleted=False)
        v_ahm = models.JantriVillage(id=200, taluka_id=20, name_gu="બોપલ", name_en="Bopal", is_active=True, is_deleted=False)
        t_raj = models.JantriTaluka(id=40, district_id=4, name_gu="લોધિકા", name_en="Lodhika", is_active=True, is_deleted=False)
        v_raj = models.JantriVillage(id=400, taluka_id=40, name_gu="મેટોડા", name_en="Metoda", is_active=True, is_deleted=False)
        db.add_all([t_ahm, v_ahm, t_raj, v_raj])
        db.add_all([
            models.JantriDocument(id=20, title="CORP", file_name="corp.pdf", file_path="c.pdf", district_id=2, category_id=4, area_type="CORPORATION", local_body="AMC", total_pages=5, scanned_pages=5, scan_status="COMPLETED", is_published=True),
            models.JantriDocument(id=21, title="AGRI", file_name="agri.pdf", file_path="a.pdf", district_id=2, category_id=1, area_type="RURAL", total_pages=5, scanned_pages=5, scan_status="COMPLETED", is_published=True),
            models.JantriDocument(id=22, title="NA", file_name="na.pdf", file_path="n.pdf", district_id=2, category_id=2, area_type="RURAL", total_pages=5, scanned_pages=5, scan_status="COMPLETED", is_published=True),
            models.JantriDocument(id=23, title="RAJ-DIS", file_name="raj.pdf", file_path="r.pdf", district_id=4, category_id=1, area_type="RURAL", total_pages=5, scanned_pages=5, scan_status="COMPLETED", is_published=True),
        ])
        db.flush()
        db.add_all([
            models.JantriVillageMapping(id=401, document_id=20, district_id=2, area_type="CORPORATION", local_body="AMC", raw_village_name="Bodakdev", category_id=4, pdf_start_page=1, pdf_end_page=1, approval_status="Approved", is_published=True),
            models.JantriVillageMapping(id=402, document_id=21, district_id=2, taluka_id=20, village_id=200, area_type="RURAL", raw_village_name="Bopal", category_id=1, pdf_start_page=1, pdf_end_page=1, approval_status="Approved", is_published=True),
            models.JantriVillageMapping(id=403, document_id=22, district_id=2, taluka_id=20, village_id=200, area_type="RURAL", raw_village_name="Bopal", category_id=2, pdf_start_page=2, pdf_end_page=2, approval_status="Approved", is_published=True),
            models.JantriVillageMapping(id=404, document_id=23, district_id=4, taluka_id=40, village_id=400, area_type="RURAL", raw_village_name="Metoda", category_id=1, pdf_start_page=1, pdf_end_page=1, approval_status="Approved", is_published=True),
        ])
        db.commit()

    r_ahm = client.get("/api/jantri/district-availability", params={"district_id": 2})
    assert r_ahm.status_code == 200
    d2 = r_ahm.json()
    assert d2["rural"]["agriculture"]["is_available"] is True
    assert d2["rural"]["non_agriculture"]["is_available"] is True
    assert d2["corporation"]["is_available"] is True

    # Disabled Rural district (Rajkot) stays hidden publicly even with published row
    r_raj = client.get("/api/jantri/district-availability", params={"district_id": 4})
    assert r_raj.status_code == 200
    assert r_raj.json()["rural"]["agriculture"]["is_available"] is False
