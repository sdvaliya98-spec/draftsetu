"""
Phase 6 — Isolated Regression Tests: Admin Manual Mapping, Filtering, Approval Revert, & Bulk Reassign
====================================================================================================
Uses an isolated temporary SQLite database. Never touches local/production DB or scanner code.
"""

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


@pytest.fixture()
def phase6_db():
    tmp_dir = tempfile.mkdtemp(prefix="phase6_admin_")
    db_path = os.path.join(tmp_dir, "phase6.db")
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

    db = Sess()
    d = models.JantriDistrict(id=1, name_gu="અમદાવાદ", name_en="Ahmedabad", code="GJ-01", is_active=True, is_deleted=False)
    t = models.JantriTaluka(id=10, district_id=1, name_gu="દસ્ક્રોઈ", name_en="Daskroi", is_active=True, is_deleted=False)
    v_th = models.JantriVillage(id=100, taluka_id=10, name_gu="થલતેજ", name_en="Thaltej", is_active=True, is_deleted=False)
    v_ha = models.JantriVillage(id=101, taluka_id=10, name_gu="હાથીજણ", name_en="Hathijan", is_active=True, is_deleted=False)
    cat = models.JantriCategory(id=4, code="CORPORATION", name_gu="કોર્પોરેશન", name_en="Corporation")
    admin_pub = models.User(username="p6_pub", password_hash=get_password_hash("AdminPass123!"), is_admin=True, is_active=True, role="admin", can_publish_jantri=True)
    doc = models.JantriDocument(id=1, title="AHMEDABAD (1).pdf", file_name="ahm.pdf", file_path="dummy.pdf", district_id=None, category_id=4, area_type="CORPORATION", total_pages=733, scanned_pages=733, scan_status="COMPLETED", is_published=False)
    db.add_all([d, t, v_th, v_ha, cat, admin_pub, doc])
    db.flush()

    db.add_all([
        models.JantriVillageMapping(
            id=1, document_id=1, district_id=None, taluka_id=None, village_id=None, area_type="CORPORATION",
            local_body="AMC", raw_district_name="AHMEDABAD", raw_taluka_name="AMC",
            raw_village_name="અજ્ઞાત (Unidentified Page)", category_id=4,
            pdf_start_page=503, pdf_end_page=503, printed_page_number="1 of 1",
            detection_confidence="LOW", approval_status="Pending Review", is_published=False,
        ),
        models.JantriVillageMapping(
            id=2, document_id=1, district_id=None, taluka_id=None, village_id=None, area_type="CORPORATION",
            local_body="AMC", raw_district_name="AHMEDABAD", raw_taluka_name="DASKROI",
            raw_village_name="HATHIAN", survey_numbers="28/0/1", category_id=4,
            pdf_start_page=136, pdf_end_page=136, printed_page_number="1 of 3",
            detection_confidence="HIGH", approval_status="Pending Review", is_published=False,
        ),
        models.JantriVillageMapping(
            id=3, document_id=1, district_id=None, taluka_id=None, village_id=None, area_type="CORPORATION",
            local_body="AMC", raw_district_name="AHMEDABAD", raw_taluka_name="DASKROI",
            raw_village_name="HATHUAN", survey_numbers="564, 565", category_id=4,
            pdf_start_page=137, pdf_end_page=137, printed_page_number="2 of 3",
            detection_confidence="HIGH", approval_status="Pending Review", is_published=False,
        ),
        models.JantriVillageMapping(
            id=4, document_id=1, district_id=None, taluka_id=None, village_id=None, area_type="CORPORATION",
            local_body="AUDA", raw_district_name="AHMEDABAD", raw_taluka_name="DASKROI",
            raw_village_name="KATHWADA", category_id=4,
            pdf_start_page=667, pdf_end_page=667, printed_page_number="1 of 6",
            detection_confidence="HIGH", approval_status="Pending Review", is_published=False,
        ),
    ])
    db.commit()
    db.close()

    try:
        yield TestClient(app), {"Authorization": f"Bearer {create_access_token({'sub': 'p6_pub'})}"}
    finally:
        if orig_override is not None:
            app.dependency_overrides[database.get_db] = orig_override
        else:
            app.dependency_overrides.pop(database.get_db, None)
        database.engine = orig_engine
        database.SessionLocal = orig_sl
        eng.dispose()
        shutil.rmtree(tmp_dir, ignore_errors=True)


def test_01_raw_filters_and_numeric_page_search(phase6_db):
    client, hdr = phase6_db
    r1 = client.get("/api/admin/jantri/review?document_id=1&raw_district=AHMEDABAD&raw_taluka=DASKROI&raw_village=HATH", headers=hdr)
    assert r1.status_code == 200
    assert [m["id"] for m in r1.json()["items"]] == [2, 3]

    r_lb = client.get("/api/admin/jantri/review?document_id=1&local_body=AUDA", headers=hdr)
    assert [m["id"] for m in r_lb.json()["items"]] == [4]

    r_p503 = client.get("/api/admin/jantri/review?document_id=1&search=503", headers=hdr)
    assert [m["id"] for m in r_p503.json()["items"]] == [1]


