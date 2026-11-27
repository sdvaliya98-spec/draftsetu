"""
Phase 1: Reversible Schema Migration for Permanent Dynamic Jantri Master Management System.
- Creates a fresh SQLite backup of settings.DATABASE_URL and verifies integrity.
- Tests upgrade() -> downgrade() -> upgrade() on a temporary copy of the backup.
- Applies upgrade() to the live database without seeding or modifying any existing rows.
"""
import json
import os
import shutil
import sqlite3
import sys
import tempfile
from datetime import datetime

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.core.config import settings

DB_PATH = settings.DATABASE_URL.replace("sqlite:///", "")
BACKUP_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend", "backups"))

SOFT_DELETE_TABLES = ["jantri_districts", "jantri_talukas", "jantri_villages"]
SOFT_DELETE_COLS = [
    ("is_deleted", "BOOLEAN NOT NULL DEFAULT 0"),
    ("deleted_at", "DATETIME"),
    ("deleted_by", "VARCHAR"),
    ("merged_into_id", "INTEGER"),
]

NEW_TABLES = ["jantri_local_bodies", "jantri_tp_schemes", "jantri_master_staging"]

COUNT_TABLES = [
    "jantri_districts",
    "jantri_talukas",
    "jantri_villages",
    "jantri_categories",
    "jantri_documents",
    "jantri_village_mappings",
    "jantri_audit_logs",
    "jantri_district_availability",
    "jantri_scan_jobs",
    "users",
    "wallets",
    "wallet_transactions",
    "payment_orders",
    "db_templates",
]


def get_counts(conn):
    existing = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    return {t: (conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] if t in existing else None) for t in COUNT_TABLES}


