"""
Phase 6C — Jantri PDF Slice Authorization & Missing-File Security Tests
========================================================================
Uses an isolated temporary SQLite database and temporary PDF/slice directories.
Never touches real Jantri records, scanner code, or production state.
"""

import os
import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.main import app
from backend import database, models
from backend.routers import jantri as jantri_router
from backend.routers.auth import create_access_token, get_password_hash


@pytest.fixture()
def slice_auth_env(tmp_path, monkeypatch):
    db_path = tmp_path / "slice_auth.db"
    slices_dir = tmp_path / "slices"
    slices_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(jantri_router, "SLICES_DIR", str(slices_dir))

    eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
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

    # Create a real 2-page valid PDF inside tmp_path
    real_pdf = tmp_path / "valid_secret_source.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.add_blank_page(width=200, height=200)
    with open(real_pdf, "wb") as f:
        writer.write(f)

    missing_pdf = tmp_path / "private_missing_folder" / "secret_missing.pdf"

    db = Sess()
    d_enabled = models.JantriDistrict(id=1, name_gu="અમદાવાદ", name_en="Ahmedabad", code="GJ-01", is_active=True, is_deleted=False)
    d_disabled = models.JantriDistrict(id=2, name_gu="બોટાદ", name_en="Botad", code="GJ-33", is_active=True, is_deleted=False)
    t1 = models.JantriTaluka(id=10, district_id=1, name_gu="દસ્ક્રોઈ", name_en="Daskroi", is_active=True, is_deleted=False)
    v1 = models.JantriVillage(id=100, taluka_id=10, name_gu="થલતેજ", name_en="Thaltej", is_active=True, is_deleted=False)
    cat = models.JantriCategory(id=1, code="AGRICULTURE", name_gu="ખેતી", name_en="Agriculture")
    avail_on = models.JantriDistrictAvailability(
        district_id=1, category_key="RURAL_AGRI", is_enabled=True
    )
    avail_off = models.JantriDistrictAvailability(
        district_id=2, category_key="RURAL_AGRI", is_enabled=False
    )
    admin_user = models.User(
        username="p6c_admin",
        password_hash=get_password_hash("AdminPass123!"),
        is_admin=True,
        is_active=True,
        role="admin",
        can_publish_jantri=True,
    )
    doc_real = models.JantriDocument(
        id=1,
        title="Valid Real Doc",
        file_name="valid.pdf",
        file_path=str(real_pdf),
        district_id=1,
        category_id=1,
        area_type="RURAL",
        total_pages=2,
        scanned_pages=2,
        scan_status="COMPLETED",
        is_published=True,
    )
    doc_missing = models.JantriDocument(
        id=2,
        title="Missing File Doc",
        file_name="missing.pdf",
        file_path=str(missing_pdf),
        district_id=1,
        category_id=1,
        area_type="RURAL",
        total_pages=2,
        scanned_pages=2,
        scan_status="COMPLETED",
        is_published=False,
    )
    db.add_all([d_enabled, d_disabled, t1, v1, cat, avail_on, avail_off, admin_user, doc_real, doc_missing])
    db.flush()

    db.add_all([
        # 1: Publicly permitted + existing file -> Admin 200, Public 200
        models.JantriVillageMapping(
            id=1, document_id=1, district_id=1, taluka_id=10, village_id=100,
            area_type="RURAL", raw_taluka_name="દસ્ક્રોઈ", raw_village_name="થલતેજ",
            category_id=1, pdf_start_page=1, pdf_end_page=1,
            approval_status="Approved", is_published=True,
        ),
        # 2: Unpublished + existing file -> Admin 200, Public 403
        models.JantriVillageMapping(
            id=2, document_id=1, district_id=1, taluka_id=10, village_id=100,
            area_type="RURAL", raw_taluka_name="દસ્ક્રોઈ", raw_village_name="અપ્રકાશિત",
            category_id=1, pdf_start_page=2, pdf_end_page=2,
            approval_status="Pending Review", is_published=False,
        ),
        # 3: Unpublished + MISSING file -> Admin 404, Public 403 (must NOT leak 404)
        models.JantriVillageMapping(
            id=3, document_id=2, district_id=1, taluka_id=10, village_id=100,
            area_type="RURAL", raw_taluka_name="દસ્ક્રોઈ", raw_village_name="ખાનગી",
            category_id=1, pdf_start_page=1, pdf_end_page=1,
            approval_status="Pending Review", is_published=False,
        ),
        # 4: Published + Approved + COMPLETED + Enabled + MISSING file -> Admin 404, Public 404
        models.JantriVillageMapping(
            id=4, document_id=2, district_id=1, taluka_id=10, village_id=100,
            area_type="RURAL", raw_taluka_name="દસ્ક્રોઈ", raw_village_name="ગુમ ફાઇલ",
            category_id=1, pdf_start_page=1, pdf_end_page=1,
            approval_status="Approved", is_published=True,
        ),
        # 5: Published + Approved + DISABLED district category + MISSING file -> Admin 404, Public 403
        models.JantriVillageMapping(
            id=5, document_id=2, district_id=2, taluka_id=None, village_id=None,
            area_type="RURAL", raw_taluka_name="બોટાદ", raw_village_name="બંધ કેટેગરી",
            category_id=1, pdf_start_page=1, pdf_end_page=1,
            approval_status="Approved", is_published=True,
        ),
    ])
    db.commit()
    db.close()

    try:
        yield {"missing_pdf_str": str(missing_pdf), "real_pdf_str": str(real_pdf)}
    finally:
        database.engine = orig_engine
        database.SessionLocal = orig_sl
        if orig_override is not None:
            app.dependency_overrides[database.get_db] = orig_override
        else:
            app.dependency_overrides.pop(database.get_db, None)
        eng.dispose()