def test_02_unidentified_page_manual_assign_undo_approve_revert_and_publish(phase6_db):
    client, hdr = phase6_db

    # Unverified LOW confidence page cannot be published directly even if approved
    assert client.post("/api/admin/jantri/publish-preview", json={"mapping_ids": [1]}, headers=hdr).json()["can_publish"] is False

    # Manual assign master district/taluka/village -> stays Pending Review & unpublished, upgrades LOW->HIGH
    r_assign = client.post("/api/admin/jantri/mapping/1/assign-master", json={"district_id": 1, "taluka_id": 10, "village_id": 100}, headers=hdr)
    assert r_assign.status_code == 200
    assert r_assign.json()["raw_village_name"] == "અજ્ઞાત (Unidentified Page)"
    assert r_assign.json()["approval_status"] == "Pending Review"
    assert r_assign.json()["is_published"] is False

    # Undo restores NULL masters and LOW confidence
    r_undo = client.post("/api/admin/jantri/mapping/1/undo", headers=hdr)
    assert r_undo.status_code == 200
    assert r_undo.json()["village_id"] is None
    assert client.post("/api/admin/jantri/publish-preview", json={"mapping_ids": [1]}, headers=hdr).json()["can_publish"] is False

    # Re-assign, Approve, Revert Approval, Re-Approve, Publish, Unpublish
    assert client.post("/api/admin/jantri/mapping/1/assign-master", json={"district_id": 1, "taluka_id": 10, "village_id": 100}, headers=hdr).status_code == 200
    assert client.post("/api/admin/jantri/approve", json={"mapping_ids": [1]}, headers=hdr).json()["approved_count"] == 1
    r_rev = client.post("/api/admin/jantri/mapping/1/revert-approval", headers=hdr)
    assert r_rev.status_code == 200 and r_rev.json()["approval_status"] == "Pending Review"
    assert client.post("/api/admin/jantri/approve", json={"mapping_ids": [1]}, headers=hdr).status_code == 200
    assert client.post("/api/admin/jantri/publish", json={"mapping_ids": [1]}, headers=hdr).status_code == 200
    assert client.post("/api/admin/jantri/mapping/1/revert-approval", headers=hdr).status_code == 400
    assert client.post("/api/admin/jantri/unpublish", json={"mapping_ids": [1]}, headers=hdr).status_code == 200


def test_03_bulk_reassign_with_target_village_preserves_raw_and_rolls_back(phase6_db):
    client, hdr = phase6_db
    r_bulk = client.post(
        "/api/admin/jantri/review/bulk-reassign",
        json={"mapping_ids": [2, 3], "target_district_id": 1, "target_taluka_id": 10, "target_village_id": 101},
        headers=hdr,
    )
    assert r_bulk.status_code == 200
    assert r_bulk.json()["updated_count"] == 2
    batch_id = r_bulk.json()["batch_id"]

    r_check = client.get("/api/admin/jantri/review?document_id=1&raw_village=HATH", headers=hdr).json()
    assert [(x["raw_village_name"], x["village_id"], x["approval_status"], x["is_published"]) for x in r_check["items"]] == [
        ("HATHIAN", 101, "Pending Review", False),
        ("HATHUAN", 101, "Pending Review", False),
    ]

    r_rb = client.post(f"/api/admin/jantri/bulk-remap/rollback/{batch_id}", headers=hdr)
    assert r_rb.status_code == 200 and r_rb.json()["restored_count"] == 2
    r_after = client.get("/api/admin/jantri/review?document_id=1&raw_village=HATH", headers=hdr).json()
    assert all(x["village_id"] is None for x in r_after["items"])


def test_04_correct_range_combine_preserves_raw_taluka_district_and_tables(phase6_db):
    client, hdr = phase6_db
    r_comb = client.post(
        "/api/admin/jantri/correct-range",
        json={
            "document_id": 1,
            "start_page": 136,
            "end_page": 137,
            "raw_village_name": "HATHIJAN",
            "district_id": 1,
            "taluka_id": None,
            "area_type": "CORPORATION",
            "local_body": "AMC",
            "approval_status": "Pending Review",
            "preview_only": False,
        },
        headers=hdr,
    )
    assert r_comb.status_code == 200
    r_after = client.get("/api/admin/jantri/review?document_id=1&search=136", headers=hdr).json()["items"]
    assert len(r_after) == 1
    m = r_after[0]
    assert m["raw_district_name"] == "AHMEDABAD"
    assert m["raw_taluka_name"] == "DASKROI"
    assert m["survey_numbers"] == "28/0/1, 564, 565"
    assert m["approval_status"] == "Pending Review"
    assert m["is_published"] is False
