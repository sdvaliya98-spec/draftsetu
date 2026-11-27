import os
import sys
import sqlite3

root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DB_PATH = os.path.join(root_dir, "backend", "data", "document_system.db")

MIGRATIONS = [
    # jantri_districts
    ("jantri_districts", "is_active", "ALTER TABLE jantri_districts ADD COLUMN is_active BOOLEAN DEFAULT 1"),
    ("jantri_districts", "updated_at", "ALTER TABLE jantri_districts ADD COLUMN updated_at DATETIME"),

    # jantri_talukas
    ("jantri_talukas", "is_active", "ALTER TABLE jantri_talukas ADD COLUMN is_active BOOLEAN DEFAULT 1"),
    ("jantri_talukas", "aliases", "ALTER TABLE jantri_talukas ADD COLUMN aliases TEXT"),
    ("jantri_talukas", "updated_at", "ALTER TABLE jantri_talukas ADD COLUMN updated_at DATETIME"),

    # jantri_villages (extended as unified Area / Locality / TP Scheme Master)
    ("jantri_villages", "area_type", "ALTER TABLE jantri_villages ADD COLUMN area_type VARCHAR DEFAULT 'RURAL'"),
    ("jantri_villages", "local_body", "ALTER TABLE jantri_villages ADD COLUMN local_body VARCHAR"),
    ("jantri_villages", "tp_scheme", "ALTER TABLE jantri_villages ADD COLUMN tp_scheme VARCHAR"),
    ("jantri_villages", "aliases", "ALTER TABLE jantri_villages ADD COLUMN aliases TEXT"),
    ("jantri_villages", "is_active", "ALTER TABLE jantri_villages ADD COLUMN is_active BOOLEAN DEFAULT 1"),
    ("jantri_villages", "updated_at", "ALTER TABLE jantri_villages ADD COLUMN updated_at DATETIME"),

    # jantri_village_mappings (preserve original PDF TP scheme + header text alongside current admin status)
    ("jantri_village_mappings", "raw_tp_scheme", "ALTER TABLE jantri_village_mappings ADD COLUMN raw_tp_scheme VARCHAR"),
    ("jantri_village_mappings", "raw_header_text", "ALTER TABLE jantri_village_mappings ADD COLUMN raw_header_text TEXT"),
    ("jantri_village_mappings", "admin_status", "ALTER TABLE jantri_village_mappings ADD COLUMN admin_status VARCHAR DEFAULT 'ACTIVE'"),

    # jantri_audit_logs (batch IDs + before/after JSON state for rollback)
    ("jantri_audit_logs", "batch_id", "ALTER TABLE jantri_audit_logs ADD COLUMN batch_id VARCHAR"),
    ("jantri_audit_logs", "entity_type", "ALTER TABLE jantri_audit_logs ADD COLUMN entity_type VARCHAR DEFAULT 'MAPPING'"),
    ("jantri_audit_logs", "entity_id", "ALTER TABLE jantri_audit_logs ADD COLUMN entity_id INTEGER"),
    ("jantri_audit_logs", "previous_state", "ALTER TABLE jantri_audit_logs ADD COLUMN previous_state TEXT"),
    ("jantri_audit_logs", "new_state", "ALTER TABLE jantri_audit_logs ADD COLUMN new_state TEXT"),
]

INDEXES = [
    "CREATE INDEX IF NOT EXISTS ix_jantri_districts_is_active ON jantri_districts (is_active)",
    "CREATE INDEX IF NOT EXISTS ix_jantri_talukas_is_active ON jantri_talukas (is_active)",
    "CREATE INDEX IF NOT EXISTS ix_jantri_villages_area_type ON jantri_villages (area_type)",
    "CREATE INDEX IF NOT EXISTS ix_jantri_villages_is_active ON jantri_villages (is_active)",
    "CREATE INDEX IF NOT EXISTS ix_jantri_audit_logs_batch_id ON jantri_audit_logs (batch_id)",
]

def get_columns(c, table):
    return {r[1] for r in c.execute(f"PRAGMA table_info({table})").fetchall()}

def upgrade(db_path=DB_PATH):
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    applied = []
    for table, col, sql in MIGRATIONS:
        cols = get_columns(c, table)
        if col not in cols:
            c.execute(sql)
            applied.append(f"{table}.{col}")

    for idx_sql in INDEXES:
        c.execute(idx_sql)

    # Backfill raw_tp_scheme from tp_scheme where null (preserves original extracted TP scheme)
    c.execute("UPDATE jantri_village_mappings SET raw_tp_scheme = tp_scheme WHERE raw_tp_scheme IS NULL AND tp_scheme IS NOT NULL")
    c.execute("UPDATE jantri_districts SET is_active = 1 WHERE is_active IS NULL")
    c.execute("UPDATE jantri_talukas SET is_active = 1 WHERE is_active IS NULL")
    c.execute("UPDATE jantri_villages SET is_active = 1, area_type = COALESCE(area_type, 'RURAL') WHERE is_active IS NULL")
    c.execute("UPDATE jantri_village_mappings SET admin_status = 'ACTIVE' WHERE admin_status IS NULL")

    conn.commit()
    integrity = c.execute("PRAGMA integrity_check;").fetchone()[0]
    conn.close()
    print(f"Upgrade complete. Columns added ({len(applied)}): {applied}")
    print(f"Post-migration PRAGMA integrity_check: {integrity}")
    assert integrity == "ok"

def downgrade(db_path=DB_PATH):
    """Reversible rollback: drops added indexes and columns (SQLite 3.35+ DROP COLUMN)."""
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    for idx_name in [
        "ix_jantri_districts_is_active",
        "ix_jantri_talukas_is_active",
        "ix_jantri_villages_area_type",
        "ix_jantri_villages_is_active",
        "ix_jantri_audit_logs_batch_id",
    ]:
        c.execute(f"DROP INDEX IF EXISTS {idx_name}")

    for table, col, _ in reversed(MIGRATIONS):
        if col in get_columns(c, table):
            c.execute(f"ALTER TABLE {table} DROP COLUMN {col}")
    conn.commit()
    conn.close()
    print("Downgrade complete.")

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--downgrade":
        downgrade()
    else:
        upgrade()
