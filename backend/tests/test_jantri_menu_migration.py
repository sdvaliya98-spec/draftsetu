"""
Isolated Test Suite: Jantri Menu Item Migration & Idempotency Safeguards
========================================================================
Uses temporary SQLite databases only. Never touches real local database or production.
"""

import os
import shutil
import tempfile
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient

from backend import models, database
from backend.main import app


@pytest.fixture
def isolated_db_factory():
    created_dirs = []

    def _create_isolated_db():
        tmp_dir = tempfile.mkdtemp(prefix="test_menu_mig_")
        created_dirs.append(tmp_dir)
        db_path = os.path.join(tmp_dir, "test_menu.db")
        test_engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
        models.Base.metadata.create_all(bind=test_engine)
        Session = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
        return test_engine, Session

    yield _create_isolated_db

    for d in created_dirs:
        shutil.rmtree(d, ignore_errors=True)


def seed_standard_menu_without_jantri(session):
    home = models.MenuItem(id=1, label="HOME", url="home", icon="🏠", parent_id=None, order_index=1, is_active=True, type="page")
    docs = models.MenuItem(id=2, label="DOCUMENT SERVICES", url="#", icon="📝", parent_id=None, order_index=2, is_active=True, type="dropdown")
    help_center = models.MenuItem(id=5, label="HELP CENTER", url="#", icon="❓", parent_id=None, order_index=5, is_active=True, type="dropdown")
    contact = models.MenuItem(id=6, label="CONTACT", url="page:contact", icon="📞", parent_id=None, order_index=6, is_active=True, type="page")
    user_guide = models.MenuItem(id=14, label="User Guide", url="page:user-guide", icon="📖", parent_id=5, order_index=1, is_active=True, type="page")
    faqs = models.MenuItem(id=15, label="FAQs", url="page:faqs", icon="💡", parent_id=5, order_index=2, is_active=True, type="page")

    session.add_all([home, docs, help_center, contact, user_guide, faqs])
    session.commit()
    return help_center.id


def test_01_missing_jantri_menu_item_inserted(isolated_db_factory):
    test_engine, Session = isolated_db_factory()
    db = Session()
    help_id = seed_standard_menu_without_jantri(db)
    db.close()

    # Run migration against isolated engine
    database.ensure_schema_up_to_date(target_engine=test_engine)

    db = Session()
    jantri_items = db.query(models.MenuItem).filter(
        models.MenuItem.parent_id == help_id,
        models.MenuItem.url == "jantri"
    ).all()

    assert len(jantri_items) == 1
    item = jantri_items[0]
    assert item.label == "જંત્રી (Jantri Rate)"
    assert item.url == "jantri"
    assert item.icon == "📑"
    assert item.order_index == 3
    assert item.is_active is True
    assert item.type == "page"
    assert item.parent_id == help_id
    db.close()


def test_02_existing_active_item_no_duplicate_repeated_migration_idempotent(isolated_db_factory):
    test_engine, Session = isolated_db_factory()
    db = Session()
    help_id = seed_standard_menu_without_jantri(db)
    existing_jantri = models.MenuItem(
        id=20,
        label="જંત્રી (Jantri Rate)",
        url="jantri",
        icon="📑",
        parent_id=help_id,
        order_index=3,
        is_active=True,
        type="page"
    )
    db.add(existing_jantri)
    db.commit()
    total_before = db.query(models.MenuItem).count()
    db.close()

    # Run migration multiple times
    for _ in range(3):
        database.ensure_schema_up_to_date(target_engine=test_engine)

    db = Session()
    total_after = db.query(models.MenuItem).count()
    assert total_after == total_before

    jantri_items = db.query(models.MenuItem).filter(
        models.MenuItem.parent_id == help_id,
        models.MenuItem.url == "jantri"
    ).all()
    assert len(jantri_items) == 1
    assert jantri_items[0].id == 20
    assert jantri_items[0].is_active is True
    db.close()


