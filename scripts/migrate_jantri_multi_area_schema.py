"""
DraftSetu - Multi-Area Jantri Database Schema Migration
Adds area_type, local_body, tp_scheme, fp_number, survey_numbers, rate_details, category_flags
to jantri_documents and jantri_village_mappings with 100% backward compatibility.
"""

import os
import shutil
import sqlite3
from datetime import datetime

def run_migration():
    db_path = os.path.join("backend", "data", "document_system.db")
    backup_dir = os.path.join("backend", "backups")
    os.makedirs(backup_dir, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = os.path.join(backup_dir, f"document_system_pre_multi_area_{ts}.db")
    shutil.copy2(db_path, backup_path)
    print(f"Safe backup created at: {backup_path}")

    con = sqlite3.connect(db_path)
    cur = con.cursor()

    # 1. Check existing 4 pilot mappings
    pilot_ids = (2760, 2761, 3478, 3479)
    cur.execute("SELECT id, raw_village_name, is_published, approval_status FROM jantri_village_mappings WHERE id IN (?,?,?,?)", pilot_ids)
    pilots_before = cur.fetchall()
    print("Pilots before migration:", pilots_before)

    # 2. Check and seed categories
    cur.execute("SELECT id, code FROM jantri_categories")
    cats = dict(cur.fetchall())
    print("Existing categories:", cats)

    if 3 not in cats and "COMBINED" not in cats.values():
        cur.execute("""
            INSERT INTO jantri_categories (id, code, name_gu, name_en, description)
            VALUES (3, 'COMBINED', 'સંયુક્ત / મિશ્ર દર (ખેતી અને બિનખેતી)', 'Combined Rates (Agriculture & Non-Agriculture)', 'Nagarpalika Combined Jantri Rates')
        """)
        print("Inserted Category 3: COMBINED")

    if 4 not in cats and "URBAN_RATES" not in cats.values():
        cur.execute("""
            INSERT INTO jantri_categories (id, code, name_gu, name_en, description)
            VALUES (4, 'URBAN_RATES', 'શહેરી વિવિધ દર (રહેણાંક, વાણિજ્યિક, ઔદ્યોગિક)', 'Urban Mixed Rates (Residential, Commercial, Industrial)', 'Municipal Corporation / Urban Authority Rates')
        """)
        print("Inserted Category 4: URBAN_RATES")

    # 3. Add columns to jantri_documents
    doc_cols = [c[1] for c in cur.execute("PRAGMA table_info(jantri_documents)").fetchall()]
    if "area_type" not in doc_cols:
        cur.execute("ALTER TABLE jantri_documents ADD COLUMN area_type VARCHAR(50) DEFAULT 'RURAL'")
        print("Added area_type to jantri_documents")
    if "local_body" not in doc_cols:
        cur.execute("ALTER TABLE jantri_documents ADD COLUMN local_body VARCHAR(100)")
        print("Added local_body to jantri_documents")
    if "source_ref" not in doc_cols:
        cur.execute("ALTER TABLE jantri_documents ADD COLUMN source_ref VARCHAR(255)")
        print("Added source_ref to jantri_documents")

    # 4. Add columns to jantri_village_mappings
    map_cols = [c[1] for c in cur.execute("PRAGMA table_info(jantri_village_mappings)").fetchall()]
    new_map_cols = [
        ("area_type", "VARCHAR(50) DEFAULT 'RURAL'"),
        ("local_body", "VARCHAR(100)"),
        ("tp_scheme", "VARCHAR(150)"),
        ("ward_name", "VARCHAR(100)"),
        ("fp_number", "VARCHAR(100)"),
        ("survey_numbers", "TEXT"),
        ("rate_details", "TEXT"),
        ("category_flags", "TEXT"),
    ]

    for col_name, col_type in new_map_cols:
        if col_name not in map_cols:
            cur.execute(f"ALTER TABLE jantri_village_mappings ADD COLUMN {col_name} {col_type}")
            print(f"Added {col_name} to jantri_village_mappings")

    # 5. Ensure existing records have area_type = 'RURAL'
    cur.execute("UPDATE jantri_documents SET area_type = 'RURAL' WHERE area_type IS NULL")
    cur.execute("UPDATE jantri_village_mappings SET area_type = 'RURAL' WHERE area_type IS NULL")

    con.commit()

    # 6. Verify 4 pilot mappings after
    cur.execute("SELECT id, raw_village_name, is_published, approval_status, area_type FROM jantri_village_mappings WHERE id IN (?,?,?,?)", pilot_ids)
    pilots_after = cur.fetchall()
    print("Pilots after migration:", pilots_after)

    # 7. Verify overall counts
    cur.execute("SELECT count(*) FROM jantri_village_mappings")
    total_maps = cur.fetchone()[0]
    cur.execute("SELECT count(*) FROM jantri_documents")
    total_docs = cur.fetchone()[0]
    print(f"Total documents: {total_docs}, Total village mappings: {total_maps}")

    con.close()
    print("Migration completed successfully!")

if __name__ == "__main__":
    run_migration()
