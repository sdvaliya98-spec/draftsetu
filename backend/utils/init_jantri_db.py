import os
import sys
from datetime import datetime, timezone

# Ensure project root is in sys.path
sys.path.insert(0, os.path.abspath('.'))

from backend.database import engine, SessionLocal, Base
from backend.models import (
    JantriDistrict, JantriTaluka, JantriVillage,
    JantriCategory, JantriDocument, JantriVillageMapping, JantriScanJob,
    MenuItem
)
from backend.utils.seed_all_33_gujarat_districts import seed_all_33_districts_and_talukas

def init_jantri():
    print("Creating Jantri database tables if not exist...")
    Base.metadata.create_all(bind=engine)
    print("Tables created successfully.")

    db = SessionLocal()
    try:
        # 1. Seed Categories
        categories = [
            {
                "code": "AGRICULTURE",
                "name_gu": "ખેતીની જમીન",
                "name_en": "Agriculture Land",
                "description": "ગુજરાત મહેસૂલ વિભાગ વાર્ષિક મૂલ્યાંકન દર (જંત્રી) - ખેતીની જમીન માટેના દર"
            },
            {
                "code": "NON_AGRICULTURE",
                "name_gu": "બિનખેતીની જમીન",
                "name_en": "Non-Agriculture Land",
                "description": "ગુજરાત મહેસૂલ વિભાગ વાર્ષિક મૂલ્યાંકન દર (જંત્રી) - બિનખેતી, રહેણાંક, વાણિજ્યિક તથા ઔદ્યોગિક જમીન માટેના દર"
            }
        ]

        for cat in categories:
            existing = db.query(JantriCategory).filter_by(code=cat["code"]).first()
            if not existing:
                new_cat = JantriCategory(**cat)
                db.add(new_cat)
                print(f"Added Jantri Category: {cat['code']} - {cat['name_gu']}")
        db.commit()

        # 2. Seed All 33 Gujarat Districts and Official Talukas
        seed_all_33_districts_and_talukas()

        # 3. Add Jantri to Help Center in menu_items
        # Help Center has parent_id None, label 'HELP CENTER'
        help_center = db.query(MenuItem).filter(
            (MenuItem.label.ilike("%help center%")) | (MenuItem.id == 5)
        ).first()

        if help_center:
            existing_jantri_menu = db.query(MenuItem).filter(
                (MenuItem.parent_id == help_center.id) &
                ((MenuItem.url == "jantri") | (MenuItem.url == "/jantri") | (MenuItem.label.ilike("%jantri%")))
            ).first()

            if not existing_jantri_menu:
                jantri_menu = MenuItem(
                    label="જંત્રી (Jantri Rate)",
                    url="jantri",
                    icon="📑",
                    parent_id=help_center.id,
                    order_index=3,
                    is_active=True,
                    type="page"
                )
                db.add(jantri_menu)
                db.commit()
                print("Added Jantri menu item inside Help Center!")
            else:
                print(f"Jantri menu item already exists with ID: {existing_jantri_menu.id}")
        else:
            print("Warning: Help Center parent menu item not found.")

        # 4. Storage Directories
        storage_dir = os.path.join("backend", "uploads", "jantri_storage")
        slices_dir = os.path.join("backend", "uploads", "jantri_slices")
        os.makedirs(storage_dir, exist_ok=True)
        os.makedirs(slices_dir, exist_ok=True)
        print(f"Storage directories confirmed: {storage_dir}, {slices_dir}")

        print("Jantri database initialization completed successfully!")

    except Exception as e:
        db.rollback()
        print(f"Error during initialization: {e}")
        raise
    finally:
        db.close()

if __name__ == "__main__":
    init_jantri()