def _admin_headers():
    token = create_access_token(data={"sub": "p6c_admin"})
    return {"Authorization": f"Bearer {token}"}


def test_admin_can_access_published_and_unpublished_slices(slice_auth_env):
    client = TestClient(app)
    res_pub = client.get("/api/jantri/pdf/slice/1", headers=_admin_headers())
    assert res_pub.status_code == 200
    assert res_pub.headers["content-type"] == "application/pdf"
    assert res_pub.content.startswith(b"%PDF")

    res_unpub = client.get("/api/jantri/pdf/slice/2", headers=_admin_headers())
    assert res_unpub.status_code == 200
    assert res_unpub.headers["content-type"] == "application/pdf"
    assert res_unpub.content.startswith(b"%PDF")


def test_public_can_access_published_slice_only(slice_auth_env):
    client = TestClient(app)
    res_ok = client.get("/api/jantri/pdf/slice/1")
    assert res_ok.status_code == 200
    assert res_ok.headers["content-type"] == "application/pdf"
    assert res_ok.content.startswith(b"%PDF")

    res_blocked = client.get("/api/jantri/pdf/slice/2")
    assert res_blocked.status_code == 403
    assert slice_auth_env["real_pdf_str"] not in res_blocked.text


def test_missing_pdf_returns_403_for_unauthorized_and_404_for_authorized(slice_auth_env):
    client = TestClient(app)
    missing_path = slice_auth_env["missing_pdf_str"]

    # Unpublished mapping with missing file: unauthorized MUST get 403 (never 404)
    res_unauth_unpub = client.get("/api/jantri/pdf/slice/3")
    assert res_unauth_unpub.status_code == 403
    assert missing_path not in res_unauth_unpub.text
    assert "private_missing_folder" not in res_unauth_unpub.text

    # Disabled district category with missing file: unauthorized MUST get 403 (never 404)
    res_unauth_disabled = client.get("/api/jantri/pdf/slice/5")
    assert res_unauth_disabled.status_code == 403
    assert missing_path not in res_unauth_disabled.text

    # Authorized Admin on missing PDF -> 404 without exposing server filesystem path
    res_admin_missing = client.get("/api/jantri/pdf/slice/3", headers=_admin_headers())
    assert res_admin_missing.status_code == 404
    assert missing_path not in res_admin_missing.text
    assert "private_missing_folder" not in res_admin_missing.text

    # Authorized Public user on genuinely permitted mapping with missing PDF -> 404 without exposing path
    res_pub_missing = client.get("/api/jantri/pdf/slice/4")
    assert res_pub_missing.status_code == 404
    assert missing_path not in res_pub_missing.text
    assert "private_missing_folder" not in res_pub_missing.text
