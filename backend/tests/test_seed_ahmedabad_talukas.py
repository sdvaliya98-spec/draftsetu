"""
Phase 27C — Isolated Tests for Safe Ahmedabad-Only Taluka Seeder
================================================================
Uses temporary SQLite databases only. Never touches production DB.
"""

import os
import shutil
import tempfile
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend import models
from backend.utils.seed_ahmedabad_talukas import (
    get_canonical_ahmedabad_talukas,
    seed_ahmedabad_talukas,
)


@pytest.fixture()
def temp_db():
    tmp_dir = tempfile.mkdtemp(prefix="phase27c_ahm_seeder_")
    db_path = os.path.join(tmp_dir, "test_seeder.db")
    eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    models.Base.metadata.create_all(bind=eng)
    Sess = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    try:
        yield Sess
    finally:
        eng.dispose()
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _add_ahmedabad_district(
    db,
    district_id: int = 1,
    code: str = "GJ-01",
    is_active: bool = True,
    is_deleted: bool = False,
):
    dist = models.JantriDistrict(
        id=district_id,
        name_gu="અમદાવાદ",
        name_en="Ahmedabad",
        code=code,
        is_active=is_active,
        is_deleted=is_deleted,
    )
    db.add(dist)
    db.commit()
    return dist


def test_01_canonical_11_ahmedabad_talukas():
    talukas = get_canonical_ahmedabad_talukas()
    assert len(talukas) == 11
    pairs = [(t["name_gu"], t["name_en"]) for t in talukas]
    assert pairs == [
        ("દસ્ક્રોઈ", "Daskroi"),
        ("સાણંદ", "Sanand"),
        ("બાવળા", "Bavla"),
        ("ધોળકા", "Dholka"),
        ("ધંધુકા", "Dhandhuka"),
        ("વિરમગામ", "Viramgam"),
        ("માંડલ", "Mandal"),
        ("દેત્રોજ-રામપુરા", "Detroj-Rampura"),
        ("ધોલેરા", "Dholera"),
        ("અમદાવાદ સિટી (પશ્ચિમ)", "Ahmedabad City West"),
        ("અમદાવાદ સિટી (પૂર્વ)", "Ahmedabad City East"),
    ]


def test_02_dry_run_creates_zero_rows_and_plans_11(temp_db):
    db = temp_db()
    _add_ahmedabad_district(db, district_id=77)  # Non-hardcoded district ID

    res = seed_ahmedabad_talukas(db=db, apply=False)
    assert res["mode"] == "DRY-RUN"
    assert res["district_id"] == 77
    assert res["counts"]["planned"] == 11
    assert res["counts"]["inserted"] == 0
    assert res["counts"]["existing"] == 0
    assert db.query(models.JantriTaluka).count() == 0
    db.close()


def test_03_first_apply_inserts_11_second_apply_inserts_0(temp_db):
    db = temp_db()
    _add_ahmedabad_district(db, district_id=25)

    res1 = seed_ahmedabad_talukas(db=db, apply=True)
    assert res1["mode"] == "APPLY"
    assert res1["district_id"] == 25
    assert res1["counts"] == {"planned": 11, "inserted": 11, "existing": 0, "skipped": 0, "conflicts": 0}
    assert db.query(models.JantriTaluka).filter_by(district_id=25).count() == 11
    assert db.query(models.JantriVillageMapping).count() == 0
    assert db.query(models.JantriMasterStaging).count() == 0

    # Second apply is strictly idempotent
    res2 = seed_ahmedabad_talukas(db=db, apply=True)
    assert res2["counts"] == {"planned": 11, "inserted": 0, "existing": 11, "skipped": 0, "conflicts": 0}
    assert db.query(models.JantriTaluka).filter_by(district_id=25).count() == 11
    db.close()


def test_04_missing_district_aborts(temp_db):
    db = temp_db()
    with pytest.raises(RuntimeError, match="No active, non-deleted district"):
        seed_ahmedabad_talukas(db=db, apply=True)
    db.close()


def test_05_ambiguous_district_aborts(temp_db, monkeypatch):
    db = temp_db()
    d1 = models.JantriDistrict(id=1, name_gu="અમદાવાદ", name_en="Ahmedabad", code="GJ-01")
    d2 = models.JantriDistrict(id=2, name_gu="અમદાવાદ-૨", name_en="Ahmedabad 2", code="GJ-01")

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

    with pytest.raises(RuntimeError, match="Ambiguous GJ-01"):
        seed_ahmedabad_talukas(db=db, apply=True)
    assert orig_query(models.JantriTaluka).count() == 0
    db.close()


def test_06_inactive_or_soft_deleted_taluka_not_duplicated(temp_db):
    db = temp_db()
    _add_ahmedabad_district(db, district_id=1)
    # Pre-existing soft-deleted Bavla and inactive Sanand
    db.add(models.JantriTaluka(district_id=1, name_gu="બાવળા", name_en="Bavla", is_active=True, is_deleted=True))
    db.add(models.JantriTaluka(district_id=1, name_gu="સાણંદ", name_en="Sanand", is_active=False, is_deleted=False))
    db.commit()

    res = seed_ahmedabad_talukas(db=db, apply=True)
    assert res["counts"]["inserted"] == 9
    assert res["counts"]["conflicts"] == 2
    assert res["counts"]["skipped"] == 2
    assert db.query(models.JantriTaluka).filter_by(district_id=1).count() == 11
    statuses = {r["name_en"]: r["status"] for r in res["results"]}
    assert statuses["Bavla"] == "CONFLICT_INACTIVE_OR_DELETED"
    assert statuses["Sanand"] == "CONFLICT_INACTIVE_OR_DELETED"
    db.close()


def test_07_rollback_occurs_on_failure(temp_db, monkeypatch):
    db = temp_db()
    _add_ahmedabad_district(db, district_id=1)

    orig_commit = db.commit

    def failing_commit():
        raise RuntimeError("Simulated commit failure")

    monkeypatch.setattr(db, "commit", failing_commit)

    with pytest.raises(RuntimeError, match="Simulated commit failure"):
        seed_ahmedabad_talukas(db=db, apply=True)

    monkeypatch.setattr(db, "commit", orig_commit)
    assert db.query(models.JantriTaluka).count() == 0
    db.close()


def test_08_other_district_records_remain_unchanged(temp_db):
    db = temp_db()
    _add_ahmedabad_district(db, district_id=1)
    # Pre-existing Botad (GJ-33) district and Taluka
    botad = models.JantriDistrict(id=29, name_gu="બોટાદ", name_en="Botad", code="GJ-33", is_active=True, is_deleted=False)
    db.add(botad)
    db.commit()
    db.add(models.JantriTaluka(id=101, district_id=29, name_gu="બરવાળા", name_en="Barwala", is_active=True, is_deleted=False))
    db.commit()

    res = seed_ahmedabad_talukas(db=db, apply=True)
    assert res["counts"]["inserted"] == 11
    assert db.query(models.JantriTaluka).filter_by(district_id=1).count() == 11
    botad_tals = db.query(models.JantriTaluka).filter_by(district_id=29).all()
    assert len(botad_tals) == 1
    assert (botad_tals[0].id, botad_tals[0].name_en, botad_tals[0].is_active, botad_tals[0].is_deleted) == (101, "Barwala", True, False)
    db.close()
