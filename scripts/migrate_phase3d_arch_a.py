"""
DraftSetu Jantri — Phase 3D Architecture A Reversible Migration
================================================================
Upgrade:
  - jantri_village_mappings.taluka_id: NOT NULL -> NULL
  - jantri_village_mappings.local_body_id: INTEGER NULL REFERENCES jantri_local_bodies(id)
  - jantri_village_mappings.area_sub_type: VARCHAR(30) DEFAULT 'VILLAGE'
  - Index ix_jvm_local_body_id on jantri_village_mappings(local_body_id)

Downgrade:
  - Explicitly rejects if any row has taluka_id IS NULL (zero silent deletes/modifications).
  - Rebuilds jantri_village_mappings back to taluka_id INTEGER NOT NULL without local_body_id / area_sub_type.
"""

import argparse
import os
import re
import sqlite3
from backend.core.config import settings


def _resolve_db_path(db_override: str = None) -> str:
    if db_override:
        return db_override
    return settings.DATABASE_URL.replace("sqlite:///./", "").replace("sqlite:///", "")


def upgrade(db_path: str) -> dict:
    conn = sqlite3.connect(db_path)
    try:
        cols_info = conn.execute("PRAGMA table_info(jantri_village_mappings)").fetchall()
        col_names = [r[1] for r in cols_info]
        tal_notnull = [r[3] for r in cols_info if r[1] == "taluka_id"][0]

        if tal_notnull == 0 and "local_body_id" in col_names and "area_sub_type" in col_names:
            cnt = conn.execute("SELECT COUNT(*) FROM jantri_village_mappings").fetchone()[0]
            return {"status": "ALREADY_UPGRADED", "count": cnt}

        before_cnt = conn.execute("SELECT COUNT(*) FROM jantri_village_mappings").fetchone()[0]
        ddl = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='jantri_village_mappings'"
        ).fetchone()[0]
        orig_idxs = conn.execute(
            "SELECT name, sql FROM sqlite_master WHERE tbl_name='jantri_village_mappings' AND type IN ('index','trigger') AND sql IS NOT NULL"
        ).fetchall()
        col_csv = ", ".join(col_names)

        conn.execute("PRAGMA foreign_keys=OFF")
        conn.execute("BEGIN")
        new_ddl = re.sub(r'CREATE TABLE "?jantri_village_mappings"?', "CREATE TABLE jantri_village_mappings_new", ddl, count=1)
        new_ddl = new_ddl.replace("taluka_id INTEGER NOT NULL", "taluka_id INTEGER")
        conn.execute(new_ddl)
        if "local_body_id" not in col_names:
            conn.execute("ALTER TABLE jantri_village_mappings_new ADD COLUMN local_body_id INTEGER REFERENCES jantri_local_bodies(id)")
        if "area_sub_type" not in col_names:
            conn.execute("ALTER TABLE jantri_village_mappings_new ADD COLUMN area_sub_type VARCHAR(30) DEFAULT 'VILLAGE'")

        conn.execute(
            f"INSERT INTO jantri_village_mappings_new ({col_csv}, local_body_id, area_sub_type) "
            f"SELECT {col_csv}, NULL, 'VILLAGE' FROM jantri_village_mappings"
        )
        conn.execute("DROP TABLE jantri_village_mappings")
        conn.execute("ALTER TABLE jantri_village_mappings_new RENAME TO jantri_village_mappings")
        for _, idx_sql in orig_idxs:
            conn.execute(idx_sql)
        conn.execute("CREATE INDEX IF NOT EXISTS ix_jvm_local_body_id ON jantri_village_mappings(local_body_id)")
        conn.commit()
        conn.execute("PRAGMA foreign_keys=ON")

        after_cnt = conn.execute("SELECT COUNT(*) FROM jantri_village_mappings").fetchone()[0]
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if after_cnt != before_cnt or integrity != "ok":
            raise RuntimeError(f"Post-upgrade check failed: count {before_cnt}->{after_cnt}, integrity={integrity}")
        return {"status": "UPGRADED", "before_count": before_cnt, "after_count": after_cnt, "integrity": integrity}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def downgrade(db_path: str) -> dict:
    conn = sqlite3.connect(db_path)
    try:
        cols_info = conn.execute("PRAGMA table_info(jantri_village_mappings)").fetchall()
        col_names = [r[1] for r in cols_info]
        tal_notnull = [r[3] for r in cols_info if r[1] == "taluka_id"][0]

        if tal_notnull == 1 and "local_body_id" not in col_names and "area_sub_type" not in col_names:
            cnt = conn.execute("SELECT COUNT(*) FROM jantri_village_mappings").fetchone()[0]
            return {"status": "ALREADY_DOWNGRADED", "count": cnt}

        null_cnt = conn.execute("SELECT COUNT(*) FROM jantri_village_mappings WHERE taluka_id IS NULL").fetchone()[0]
        if null_cnt > 0:
            raise RuntimeError(
                f"Downgrade aborted: {null_cnt} row(s) in jantri_village_mappings have taluka_id IS NULL. "
                "No rows were deleted or modified. Restore backup or resolve NULL rows before downgrading."
            )

        before_cnt = conn.execute("SELECT COUNT(*) FROM jantri_village_mappings").fetchone()[0]
        ddl = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='jantri_village_mappings'"
        ).fetchone()[0]
        orig_idxs = conn.execute(
            "SELECT name, sql FROM sqlite_master WHERE tbl_name='jantri_village_mappings' AND type IN ('index','trigger') AND sql IS NOT NULL AND name != 'ix_jvm_local_body_id'"
        ).fetchall()

        keep_cols = [c for c in col_names if c not in ("local_body_id", "area_sub_type")]
        keep_csv = ", ".join(keep_cols)

        conn.execute("PRAGMA foreign_keys=OFF")
        conn.execute("BEGIN")
        old_ddl = re.sub(r'CREATE TABLE "?jantri_village_mappings"?', "CREATE TABLE jantri_village_mappings_old", ddl, count=1)
        old_ddl = re.sub(r'\btaluka_id INTEGER\b(?!\s+NOT NULL)', "taluka_id INTEGER NOT NULL", old_ddl)
        old_ddl = re.sub(r',\s*local_body_id\s+INTEGER\s+REFERENCES\s+jantri_local_bodies\(id\)', "", old_ddl)
        old_ddl = re.sub(r",\s*area_sub_type\s+VARCHAR\(30\)\s+DEFAULT\s+'VILLAGE'", "", old_ddl)
        conn.execute(old_ddl)
        conn.execute(f"INSERT INTO jantri_village_mappings_old ({keep_csv}) SELECT {keep_csv} FROM jantri_village_mappings")
        conn.execute("DROP TABLE jantri_village_mappings")
        conn.execute("ALTER TABLE jantri_village_mappings_old RENAME TO jantri_village_mappings")
        for _, idx_sql in orig_idxs:
            conn.execute(idx_sql)
        conn.commit()
        conn.execute("PRAGMA foreign_keys=ON")

        after_cnt = conn.execute("SELECT COUNT(*) FROM jantri_village_mappings").fetchone()[0]
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        return {"status": "DOWNGRADED", "before_count": before_cnt, "after_count": after_cnt, "integrity": integrity}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--upgrade", action="store_true")
    parser.add_argument("--downgrade", action="store_true")
    parser.add_argument("--db", type=str, default=None)
    args = parser.parse_args()
    target_db = _resolve_db_path(args.db)
    if args.upgrade:
        print(upgrade(target_db))
    elif args.downgrade:
        print(downgrade(target_db))
    else:
        print("Specify --upgrade or --downgrade")
