"""
DraftSetu — Safe, Idempotent Ahmedabad-Only Taluka Master Seeder
================================================================
Seeds the exact 11 canonical Ahmedabad (GJ-01) Talukas from
backend/utils/seed_all_33_gujarat_districts.py into jantri_talukas.

Safety properties:
- Resolves exactly one active, non-deleted district with code='GJ-01'.
- Aborts if the district is missing or ambiguous (>1 match).
- Dry-run by default; requires explicit --apply to commit changes.
- Never recreates soft-deleted or inactive duplicates.
- Never creates JantriVillageMapping or JantriMasterStaging rows.
- Executes all writes in a single transaction with automatic rollback on failure.
"""

import argparse
import os
import re
import sys
from typing import Any, Dict, List, Optional

# Ensure project root in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from sqlalchemy.orm import Session
from backend.database import SessionLocal
from backend.models import JantriDistrict, JantriTaluka
from backend.utils.seed_all_33_gujarat_districts import GUJARAT_33_DISTRICTS_DATA


def _norm_en(val: Optional[str]) -> str:
    return re.sub(r"[\s\-]+", "", (val or "").strip().lower())


def get_canonical_ahmedabad_talukas() -> List[Dict[str, str]]:
    ahmedabad_entry = next(
        (d for d in GUJARAT_33_DISTRICTS_DATA if d.get("code") == "GJ-01"),
        None,
    )
    if not ahmedabad_entry:
        raise RuntimeError("Canonical GJ-01 (Ahmedabad) entry not found in GUJARAT_33_DISTRICTS_DATA.")
    talukas = list(ahmedabad_entry.get("talukas", []))
    if len(talukas) != 11:
        raise RuntimeError(f"Expected exactly 11 Ahmedabad talukas, found {len(talukas)}.")
    return talukas


def seed_ahmedabad_talukas(
    db: Optional[Session] = None,
    apply: bool = False,
) -> Dict[str, Any]:
    """
    Resolve GJ-01 (Ahmedabad) and idempotently seed its 11 canonical Talukas.
    When apply=False (default dry-run), no database writes are committed.
    """
    owns_session = db is None
    if owns_session:
        db = SessionLocal()

    canonical_talukas = get_canonical_ahmedabad_talukas()
    counts = {
        "planned": len(canonical_talukas),
        "inserted": 0,
        "existing": 0,
        "skipped": 0,
        "conflicts": 0,
    }
    results: List[Dict[str, Any]] = []

    try:
        # 1. Resolve exactly one active, non-deleted district with code='GJ-01'
        districts = (
            db.query(JantriDistrict)
            .filter(
                JantriDistrict.code == "GJ-01",
                JantriDistrict.is_active == True,
                JantriDistrict.is_deleted == False,
            )
            .all()
        )
        if len(districts) == 0:
            raise RuntimeError("Aborting: No active, non-deleted district found with code='GJ-01'.")
        if len(districts) > 1:
            ids = [d.id for d in districts]
            raise RuntimeError(f"Aborting: Ambiguous GJ-01 districts found (IDs={ids}).")

        district = districts[0]
        mode_label = "APPLY" if apply else "DRY-RUN"
        print(
            f"[{mode_label}] Resolved District: id={district.id}, code={district.code}, "
            f"name_gu={district.name_gu}, name_en={district.name_en}"
        )

        # 2. Load ALL existing talukas for this district (including inactive/soft-deleted)
        existing_rows = (
            db.query(JantriTaluka)
            .filter(JantriTaluka.district_id == district.id)
            .all()
        )

        # 3. Evaluate each canonical taluka
        for t_info in canonical_talukas:
            c_gu = t_info["name_gu"].strip()
            c_en = t_info["name_en"].strip()
            c_en_norm = _norm_en(c_en)

            matches = [
                row for row in existing_rows
                if (row.name_gu or "").strip() == c_gu
                or (row.name_en and _norm_en(row.name_en) == c_en_norm)
            ]

            if len(matches) > 1:
                counts["conflicts"] += 1
                counts["skipped"] += 1
                match_ids = [m.id for m in matches]
                status = "CONFLICT_AMBIGUOUS"
                print(f"  [CONFLICT] {c_gu} ({c_en}) -> multiple matching rows IDs={match_ids}; skipped.")
                results.append({"name_gu": c_gu, "name_en": c_en, "status": status, "taluka_id": None})
                continue

            if len(matches) == 1:
                row = matches[0]
                if row.is_deleted or not row.is_active:
                    counts["conflicts"] += 1
                    counts["skipped"] += 1
                    status = "CONFLICT_INACTIVE_OR_DELETED"
                    print(
                        f"  [CONFLICT] {c_gu} ({c_en}) -> existing row id={row.id} is "
                        f"is_active={row.is_active}, is_deleted={row.is_deleted}; not recreating."
                    )
                    results.append({"name_gu": c_gu, "name_en": c_en, "status": status, "taluka_id": row.id})
                else:
                    counts["existing"] += 1
                    status = "EXISTING"
                    print(f"  [EXISTING] {c_gu} ({c_en}) -> id={row.id}")
                    results.append({"name_gu": c_gu, "name_en": c_en, "status": status, "taluka_id": row.id})
                continue

            # Missing -> insert (if apply) or report dry-run
            if apply:
                new_tal = JantriTaluka(
                    district_id=district.id,
                    name_gu=c_gu,
                    name_en=c_en,
                    is_active=True,
                    is_deleted=False,
                )
                db.add(new_tal)
                db.flush()
                counts["inserted"] += 1
                status = "INSERTED"
                print(f"  [INSERTED] {c_gu} ({c_en}) -> id={new_tal.id}")
                results.append({"name_gu": c_gu, "name_en": c_en, "status": status, "taluka_id": new_tal.id})
            else:
                status = "WOULD_INSERT"
                print(f"  [DRY-RUN WOULD_INSERT] {c_gu} ({c_en})")
                results.append({"name_gu": c_gu, "name_en": c_en, "status": status, "taluka_id": None})

        if apply:
            db.commit()
        else:
            db.rollback()

        print(
            f"[{mode_label}] Summary: planned={counts['planned']}, inserted={counts['inserted']}, "
            f"existing={counts['existing']}, skipped={counts['skipped']}, conflicts={counts['conflicts']}"
        )

        return {
            "mode": mode_label,
            "district_id": district.id,
            "district_code": district.code,
            "counts": counts,
            "results": results,
        }

    except Exception:
        db.rollback()
        raise
    finally:
        if owns_session:
            db.close()


def main():
    parser = argparse.ArgumentParser(description="Safe, idempotent Ahmedabad (GJ-01) 11-Taluka Seeder")
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument("--dry-run", action="store_true", help="Preview changes without committing (default)")
    mode_group.add_argument("--apply", action="store_true", help="Apply missing Ahmedabad taluka inserts in one transaction")
    args = parser.parse_args()

    seed_ahmedabad_talukas(apply=bool(args.apply))


if __name__ == "__main__":
    main()
