"""
Phase 27C.20 — Isolated Tests: Manual Jantri Mapping & Undo APIs
==================================================================
Uses temporary SQLite databases only. Never touches local or production DB.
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
def isolated_api_db():
    tmp_dir = tempfile.mkdtemp(prefix="phase27c20_api_")
    db_path = os.path.join(tmp_dir, "test_manual_api.db")
    eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    models.Base.metadata.create_all(bind=eng)
    Sess = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    db = Sess()
    # Districts
    db.add(models.JantriDistrict(id=1, name_gu="અમદાવાદ", name_en="Ahmedabad", code="GJ-01"))
    db.add(models.JantriDistrict(id=14, name_gu="અમરેલી", name_en="Amreli", code="GJ-14"))
    # Talukas
    db.add(models.JantriTaluka(id=10, district_id=1, name_gu="દસ્ક્રોઈ", name_en="Daskroi", is_active=True, is_deleted=False))
    db.add(models.JantriTaluka(id=11, district_id=1, name_gu="સાણંદ", name_en="Sanand", is_active=True, is_deleted=False))
    db.add(models.JantriTaluka(id=20, district_id=14, name_gu="અમરેલી", name_en="Amreli", is_active=True, is_deleted=False))
    db.add(models.JantriTaluka(id=12, district_id=1, name_gu="નિષ્ક્રિય", name_en="InactiveTaluka", is_active=False, is_deleted=False))
    db.add(models.JantriTaluka(id=13, district_id=1, name_gu="રદ", name_en="DeletedTaluka", is_active=True, is_deleted=True))
    # Villages
    db.add(models.JantriVillage(id=100, taluka_id=10, name_gu="પાલડી-કાંકજ", name_en="PALDI-KANKAJ", is_active=True, is_deleted=False))
    db.add(models.JantriVillage(id=101, taluka_id=11, name_gu="બાવળા-અન્ય", name_en="OTHER_TALUKA_V", is_active=True, is_deleted=False))
    db.add(models.JantriVillage(id=102, taluka_id=10, name_gu="નિષ્ક્રિય-ગામ", name_en="InactiveVil", is_active=False, is_deleted=False))
    db.add(models.JantriVillage(id=103, taluka_id=10, name_gu="રદ-ગામ", name_en="DeletedVil", is_active=True, is_deleted=True))
    db.add(models.JantriCategory(id=1, code="AGRICULTURE", name_gu="ખેતી", name_en="Agriculture"))
    # Users
    db.add(models.User(
        id=1, username="manual_admin", password_hash=get_password_hash("AdminPass123!"),
        is_admin=True, is_active=True, role="admin", can_publish_jantri=False,
    ))
    db.add(models.User(
        id=2, username="normal_user", password_hash=get_password_hash("UserPass123!"),
        is_admin=False, is_active=True, role="user", can_publish_jantri=False,
    ))
    # Documents & Mappings
    doc = models.JantriDocument(
        id=1, title="AHM-TEST", file_name="ahm.pdf", file_path="ahm.pdf",
        district_id=1, category_id=1, area_type="RURAL", total_pages=2, scan_status="COMPLETED",
    )
    other_doc = models.JantriDocument(
        id=2, title="OTHER-DOC", file_name="other.pdf", file_path="other.pdf",
        district_id=1, category_id=1, area_type="RURAL", total_pages=1, scan_status="COMPLETED", is_published=True,
    )
    db.add_all([doc, other_doc])
    db.flush()
    db.add(models.JantriVillageMapping(
        id=1, document_id=1, district_id=1, taluka_id=None, village_id=None,
        raw_district_name="AHMEDABAD", raw_taluka_name="DASKROI (RURAL)", raw_village_name="PALDI-KANKAJ",
        category_id=1, pdf_start_page=1, pdf_end_page=1,
        approval_status="Pending Review", is_published=False,
    ))
    db.add(models.JantriVillageMapping(
        id=2, document_id=2, district_id=1, taluka_id=10, village_id=100,
        raw_district_name="AHMEDABAD", raw_taluka_name="DASKROI", raw_village_name="EXISTING",
        category_id=1, pdf_start_page=1, pdf_end_page=1,
        approval_status="Approved", is_published=True,
    ))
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
        yield Sess
    finally:
        if orig_override is not None:
            app.dependency_overrides[database.get_db] = orig_override
        else:
            app.dependency_overrides.pop(database.get_db, None)
        eng.dispose()
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _headers(username="manual_admin"):
    return {"Authorization": f"Bearer {create_access_token(data={'sub': username})}"}


def test_01_unauthorized_rejected(isolated_api_db):
    res_unauth = client.post("/api/admin/jantri/mapping/1/assign-master", json={"taluka_id": 10})
    assert res_unauth.status_code == 401
    res_user = client.post("/api/admin/jantri/mapping/1/assign-master", headers=_headers("normal_user"), json={"taluka_id": 10})
    assert res_user.status_code == 403
    res_undo = client.post("/api/admin/jantri/mapping/1/undo", headers=_headers("normal_user"))
    assert res_undo.status_code == 403


def test_02_wrong_district_wrong_taluka_and_inactive_deleted_rejected(isolated_api_db):
    # Wrong district taluka (Amreli taluka id=20 on Ahmedabad mapping)
    r1 = client.post("/api/admin/jantri/mapping/1/assign-master", headers=_headers(), json={"taluka_id": 20})
    assert r1.status_code == 400
    # Inactive / soft-deleted taluka
    r2 = client.post("/api/admin/jantri/mapping/1/assign-master", headers=_headers(), json={"taluka_id": 12})
    assert r2.status_code == 400
    r3 = client.post("/api/admin/jantri/mapping/1/assign-master", headers=_headers(), json={"taluka_id": 13})
    assert r3.status_code == 400
    # Village belonging to different taluka (id=101 belongs to taluka 11, not 10)
    r4 = client.post("/api/admin/jantri/mapping/1/assign-master", headers=_headers(), json={"taluka_id": 10, "village_id": 101})
    assert r4.status_code == 400
    # Inactive / soft-deleted village
    r5 = client.post("/api/admin/jantri/mapping/1/assign-master", headers=_headers(), json={"taluka_id": 10, "village_id": 102})
    assert r5.status_code == 400
    r6 = client.post("/api/admin/jantri/mapping/1/assign-master", headers=_headers(), json={"taluka_id": 10, "village_id": 103})
    assert r6.status_code == 400


def test_03_valid_assignment_preserves_pdf_names_stays_unpublished_unapproved_and_undo_works(isolated_api_db):
    Sess = isolated_api_db

    # 1. Assign Master Taluka
    r1 = client.post("/api/admin/jantri/mapping/1/assign-master", headers=_headers(), json={"taluka_id": 10})
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["taluka_id"] == 10
    assert d1["village_id"] is None
    assert d1["raw_taluka_name"] == "DASKROI (RURAL)"
    assert d1["raw_village_name"] == "PALDI-KANKAJ"
    assert d1["approval_status"] == "Pending Review"
    assert d1["is_published"] is False
    assert d1["reviewed_by"] == "manual_admin"

    # 2. Assign Master Village
    r2 = client.post("/api/admin/jantri/mapping/1/assign-master", headers=_headers(), json={"village_id": 100})
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["taluka_id"] == 10 and d2["village_id"] == 100
    assert d2["approval_status"] == "Pending Review"
    assert d2["is_published"] is False

    # 3. Repeated identical request is safe no-op (no duplicate audit log)
    r_dup = client.post("/api/admin/jantri/mapping/1/assign-master", headers=_headers(), json={"taluka_id": 10, "village_id": 100})
    assert r_dup.status_code == 200 and r_dup.json()["no_change"] is True

    # 4. Undo restores previous assignment (taluka_id=10, village_id=None) and logs UNDO
    r_undo = client.post("/api/admin/jantri/mapping/1/undo", headers=_headers())
    assert r_undo.status_code == 200
    du = r_undo.json()
    assert du["taluka_id"] == 10 and du["village_id"] is None
    assert du["raw_taluka_name"] == "DASKROI (RURAL)"
    assert du["raw_village_name"] == "PALDI-KANKAJ"

    # 5. Stale / repeated undo rejected with 409
    r_undo2 = client.post("/api/admin/jantri/mapping/1/undo", headers=_headers())
    assert r_undo2.status_code == 409

    # 6. Verify audit logs and existing mapping #2 untouched
    db = Sess()
    logs = db.query(models.JantriAuditLog).filter_by(mapping_id=1).order_by(models.JantriAuditLog.id).all()
    assert [l.action for l in logs] == ["MANUAL_ASSIGN_MASTER", "MANUAL_ASSIGN_MASTER", "UNDO"]
    assert logs[1].performed_by_id == 1
    assert json.loads(logs[1].previous_state)["village_id"] is None
    assert json.loads(logs[1].new_state)["village_id"] == 100
    assert json.loads(logs[2].new_state)["village_id"] is None

    other = db.query(models.JantriVillageMapping).filter_by(id=2).first()
    assert (other.taluka_id, other.village_id, other.approval_status, other.is_published) == (10, 100, "Approved", True)
    db.close()