def test_03_existing_inactive_item_safe_handling_no_duplicate(isolated_db_factory):
    test_engine, Session = isolated_db_factory()
    db = Session()
    help_id = seed_standard_menu_without_jantri(db)
    inactive_jantri = models.MenuItem(
        id=20,
        label="જંત્રી (Jantri Rate)",
        url="jantri",
        icon="📑",
        parent_id=help_id,
        order_index=3,
        is_active=False,
        type="page"
    )
    db.add(inactive_jantri)
    db.commit()
    db.close()

    database.ensure_schema_up_to_date(target_engine=test_engine)

    db = Session()
    jantri_items = db.query(models.MenuItem).filter(
        models.MenuItem.parent_id == help_id,
        models.MenuItem.url == "jantri"
    ).all()

    # Must NOT create a second duplicate row; must safely reactivate existing row
    assert len(jantri_items) == 1
    assert jantri_items[0].id == 20
    assert jantri_items[0].is_active is True
    db.close()


def test_04_unrelated_menu_items_remain_unchanged(isolated_db_factory):
    test_engine, Session = isolated_db_factory()
    db = Session()
    seed_standard_menu_without_jantri(db)

    # Add custom extra items
    extra_parent = models.MenuItem(id=30, label="EXTRA SERVICES", url="#", icon="💼", parent_id=None, order_index=7, is_active=True, type="dropdown")
    extra_child = models.MenuItem(id=31, label="Custom Service", url="custom", icon="⭐", parent_id=30, order_index=1, is_active=True, type="page")
    db.add_all([extra_parent, extra_child])
    db.commit()

    unrelated_before = {
        m.id: (m.label, m.url, m.icon, m.parent_id, m.order_index, m.is_active, m.type)
        for m in db.query(models.MenuItem).all()
    }
    db.close()

    database.ensure_schema_up_to_date(target_engine=test_engine)

    db = Session()
    for item_id, prev_data in unrelated_before.items():
        curr = db.query(models.MenuItem).filter_by(id=item_id).first()
        assert curr is not None
        curr_data = (curr.label, curr.url, curr.icon, curr.parent_id, curr.order_index, curr.is_active, curr.type)
        assert curr_data == prev_data, f"Unrelated menu item {item_id} was unexpectedly modified"
    db.close()


def test_05_locates_help_center_by_stable_name_not_hardcoded_id_5(isolated_db_factory):
    test_engine, Session = isolated_db_factory()
    db = Session()

    # Create HELP CENTER with arbitrary ID 99 and mixed-case label
    custom_help = models.MenuItem(id=99, label="Help Center (સહાય કેન્દ્ર)", url="#", icon="❓", parent_id=None, order_index=5, is_active=True, type="dropdown")
    guide = models.MenuItem(id=101, label="User Guide", url="page:user-guide", icon="📖", parent_id=99, order_index=1, is_active=True, type="page")
    db.add_all([custom_help, guide])
    db.commit()
    db.close()

    database.ensure_schema_up_to_date(target_engine=test_engine)

    db = Session()
    jantri_items = db.query(models.MenuItem).filter(
        models.MenuItem.url == "jantri"
    ).all()

    assert len(jantri_items) == 1
    assert jantri_items[0].parent_id == 99
    assert jantri_items[0].label == "જંત્રી (Jantri Rate)"
    db.close()


def test_06_public_api_menu_includes_jantri_under_help_center(isolated_db_factory):
    test_engine, Session = isolated_db_factory()
    db = Session()
    help_id = seed_standard_menu_without_jantri(db)
    db.close()

    # Migrate isolated DB so Jantri is present
    database.ensure_schema_up_to_date(target_engine=test_engine)

    def get_test_db():
        session = Session()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[database.get_db] = get_test_db
    try:
        client = TestClient(app)
        res = client.get("/api/menu/")
        assert res.status_code == 200
        data = res.json()

        help_node = next((node for node in data if "help center" in (node.get("label") or "").lower()), None)
        assert help_node is not None, "HELP CENTER node missing from /api/menu/ response"

        children = help_node.get("children", [])
        child_urls = [c.get("url") for c in children]
        assert "jantri" in child_urls, f"Jantri missing from HELP CENTER children: {child_urls}"

        jantri_child = next((c for c in children if c.get("url") == "jantri"), None)
        assert jantri_child["label"] == "જંત્રી (Jantri Rate)"
        assert jantri_child["icon"] == "📑"
        assert jantri_child["type"] == "page"
    finally:
        app.dependency_overrides.pop(database.get_db, None)