def upgrade(db_path: str):
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        with conn:
            for tbl in SOFT_DELETE_TABLES:
                existing_cols = {r[1] for r in conn.execute(f"PRAGMA table_info({tbl})")}
                for col, col_def in SOFT_DELETE_COLS:
                    if col not in existing_cols:
                        conn.execute(f"ALTER TABLE {tbl} ADD COLUMN {col} {col_def}")
                conn.execute(f"CREATE INDEX IF NOT EXISTS ix_{tbl}_is_deleted ON {tbl}(is_deleted)")

            conn.execute("""
                CREATE TABLE IF NOT EXISTS jantri_local_bodies (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    district_id INTEGER NOT NULL REFERENCES jantri_districts(id),
                    name_gu VARCHAR NOT NULL,
                    name_en VARCHAR,
                    body_type VARCHAR NOT NULL DEFAULT 'NAGARPALIKA',
                    aliases TEXT,
                    is_active BOOLEAN DEFAULT 1,
                    is_deleted BOOLEAN NOT NULL DEFAULT 0,
                    deleted_at DATETIME,
                    deleted_by VARCHAR,
                    merged_into_id INTEGER,
                    created_at DATETIME,
                    updated_at DATETIME,
                    CONSTRAINT uq_district_local_body UNIQUE (district_id, name_gu, body_type)
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS ix_jantri_local_bodies_district_id ON jantri_local_bodies(district_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS ix_jantri_local_bodies_is_deleted ON jantri_local_bodies(is_deleted)")

            conn.execute("""
                CREATE TABLE IF NOT EXISTS jantri_tp_schemes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    district_id INTEGER NOT NULL REFERENCES jantri_districts(id),
                    taluka_id INTEGER REFERENCES jantri_talukas(id),
                    local_body_id INTEGER REFERENCES jantri_local_bodies(id),
                    scheme_number VARCHAR,
                    name_gu VARCHAR NOT NULL,
                    name_en VARCHAR,
                    aliases TEXT,
                    is_active BOOLEAN DEFAULT 1,
                    is_deleted BOOLEAN NOT NULL DEFAULT 0,
                    deleted_at DATETIME,
                    deleted_by VARCHAR,
                    merged_into_id INTEGER,
                    created_at DATETIME,
                    updated_at DATETIME
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS ix_jantri_tp_schemes_district_id ON jantri_tp_schemes(district_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS ix_jantri_tp_schemes_taluka_id ON jantri_tp_schemes(taluka_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS ix_jantri_tp_schemes_is_deleted ON jantri_tp_schemes(is_deleted)")

            conn.execute("""
                CREATE TABLE IF NOT EXISTS jantri_master_staging (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    document_id INTEGER NOT NULL REFERENCES jantri_documents(id),
                    scan_job_id VARCHAR,
                    entity_type VARCHAR NOT NULL,
                    raw_name_gu VARCHAR NOT NULL,
                    raw_name_en VARCHAR,
                    suggested_parent_id INTEGER,
                    matched_master_id INTEGER,
                    match_type VARCHAR NOT NULL DEFAULT 'NEW',
                    status VARCHAR NOT NULL DEFAULT 'PENDING',
                    reviewed_by VARCHAR,
                    reviewed_at DATETIME,
                    created_at DATETIME
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS ix_jantri_master_staging_document_id ON jantri_master_staging(document_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS ix_jantri_master_staging_status ON jantri_master_staging(status)")
    finally:
        conn.close()


def downgrade(db_path: str):
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        with conn:
            for tbl in ["jantri_master_staging", "jantri_tp_schemes", "jantri_local_bodies"]:
                conn.execute(f"DROP TABLE IF EXISTS {tbl}")

            for tbl in SOFT_DELETE_TABLES:
                conn.execute(f"DROP INDEX IF EXISTS ix_{tbl}_is_deleted")
                existing_cols = {r[1] for r in conn.execute(f"PRAGMA table_info({tbl})")}
                for col, _ in reversed(SOFT_DELETE_COLS):
                    if col in existing_cols:
                        conn.execute(f"ALTER TABLE {tbl} DROP COLUMN {col}")
    finally:
        conn.close()


def check_db(db_path: str):
    conn = sqlite3.connect(db_path)
    try:
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        fk_errors = conn.execute("PRAGMA foreign_key_check").fetchall()
        return integrity, fk_errors
    finally:
        conn.close()


def main():
    os.makedirs(BACKUP_DIR, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = os.path.join(BACKUP_DIR, f"document_system_pre_dynamic_master_{ts}.db")

    # 1. Fresh online SQLite backup
    src = sqlite3.connect(DB_PATH)
    dst = sqlite3.connect(backup_path)
    with dst:
        src.backup(dst)
    src.close()
    dst.close()

    b_int, b_fk = check_db(backup_path)
    assert b_int == "ok", f"Backup integrity failed: {b_int}"

    # 2. Test upgrade -> downgrade -> upgrade on temporary copy of backup
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_db = os.path.join(tmpdir, "test_migration.db")
        shutil.copy2(backup_path, tmp_db)
        upgrade(tmp_db)
        up1_int, up1_fk = check_db(tmp_db)
        downgrade(tmp_db)
        down_int, down_fk = check_db(tmp_db)
        upgrade(tmp_db)
        up2_int, up2_fk = check_db(tmp_db)
        assert up1_int == "ok" and down_int == "ok" and up2_int == "ok"
        assert up1_fk == b_fk and down_fk == b_fk and up2_fk == b_fk

    # 3. Record before counts, apply upgrade() to live DB, record after counts
    conn_before = sqlite3.connect(DB_PATH)
    before_counts = get_counts(conn_before)
    conn_before.close()

    upgrade(DB_PATH)

    conn_after = sqlite3.connect(DB_PATH)
    after_counts = get_counts(conn_after)
    new_table_counts = {t: conn_after.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in NEW_TABLES}
    conn_after.close()

    live_int, live_fk = check_db(DB_PATH)
    assert before_counts == after_counts, f"Record counts changed! before={before_counts}, after={after_counts}"
    assert live_int == "ok" and live_fk == b_fk, f"Live DB check failed: {live_int}, new_fk={len(live_fk) - len(b_fk)}"

    print(json.dumps({
        "live_db_path": DB_PATH,
        "backup_path": backup_path,
        "backup_size_bytes": os.path.getsize(backup_path),
        "backup_integrity": b_int,
        "preexisting_fk_warnings_jantri_scan_jobs": len(b_fk),
        "temp_reversibility_test": {
            "upgrade_1": {"integrity": up1_int, "new_fk_errors": len(up1_fk) - len(b_fk)},
            "downgrade": {"integrity": down_int, "new_fk_errors": len(down_fk) - len(b_fk)},
            "upgrade_2": {"integrity": up2_int, "new_fk_errors": len(up2_fk) - len(b_fk)},
        },
        "live_after_upgrade": {"integrity": live_int, "new_fk_errors": len(live_fk) - len(b_fk)},
        "before_counts": before_counts,
        "after_counts": after_counts,
        "counts_identical": before_counts == after_counts,
        "new_table_counts": new_table_counts,
    }, indent=2))


if __name__ == "__main__":
    main()
