import os
import sqlite3
from datetime import datetime, timezone

root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DB_PATH = os.path.join(root_dir, "backend", "data", "document_system.db")

CATEGORY_KEYS = [
    "RURAL_AGRI",
    "RURAL_NA",
    "NAGARPALIKA_COMBINED",
    "NAGARPALIKA_NA",
    "CORPORATION_URBAN",
]

def upgrade():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    # 1. Create jantri_district_availability table
    c.execute("""
        CREATE TABLE IF NOT EXISTS jantri_district_availability (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            district_id INTEGER NOT NULL REFERENCES jantri_districts(id),
            category_key VARCHAR NOT NULL,
            is_enabled BOOLEAN DEFAULT 0,
            updated_by VARCHAR,
            updated_at DATETIME,
            CONSTRAINT uq_district_category_key UNIQUE (district_id, category_key)
        )
    """)
    c.execute("CREATE INDEX IF NOT EXISTS ix_jda_district_id ON jantri_district_availability (district_id)")
    c.execute("CREATE INDEX IF NOT EXISTS ix_jda_category_key ON jantri_district_availability (category_key)")

    # 2. Add available_categories to jantri_villages if missing
    cols = {r[1] for r in c.execute("PRAGMA table_info(jantri_villages)").fetchall()}
    if "available_categories" not in cols:
        c.execute("ALTER TABLE jantri_villages ADD COLUMN available_categories TEXT")

    # 3. Seed strictly based on actual uploaded PDFs (do NOT enable Nagarpalika/Corporation for all 33 districts!)
    uploaded_pairs = set()
    for d_id, a_type, cat_id in c.execute("SELECT district_id, area_type, category_id FROM jantri_documents WHERE district_id IS NOT NULL").fetchall():
        if a_type == "RURAL" and cat_id == 1:
            uploaded_pairs.add((d_id, "RURAL_AGRI"))
        elif a_type == "RURAL" and cat_id == 2:
            uploaded_pairs.add((d_id, "RURAL_NA"))
        elif a_type == "NAGARPALIKA" and cat_id == 3:
            uploaded_pairs.add((d_id, "NAGARPALIKA_COMBINED"))
        elif a_type == "NAGARPALIKA" and cat_id == 2:
            uploaded_pairs.add((d_id, "NAGARPALIKA_NA"))
        elif a_type == "CORPORATION":
            uploaded_pairs.add((d_id, "CORPORATION_URBAN"))

    now_str = datetime.now(timezone.utc).isoformat()
    district_ids = [r[0] for r in c.execute("SELECT id FROM jantri_districts ORDER BY id").fetchall()]
    for d_id in district_ids:
        for key in CATEGORY_KEYS:
            enabled = 1 if (d_id, key) in uploaded_pairs else 0
            c.execute("""
                INSERT OR IGNORE INTO jantri_district_availability (district_id, category_key, is_enabled, updated_by, updated_at)
                VALUES (?, ?, ?, 'system_migration', ?)
            """, (d_id, key, enabled, now_str))

    conn.commit()
    print("Seeded availability rows:", c.execute("SELECT count(*) FROM jantri_district_availability").fetchone()[0])
    print("Enabled categories:", c.execute("SELECT district_id, category_key FROM jantri_district_availability WHERE is_enabled=1 ORDER BY district_id, category_key").fetchall())
    print("PRAGMA integrity_check:", c.execute("PRAGMA integrity_check;").fetchone()[0])
    conn.close()

if __name__ == "__main__":
    upgrade()
