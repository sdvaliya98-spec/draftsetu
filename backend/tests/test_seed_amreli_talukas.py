"""
Phase 23B — Isolated Tests for Safe Amreli-Only Taluka Seeder
=============================================================
Uses temporary SQLite databases only. Never touches production DB.
"""

import os
import shutil
import tempfile
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend import models
from backend.utils.seed_amreli_talukas import (
    get_canonical_amreli_talukas,
    seed_amreli_talukas,
)


@pytest.fixture()
def temp_db():
    tmp_dir = tempfile.mkdtemp(prefix="phase23b_seeder_")
    db_path = os.path.join(tmp_dir, "test_seeder.db")
    eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    models.Base.metadata.create_all(bind=eng)
    Sess = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    try:
        yield Sess
    finally:
        eng.dispose()
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _add_amreli_district(db, district_id: int = 14, code: str = "GJ-14", is_active: bool = True, is_deleted: bool = False):
    dist = models.JantriDistrict(
        id=district_id,
        name_gu="અમરેલી",
        name_en="Amreli",
        code=code,
        is_active=is_active,
        is_deleted=is_deleted,
    )
    db.add(dist)
    db.commit()
    return dist


def test_01_canonical_11_amreli_talukas():
    talukas = get_canonical_amreli_talukas()
    assert len(talukas) == 11
    en_names = [t["name_en"] for t in talukas]
    assert en_names == [
        "Amreli", "Babra", "Lathi", "Liliya", "Kunkavav-Vadia",
        "Dhari", "Bagasara", "Jafrabad", "Rajula", "Savarkundla", "Khambha",
    ]


def test_02_dry_run_leaves_db_unchanged_and_plans_11(temp_db):
    db = temp_db()
    _add_amreli_district(db, district_id=99)  # Non-hardcoded district ID

    res = seed_amreli_talukas(db=db, apply=False)
    assert res["mode"] == "DRY-RUN"
    assert res["district_id"] == 99
    assert res["counts"]["planned"] == 11
    assert res["counts"]["inserted"] == 0
    assert res["counts"]["existing"] == 0
    assert db.query(models.JantriTaluka).count() == 0
    db.close()


def test_03_first_apply_inserts_11_second_apply_inserts_0(temp_db):
    db = temp_db()
    _add_amreli_district(db, district_id=42)

    res1 = seed_amreli_talukas(db=db, apply=True)
    assert res1["mode"] == "APPLY"
    assert res1["district_id"] == 42
    assert res1["counts"] == {"planned": 11, "inserted": 11, "existing": 0, "skipped": 0, "conflicts": 0}
    assert db.query(models.JantriTaluka).filter_by(district_id=42).count() == 11
    assert db.query(models.JantriVillageMapping).count() == 0
    assert db.query(models.JantriMasterStaging).count() == 0

    # Second apply is strictly idempotent
    res2 = seed_amreli_talukas(db=db, apply=True)
    assert res2["counts"] == {"planned": 11, "inserted": 0, "existing": 11, "skipped": 0, "conflicts": 0}
    assert db.query(models.JantriTaluka).filter_by(district_id=42).count() == 11
    db.close()


def test_04_missing_district_aborts(temp_db):
    db = temp_db()
    with pytest.raises(RuntimeError, match="No active, non-deleted district"):
        seed_amreli_talukas(db=db, apply=True)
    db.close()


def test_05_ambiguous_district_aborts(temp_db, monkeypatch):
    db = temp_db()
    d1 = models.JantriDistrict(id=14, name_gu="અમરેલી", name_en="Amreli", code="GJ-14")
    d2 = models.JantriDistrict(id=15, name_gu="અમરેલી-૨", name_en="Amreli 2", code="GJ-14")

    class _FakeQuery:
        def filter(self, *args, **kwargs):
            return self
        def all(self):
            return [d1, d2]

    orig_query = db.query
    def fake_query(model, *args, **kwargs):
        if model is models.JantriDistrict:
            return _FakeQuery()
        return orig_query(model, *args, **kwargs)

    monkeypatch.setattr(db, "query", fake_query)

    with pytest.raises(RuntimeError, match="Ambiguous GJ-14"):
        seed_amreli_talukas(db=db, apply=True)
    assert orig_query(models.JantriTaluka).count() == 0
    db.close()


def test_06_inactive_or_soft_deleted_taluka_reported_not_duplicated(temp_db):
    db = temp_db()
    _add_amreli_district(db, district_id=14)
    # Pre-existing soft-deleted Lathi and inactive Dhari
    db.add(models.JantriTaluka(district_id=14, name_gu="લાઠી", name_en="Lathi", is_active=True, is_deleted=True))
    db.add(models.JantriTaluka(district_id=14, name_gu="ધારી", name_en="Dhari", is_active=False, is_deleted=False))
    db.commit()

    res = seed_amreli_talukas(db=db, apply=True)
    assert res["counts"]["inserted"] == 9
    assert res["counts"]["conflicts"] == 2
    assert res["counts"]["skipped"] == 2
    assert db.query(models.JantriTaluka).filter_by(district_id=14).count() == 11
    statuses = {r["name_en"]: r["status"] for r in res["results"]}
    assert statuses["Lathi"] == "CONFLICT_INACTIVE_OR_DELETED"
    assert statuses["Dhari"] == "CONFLICT_INACTIVE_OR_DELETED"
    db.close()


def test_07_rollback_occurs_on_failure(temp_db, monkeypatch):
    db = temp_db()
    _add_amreli_district(db, district_id=14)

    orig_commit = db.commit
    def failing_commit():
        raise RuntimeError("Simulated commit failure")
    monkeypatch.setattr(db, "commit", failing_commit)

    with pytest.raises(RuntimeError, match="Simulated commit failure"):
        seed_amreli_talukas(db=db, apply=True)

    monkeypatch.setattr(db, "commit", orig_commit)
    # Single transaction rolled back cleanly -> 0 talukas persisted
    assert db.query(models.JantriTaluka).count() == 0
    db.close()
